#!/usr/bin/env python3
"""Rebuild styles/embedded-fonts.wxss from the local WOFF2 subsets.

The raw WOFF2 files live in songbo-miniprogram/assets/fonts/ for source
control and licence traceability. They are excluded from the uploaded package
by project.config.json; the runtime loads the base64 copies emitted here, so
the mini program needs neither a network font request nor a system font.

Usage (from the repository root):
    python tools/build-embedded-fonts.py
"""

from pathlib import Path
import base64
import sys


ROOT = Path(__file__).resolve().parents[1]
MP = ROOT / "songbo-miniprogram"
FONT_DIR = MP / "assets" / "fonts"
OUT = MP / "styles" / "embedded-fonts.wxss"

FONTS = [
    ("NotoSerifSC-Regular-subset.woff2", "Noto Serif SC", 400),
    ("NotoSansSC-Regular-subset.woff2", "Noto Sans SC", 400),
    ("Tinos-Regular-subset.woff2", "Tinos", 400),
    ("Arimo-Regular-subset.woff2", "Arimo", 400),
    ("NotoSansSymbols-Regular-subset.woff2", "Noto Sans Symbols", 400),
    ("NotoSansSymbols2-Regular-subset.woff2", "Noto Sans Symbols 2", 400),
]


def main() -> int:
    rules = []
    for filename, family, weight in FONTS:
        path = FONT_DIR / filename
        if not path.is_file():
            print(f"missing font source: {path}", file=sys.stderr)
            return 1
        raw = path.read_bytes()
        if raw[:4] != b"wOF2":
            print(f"not a WOFF2 file: {path}", file=sys.stderr)
            return 1
        payload = base64.b64encode(raw).decode("ascii")
        rules.append(
            "@font-face {\n"
            f'  font-family: "{family}";\n'
            f'  src: url("data:font/woff2;base64,{payload}") format("woff2");\n'
            "  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            "  font-display: swap;\n"
            "}\n"
        )
    header = (
        "/* AUTO-GENERATED embedded font faces — no network fonts. "
        "Source files: assets/fonts/*.woff2 (excluded from upload), "
        "rebuild with tools/build-embedded-fonts.py. */\n"
    )
    OUT.write_text(header + "\n".join(rules), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
