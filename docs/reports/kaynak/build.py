"""Build the Word files of the final report and the user guide from their Markdown sources.

python docs/reports/kaynak/build.py       # needs pandoc, LibreOffice and python-docx

The copies in Git carry the name only. For a copy with the student number, outside Git:

    python docs/reports/kaynak/build.py --author "123456789 · Ad Soyad" --out outputs/teslim
"""

import argparse
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
FILES = {"final_raporu.md": "Cue_Final_Raporu", "kullanici_kilavuzu.md": "Cue_Kullanici_Kilavuzu"}
PLUM = RGBColor(0x5A, 0x1A, 0x3C)


def shade(cell, colour: str) -> None:
    fill = OxmlElement("w:shd")
    for key, value in (("val", "clear"), ("color", "auto"), ("fill", colour)):
        fill.set(qn(f"w:{key}"), value)
    cell._tc.get_or_add_tcPr().append(fill)


def borders(table) -> None:
    box = OxmlElement("w:tblBorders")
    for side in ("top", "bottom", "insideH"):
        line = OxmlElement(f"w:{side}")
        for key, value in (("val", "single"), ("sz", "4"), ("space", "0"), ("color", "C9BFC6")):
            line.set(qn(f"w:{key}"), value)
        box.append(line)
    table._tbl.tblPr.append(box)


def page_number(section) -> None:
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        run = p.add_run()
        if kind:
            mark = OxmlElement("w:fldChar")
            mark.set(qn("w:fldCharType"), kind)
        else:
            mark = OxmlElement("w:instrText")
            mark.text = text
        run._r.append(mark)


def font(style, name: str, size: float, bold: bool | None = None, colour=None) -> None:
    style.font.name, style.font.size = name, Pt(size)
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{key}"), None)
    for key in ("ascii", "hAnsi", "cs", "eastAsia"):
        fonts.set(qn(f"w:{key}"), name)
    if bold is not None:
        style.font.bold = bold
    if colour is not None:
        style.font.color.rgb = colour


def polish(path: Path) -> None:
    doc = Document(str(path))
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = Cm(2.5)
        s.top_margin = s.bottom_margin = Cm(2.2)
        page_number(s)
    for name in ("Normal", "Body Text", "First Paragraph", "Compact"):
        font(doc.styles[name], "Calibri", 11, colour=RGBColor(0x20, 0x18, 0x20))
        doc.styles[name].paragraph_format.line_spacing = 1.15
    doc.styles["Compact"].paragraph_format.space_after = Pt(2)
    for name, size in (("Title", 26), ("Heading 1", 17), ("Heading 2", 13)):
        font(doc.styles[name], "Calibri", size, True, PLUM)
        doc.styles[name].paragraph_format.keep_with_next = True
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(20)
    for name in ("Subtitle", "Author", "Date"):
        font(doc.styles[name], "Calibri", 13 if name == "Subtitle" else 11, False)
    font(doc.styles["Image Caption"], "Calibri", 9.5, False)
    for p in doc.paragraphs:
        if p.style.name == "Captioned Figure":
            p.paragraph_format.keep_with_next = True
    for t in doc.tables:
        if t._tbl.xpath(".//w:drawing"):
            continue
        borders(t)
        for n, row in enumerate(t.rows):
            keep = OxmlElement("w:cantSplit")
            row._tr.get_or_add_trPr().append(keep)
            for cell in row.cells:
                if n == 0:
                    shade(cell, "F3EAF0")
                for p in cell.paragraphs:
                    p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)
                    p.paragraph_format.keep_with_next = n < len(t.rows) - 1 and len(t.rows) <= 9
                    for r in p.runs:
                        r.font.size = Pt(9.5)
                        r.font.bold = True if n == 0 else r.font.bold
    doc.save(str(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the final report and the user guide")
    parser.add_argument("--author", help="author line, instead of the one in the sources")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    author = ["-M", f"author={args.author}"] if args.author else []
    for source, name in FILES.items():
        target = out / f"{name}.docx"
        subprocess.run(["pandoc", source, *author, "-o", str(target)], cwd=HERE, check=True)
        polish(target)
        subprocess.run(
            ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(target)],
            check=True,
            capture_output=True,
        )
        print("wrote", target.name, "and its PDF")
