"""Rebuild the five editable Word templates from the supplied A4 report artwork."""
from argparse import ArgumentParser
from pathlib import Path

import pymupdf as fitz

from app.report_docx import make_template
from app.report_word_layout import THEMES, TEMPLATES, background_png
from app.report_word import WORD_TEMPLATES


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=WORD_TEMPLATES)
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    with fitz.open() as doc:
        blank = doc.new_page(width=12, height=12).get_pixmap(alpha=True).tobytes("png")
    for track, (edition, _, _, _) in THEMES.items():
        original = next(TEMPLATES.glob(edition + "_*.pdf"))
        target = out / (original.stem + ".docx")
        target.write_bytes(make_template(track, background_png(track), blank))
        print(target)


if __name__ == "__main__":
    main()
