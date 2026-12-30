"""Build and fill the Word templates. Text fields are independent page-anchored boxes."""
from __future__ import annotations

from html import escape
from io import BytesIO
import re
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf as fitz

from .report_word_layout import A4, CHARTS, Field, fields

DOC = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="png" ContentType="image/png"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
FONT_MARKER = "SimHei"
TOKEN = re.compile(r"\{\{([a-z_0-9]+)\}\}")


def _position(rect, depth: int) -> str:
    x0, y0, x1, y1 = rect
    return (f"position:absolute;margin-left:{x0:g}pt;margin-top:{y0:g}pt;"
            f"width:{x1 - x0:g}pt;height:{y1 - y0:g}pt;"
            "mso-position-horizontal-relative:page;mso-position-vertical-relative:page;"
            f"mso-wrap-style:none;z-index:{depth};")


def _picture(key: str, rect, depth: int) -> str:
    return (f'<v:rect id="songbo_{key}" style="{_position(rect, depth)}" filled="false" stroked="false">'
            f'<v:imagedata r:id="image_{key}" o:title="{key}"/></v:rect>')


def _text_shape(key: str, field: Field, depth: int) -> str:
    return (f'<v:rect id="songbo_{key}" style="{_position(field.rect, depth)}" filled="false" stroked="false">'
            '<v:textbox inset="2pt,0pt,2pt,0pt" style="v-text-anchor:middle">'
            f'<w:txbxContent>{{{{{key}}}}}</w:txbxContent></v:textbox></v:rect>')


def _media_relationships() -> str:
    return "".join(
        f'<Relationship Id="image_{key}" Type="{REL}/image" Target="media/{key}.png"/>'
        for key in ("background", *CHARTS)
    )


def make_template(track: str, background: bytes, blank_chart: bytes) -> bytes:
    xml = (f'<w:document xmlns:w="{DOC}" xmlns:r="{REL}" xmlns:v="urn:schemas-microsoft-com:vml"'
           ' xmlns:o="urn:schemas-microsoft-com:office:office"><w:body>'
           '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/></w:pPr><w:r><w:pict>')
    xml += _picture("background", (0, 0, *A4), -100000)
    xml += "".join(_picture(key, rect, 1 + i) for i, (key, rect) in enumerate(CHARTS.items()))
    xml += "".join(_text_shape(key, field, 100 + ix) for ix, (key, field) in enumerate(fields(track).items()))
    xml += ("</w:pict></w:r></w:p>{{appendix}}"
            f'<w:sectPr><w:pgSz w:w="{A4[0]*20}" w:h="{A4[1]*20}"/>'
            '<w:pgMar w:top="600" w:right="680" w:bottom="600" w:left="680" w:header="0" w:footer="0" w:gutter="0"/>'
            '</w:sectPr></w:body></w:document>')
    result = BytesIO()
    with ZipFile(result, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="document" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels", f'<Relationships xmlns="{PKG}">{_media_relationships()}</Relationships>')
        z.writestr("word/document.xml", xml)
        z.writestr("word/media/background.png", background)
        for key in CHARTS:
            z.writestr(f"word/media/{key}.png", blank_chart)
    # A template opens as an ordinary editable Word document with visible field names.
    return fill_template(result.getvalue(), track, {}, {}, [], fitz.Font("china-s"), "SimHei", prototype=True)


def _lines(value: str, width: float, size: float, font: fitz.Font) -> list[str]:
    # Character widths are measured using the font the converter is configured to use.
    lines = []
    for paragraph_text in value.split("\n"):
        line = ""
        for char in paragraph_text:
            if line and font.text_length(line + char, fontsize=size) > width:
                lines.append(line.rstrip())
                line = char.lstrip()
            else:
                line += char
        lines.append(line)
    return lines


def fit_text(value: str, field: Field, font: fitz.Font) -> tuple[float, list[str]]:
    x0, _, x1, _ = field.rect
    width = x1 - x0 - 9  # inset + tolerance for the office renderer
    size = field.size
    while size > 6:
        lines = _lines(value, width, size, font)
        if len(lines) <= field.lines:
            return size, lines
        size -= .5
    lines = _lines(value, width, size, font)
    if len(lines) <= field.lines:
        return size, lines
    retained = lines[:field.lines]
    last = retained[-1].rstrip()
    while last and font.text_length(last + "…", fontsize=size) > width:
        last = last[:-1]
    retained[-1] = last + "…"
    return size, retained


def paragraph(value: str, size: float, ink: str, align: str = "left", after: int = 0,
              page_break: bool = False, indent: float = 0) -> str:
    break_tag = "<w:pageBreakBefore/>" if page_break else ""
    indent_tag = f'<w:ind w:left="{round(indent * 20)}"/>' if indent else ""
    return (f'<w:p><w:pPr>{break_tag}<w:spacing w:before="0" w:after="{after}" '
            f'w:line="{round(size * 24)}" w:lineRule="exact"/>{indent_tag}<w:jc w:val="{align}"/></w:pPr>'
            f'<w:r><w:rPr><w:rFonts w:ascii="{FONT_MARKER}" w:hAnsi="{FONT_MARKER}" w:eastAsia="{FONT_MARKER}"/>'
            f'<w:color w:val="{ink}"/><w:sz w:val="{round(size * 2)}"/><w:szCs w:val="{round(size * 2)}"/>'
            f'</w:rPr><w:t xml:space="preserve">{escape(value)}</w:t></w:r></w:p>')


def fill_template(template: bytes, track: str, values: dict, images: dict, appendix: list[str],
                  font: fitz.Font, family: str, prototype: bool = False) -> bytes:
    result = BytesIO()
    boxes = fields(track)
    with ZipFile(BytesIO(template)) as original, ZipFile(result, "w", ZIP_DEFLATED) as output:
        for part in original.infolist():
            data = original.read(part)
            if part.filename == "word/document.xml":
                xml = data.decode()
                if prototype:
                    # Keep the placeholders as editable Word text runs.
                    xml = TOKEN.sub(lambda m: "{{appendix}}" if m[1] == "appendix"
                                    else paragraph(m[0], boxes[m[1]].size, boxes[m[1]].colour, boxes[m[1]].align), xml)
                    xml = xml.replace("{{appendix}}", "<!-- SONGBO_QUESTIONNAIRE -->")
                else:
                    xml = xml.replace("<!-- SONGBO_QUESTIONNAIRE -->", "".join(appendix))
                    for key, field in boxes.items():
                        placeholder = "{{" + key + "}}"
                        marker = paragraph(placeholder, field.size, field.colour, field.align)
                        if xml.count(marker) != 1:
                            raise ValueError(f"Missing or duplicate Word report field: {key}")
                        size, lines = fit_text(values[key], field, font)
                        available = field.rect[2] - field.rect[0] - 4
                        replacement = ""
                        for line in lines:
                            slack = max(0, available - font.text_length(line, fontsize=size))
                            offset = slack / 2 if field.align == "center" else max(0, slack - 3) if field.align == "right" else 0
                            replacement += paragraph(line, size, field.colour, indent=offset)
                        xml = xml.replace(marker, replacement, 1)
                if not prototype:
                    xml = xml.replace(f'="{FONT_MARKER}"', f'="{escape(family, quote=True)}"')
                data = xml.encode()
            elif part.filename.startswith("word/media/") and part.filename.endswith(".png"):
                key = part.filename.rsplit("/", 1)[-1][:-4]
                data = images.get(key, data)
            output.writestr(part, data)
    return result.getvalue()
