"""Membangun laporan final project StreamSense dalam format DOCX.

Jalankan dari root proyek:
    .venv/bin/python scripts/build_report.py
"""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
FIG_DIR = BASE_DIR / "docs" / "figures"
OUTPUT = BASE_DIR / "Laporan_Final_Project_StreamSense.docx"

NAVY = RGBColor(0x1E, 0x3A, 0x5F)
ACCENT = RGBColor(0x0E, 0x74, 0x90)
GRAY = RGBColor(0x47, 0x55, 0x69)
MUTED = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0x11, 0x18, 0x27)

NAVY_HEX = "1E3A5F"
ACCENT_HEX = "0E7490"
LIGHT_HEX = "F1F5F9"
ZEBRA_HEX = "F8FAFC"
BORDER_HEX = "CBD5E1"
CODE_HEX = "F8FAFC"


# --------------------------------------------------------------------------- #
# Utilitas XML dan pemformatan
# --------------------------------------------------------------------------- #
def _set_rfonts(rpr, name: str) -> None:
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)


def set_run_font(
    run,
    *,
    name: str = "Times New Roman",
    size: float = 12,
    bold: bool | None = None,
    italic: bool | None = None,
    color: RGBColor | None = None,
    spacing: float | None = None,
) -> None:
    run.font.name = name
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    _set_rfonts(rpr, name)
    if spacing is not None:
        sp = OxmlElement("w:spacing")
        sp.set(qn("w:val"), str(int(spacing * 20)))
        rpr.append(sp)
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "id-ID")
    rpr.append(lang)


def set_style_font(style, *, name: str = "Times New Roman", size: float, bold: bool = False, color: RGBColor | None = None) -> None:
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    if color is not None:
        style.font.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    _set_rfonts(rpr, name)
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "id-ID")
    rpr.append(lang)


def set_cell_shading(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def set_cell_margins(cell, top: int = 60, start: int = 100, bottom: int = 60, end: int = 100) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")
        mar.append(element)
    tc_pr.append(mar)


def set_table_borders(table, color: str = BORDER_HEX, size: int = 4, none: bool = False) -> None:
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        if none:
            element.set(qn("w:val"), "nil")
        else:
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), str(size))
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), color)
        borders.append(element)
    tbl_pr.append(borders)


def set_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    cant.set(qn("w:val"), "true")
    tr_pr.append(cant)


def set_table_width(table, widths_cm: list[float]) -> None:
    table.autofit = False
    table.allow_autofit = False
    for index, width in enumerate(widths_cm):
        table.columns[index].width = Cm(width)
    for row in table.rows:
        for index, width in enumerate(widths_cm):
            row.cells[index].width = Cm(width)


def add_page_number(paragraph, prefix: str = "", suffix: str = "", size: float = 9) -> None:
    if prefix:
        run = paragraph.add_run(prefix)
        set_run_font(run, size=size, color=MUTED)
    run = paragraph.add_run()
    set_run_font(run, size=size, color=MUTED)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(text)
    run._r.append(fld_end)
    if suffix:
        run2 = paragraph.add_run(suffix)
        set_run_font(run2, size=size, color=MUTED)


def add_total_pages(paragraph, size: float = 9) -> None:
    run = paragraph.add_run()
    set_run_font(run, size=size, color=MUTED)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " NUMPAGES "
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(sep)
    run._r.append(text)
    run._r.append(end)


def add_toc_field(doc: Document, instruction: str, placeholder: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(sep)
    run._r.append(text)
    run._r.append(end)


def set_page_numbering(section, fmt: str, start: int) -> None:
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:pgNumType")):
        sect_pr.remove(old)
    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:fmt"), fmt)
    pg_num.set(qn("w:start"), str(start))
    sect_pr.append(pg_num)


def add_page_border(section) -> None:
    sect_pr = section._sectPr
    for old in sect_pr.findall(qn("w:pgBorders")):
        sect_pr.remove(old)
    borders = OxmlElement("w:pgBorders")
    borders.set(qn("w:offsetFrom"), "page")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "8")
        element.set(qn("w:space"), "24")
        element.set(qn("w:color"), NAVY_HEX)
        borders.append(element)
    sect_pr.append(borders)


def add_paragraph_border(paragraph, *, edge: str = "bottom", color: str = NAVY_HEX, size: int = 8, space: int = 4) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    element = OxmlElement(f"w:{edge}")
    element.set(qn("w:val"), "single")
    element.set(qn("w:sz"), str(size))
    element.set(qn("w:space"), str(space))
    element.set(qn("w:color"), color)
    p_bdr.append(element)


def add_rich_text(paragraph, text: str, *, size: float = 12, color: RGBColor = BLACK, italic: bool = False) -> None:
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = paragraph.add_run(part[2:-2])
            set_run_font(run, size=size, bold=True, color=color, italic=italic)
        else:
            run = paragraph.add_run(part)
            set_run_font(run, size=size, color=color, italic=italic)


# --------------------------------------------------------------------------- #
# Gaya dokumen
# --------------------------------------------------------------------------- #
def configure_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    set_style_font(normal, size=12, color=BLACK)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.first_line_indent = Cm(1.25)
    normal.paragraph_format.widow_control = True

    h1 = doc.styles["Heading 1"]
    set_style_font(h1, size=16, bold=True, color=NAVY)
    h1.paragraph_format.space_before = Pt(6)
    h1.paragraph_format.space_after = Pt(12)
    h1.paragraph_format.keep_with_next = True
    h1.paragraph_format.line_spacing = 1.15
    h1.paragraph_format.first_line_indent = Cm(0)

    h2 = doc.styles["Heading 2"]
    set_style_font(h2, size=13, bold=True, color=NAVY)
    h2.paragraph_format.space_before = Pt(14)
    h2.paragraph_format.space_after = Pt(6)
    h2.paragraph_format.keep_with_next = True
    h2.paragraph_format.line_spacing = 1.15
    h2.paragraph_format.first_line_indent = Cm(0)

    h3 = doc.styles["Heading 3"]
    set_style_font(h3, size=12, bold=True, color=BLACK)
    h3.paragraph_format.space_before = Pt(10)
    h3.paragraph_format.space_after = Pt(4)
    h3.paragraph_format.keep_with_next = True
    h3.paragraph_format.line_spacing = 1.15
    h3.paragraph_format.first_line_indent = Cm(0)

    caption = doc.styles["Caption"]
    set_style_font(caption, size=9.5, color=GRAY)
    caption.font.italic = True
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.first_line_indent = Cm(0)
    caption.paragraph_format.line_spacing = 1.0
    caption.paragraph_format.space_before = Pt(2)
    caption.paragraph_format.space_after = Pt(10)

    cap_fig = doc.styles.add_style("Caption Gambar", WD_STYLE_TYPE.PARAGRAPH)
    cap_fig.base_style = doc.styles["Caption"]
    set_style_font(cap_fig, size=10, color=GRAY)
    cap_fig.font.italic = True
    cap_fig.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_fig.paragraph_format.first_line_indent = Cm(0)
    cap_fig.paragraph_format.line_spacing = 1.0
    cap_fig.paragraph_format.space_before = Pt(2)
    cap_fig.paragraph_format.space_after = Pt(10)
    cap_fig.paragraph_format.keep_with_next = False

    cap_tab = doc.styles.add_style("Caption Tabel", WD_STYLE_TYPE.PARAGRAPH)
    cap_tab.base_style = doc.styles["Caption"]
    set_style_font(cap_tab, size=10, color=GRAY)
    cap_tab.font.italic = True
    cap_tab.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_tab.paragraph_format.first_line_indent = Cm(0)
    cap_tab.paragraph_format.line_spacing = 1.0
    cap_tab.paragraph_format.space_before = Pt(8)
    cap_tab.paragraph_format.space_after = Pt(4)
    cap_tab.paragraph_format.keep_with_next = True

    for style_name in ("List Bullet", "List Number"):
        style = doc.styles[style_name]
        set_style_font(style, size=12, color=BLACK)
        style.paragraph_format.line_spacing = 1.5
        style.paragraph_format.space_after = Pt(2)

    settings = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)


def configure_page(section, *, top: float = 3.5, bottom: float = 3.0, left: float = 4.0, right: float = 3.0) -> None:
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(top)
    section.bottom_margin = Cm(bottom)
    section.left_margin = Cm(left)
    section.right_margin = Cm(right)
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)


# --------------------------------------------------------------------------- #
# Blok konten
# --------------------------------------------------------------------------- #
def body(doc: Document, text: str, *, indent: bool = True, space_after: float = 6, size: float = 12, align=WD_ALIGN_PARAGRAPH.JUSTIFY) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(1.25) if indent else Cm(0)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(space_after)
    p.alignment = align
    add_rich_text(p, text, size=size)


def bullet_list(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Cm(1.25)
        p.paragraph_format.first_line_indent = Cm(-0.55)
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(2)
        add_rich_text(p, item)


def numbered_list(doc: Document, items: list[str]) -> None:
    for index, item in enumerate(items, start=1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(1.25)
        p.paragraph_format.first_line_indent = Cm(-0.65)
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(2)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        add_rich_text(p, f"{index}. {item}")


def heading1(doc: Document, text: str, *, page_break: bool = True, center: bool = False) -> None:
    p = doc.add_paragraph(style="Heading 1")
    if page_break:
        p.paragraph_format.page_break_before = True
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    set_run_font(run, size=16, bold=True, color=NAVY)
    add_paragraph_border(p, edge="bottom", color=ACCENT_HEX, size=8, space=4)


def heading2(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Heading 2")
    run = p.add_run(text)
    set_run_font(run, size=13, bold=True, color=NAVY)


def heading3(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Heading 3")
    run = p.add_run(text)
    set_run_font(run, size=12, bold=True, color=BLACK)


def add_caption(doc: Document, kind: str, number: str, text: str) -> None:
    style_name = "Caption Gambar" if kind == "Gambar" else "Caption Tabel"
    p = doc.add_paragraph(style=style_name)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    label = p.add_run(f"{kind} {number}")
    set_run_font(label, size=10, bold=True, italic=False, color=GRAY)
    spacer = p.add_run(" ")
    set_run_font(spacer, size=10, italic=True, color=GRAY)
    caption = p.add_run(text)
    set_run_font(caption, size=10, italic=True, color=GRAY)
    if kind == "Tabel":
        p.paragraph_format.keep_with_next = True


def add_figure(doc: Document, filename: str, number: str, caption: str, *, width_cm: float = 14.0) -> None:
    path = FIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Gambar tidak ditemukan: {path}")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    add_caption(doc, "Gambar", number, caption)


def add_spacer(doc: Document, points: float = 4) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(points)
    run = p.add_run("")
    set_run_font(run, size=points)


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float],
    number: str,
    caption: str,
    *,
    font_size: float = 8.5,
    header_fill: str = NAVY_HEX,
    align: list[str] | None = None,
    first_col_bold: bool = False,
) -> None:
    add_caption(doc, "Tabel", number, caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(table, widths)
    set_table_borders(table)
    header = table.rows[0]
    set_repeat_header(header)
    prevent_row_split(header)
    for index, text in enumerate(headers):
        cell = header.cells[index]
        set_cell_shading(cell, header_fill)
        set_cell_margins(cell, top=70, bottom=70, start=90, end=90)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(text)
        set_run_font(run, size=font_size, bold=True, color=WHITE)

    for row_index, values in enumerate(rows):
        row = table.add_row()
        prevent_row_split(row)
        for col_index, value in enumerate(values):
            cell = row.cells[col_index]
            set_cell_margins(cell, top=55, bottom=55, start=90, end=90)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index % 2 == 1:
                set_cell_shading(cell, ZEBRA_HEX)
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(0)
            if align and col_index < len(align):
                p.alignment = {
                    "left": WD_ALIGN_PARAGRAPH.LEFT,
                    "center": WD_ALIGN_PARAGRAPH.CENTER,
                    "right": WD_ALIGN_PARAGRAPH.RIGHT,
                    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                }.get(align[col_index], WD_ALIGN_PARAGRAPH.LEFT)
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(str(value))
            set_run_font(run, size=font_size, bold=(first_col_bold and col_index == 0), color=BLACK)
    add_spacer(doc, 4)


def add_code(doc: Document, code: str, *, font_size: float = 8.5) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Cm(14.0)
    table.rows[0].cells[0].width = Cm(14.0)
    set_table_borders(table, color=BORDER_HEX, size=4)
    cell = table.rows[0].cells[0]
    set_cell_shading(cell, CODE_HEX)
    set_cell_margins(cell, top=90, bottom=90, start=120, end=120)
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lines = code.strip("\n").split("\n")
    for index, line in enumerate(lines):
        run = p.add_run(line)
        set_run_font(run, name="Consolas", size=font_size, color=BLACK)
        if index < len(lines) - 1:
            run.add_break()
    add_spacer(doc, 4)


def add_callout(doc: Document, title: str, text: str, *, fill: str = "EFF6FF", edge: str = ACCENT_HEX) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Cm(14.0)
    table.rows[0].cells[0].width = Cm(14.0)
    set_table_borders(table, color=fill, size=4)
    cell = table.rows[0].cells[0]
    set_cell_shading(cell, fill)
    set_cell_margins(cell, top=110, bottom=110, start=160, end=160)
    p = cell.paragraphs[0]
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(title)
    set_run_font(run, size=10.5, bold=True, color=ACCENT)
    p2 = cell.add_paragraph()
    p2.paragraph_format.first_line_indent = Cm(0)
    p2.paragraph_format.line_spacing = 1.15
    p2.paragraph_format.space_after = Pt(0)
    add_rich_text(p2, text, size=10.5, color=GRAY)
    add_spacer(doc, 4)


# --------------------------------------------------------------------------- #
# Sampul dan bagian awal
# --------------------------------------------------------------------------- #
def build_cover(doc: Document) -> None:
    section = doc.sections[0]
    configure_page(section, top=2.5, bottom=2.5, left=2.5, right=2.5)
    add_page_border(section)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(24)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("LAPORAN FINAL PROJECT")
    set_run_font(run, size=12, bold=True, color=ACCENT, spacing=2.2)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(14)
    run = p.add_run("INTERNET OF THINGS")
    set_run_font(run, size=18, bold=True, color=NAVY, spacing=3.0)
    add_paragraph_border(p, edge="bottom", color=NAVY_HEX, size=12, space=8)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(28)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("STREAMSENSE")
    set_run_font(run, size=44, bold=True, color=NAVY, spacing=4.0)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run("Sistem Pemantauan dan Otomasi Studio Streaming")
    set_run_font(run, size=16, bold=True, color=BLACK)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run("Berbasis ESP32, MQTT, FastAPI, dan Dashboard Web Real-Time")
    set_run_font(run, size=13, color=GRAY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(24)
    run = p.add_run("Studio yang menjaga kualitas konten dan kesehatan kreator, secara otomatis.")
    set_run_font(run, size=11.5, italic=True, color=ACCENT)

    band = doc.add_table(rows=1, cols=1)
    band.alignment = WD_TABLE_ALIGNMENT.CENTER
    band.autofit = False
    band.columns[0].width = Cm(16.0)
    band.rows[0].cells[0].width = Cm(16.0)
    set_table_borders(band, none=True)
    cell = band.rows[0].cells[0]
    set_cell_shading(cell, NAVY_HEX)
    set_cell_margins(cell, top=110, bottom=110, start=100, end=100)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run("6 SENSOR   •   4 AKTUATOR   •   READY TO LIVE   •   ON AIR   •   LAPORAN SESI")
    set_run_font(run, size=9.2, bold=True, color=WHITE, spacing=0.6)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(46)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("Disusun oleh")
    set_run_font(run, size=10.5, color=MUTED)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("Yovi Prayudya Rizky Ramadhani")
    set_run_font(run, size=14, bold=True, color=NAVY)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(18)
    run = p.add_run("NIM 5027251107")
    set_run_font(run, size=10.5, color=GRAY)

    identity = doc.add_table(rows=4, cols=2)
    identity.alignment = WD_TABLE_ALIGNMENT.CENTER
    identity.autofit = False
    widths = [4.0, 8.0]
    for row in identity.rows:
        for index, width in enumerate(widths):
            row.cells[index].width = Cm(width)
    for index, width in enumerate(widths):
        identity.columns[index].width = Cm(width)
    set_table_borders(identity, none=True)
    data = [
        ("Kelas", "C"),
        ("Mata Kuliah", "Internet of Things"),
        ("Dosen Pengampu", "Husni"),
        ("Tanggal", "Desember 2026"),
    ]
    for row, (label, value) in zip(identity.rows, data):
        for cell in row.cells:
            set_cell_margins(cell, top=35, bottom=35, start=80, end=80)
        p = row.cells[0].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(label)
        set_run_font(run, size=10.5, bold=True, color=GRAY)
        p = row.cells[1].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(value)
        set_run_font(run, size=10.5, color=BLACK)


def build_front_matter(doc: Document) -> None:
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    configure_page(section)
    set_page_numbering(section, "lowerRoman", 1)
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    header = section.header
    header.paragraphs[0].text = ""
    footer = section.footer
    footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number(footer.paragraphs[0], size=9)

    heading1(doc, "ABSTRAK", page_break=False, center=True)
    body(
        doc,
        "StreamSense adalah sistem Internet of Things (IoT) yang dirancang untuk memantau dan "
        "mengotomasi kondisi studio streaming. Sistem ini mengintegrasikan enam sensor, yaitu "
        "BH1750 untuk intensitas cahaya, MAX4466 untuk kebisingan, DHT22 untuk suhu dan "
        "kelembapan, MQ-135 untuk kualitas udara relatif, HC-SR04 untuk jarak ke layar, dan PIR "
        "untuk kehadiran, dengan empat aktuator berupa lampu PWM, kipas, buzzer, dan lampu ON AIR. "
        "Data sensor dikirim melalui MQTT ke server FastAPI, divalidasi dengan Pydantic, disimpan "
        "di SQLite, lalu diolah menjadi checklist Ready to Live, skor kesehatan, risiko kelelahan, "
        "serta alert. Dashboard web berbasis WebSocket dan Chart.js menampilkan kondisi studio "
        "secara real-time, sedangkan integrasi OBS WebSocket dan Discord webhook memungkinkan status "
        "ON AIR otomatis serta laporan sesi. Karena perangkat keras belum dirakit, pengembangan dan "
        "pengujian difokuskan pada perangkat lunak dan simulator. Hasil pengujian menunjukkan 21 "
        "automated test lulus, smoke test end-to-end berhasil, dan model Random Forest untuk risiko "
        "kelelahan mencapai MAE 5,59 poin dengan R² 0,914 pada dataset sintetis 5.000 baris. Dengan "
        "demikian, StreamSense berhasil mewujudkan MVP perangkat lunak yang terintegrasi; validasi "
        "perangkat keras, kalibrasi sensor, dan pengujian OBS WebSocket menjadi tahap lanjutan yang "
        "perlu diselesaikan sebelum deployment nyata.",
    )
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6)
    run = p.add_run("Kata kunci: ")
    set_run_font(run, size=11, bold=True, color=NAVY)
    run = p.add_run(
        "Internet of Things, MQTT, ESP32, FastAPI, dashboard real-time, Random Forest, studio streaming"
    )
    set_run_font(run, size=11, italic=True, color=GRAY)

    heading1(doc, "KATA PENGANTAR", page_break=True, center=True)
    body(
        doc,
        "Puji syukur penulis panjatkan kepada Tuhan Yang Maha Esa karena atas rahmat dan "
        "karunia-Nya laporan final project berjudul **StreamSense: Sistem Pemantauan dan "
        "Otomasi Studio Streaming Berbasis ESP32, MQTT, FastAPI, dan Dashboard Web Real-Time** "
        "dapat diselesaikan dengan baik. Laporan ini disusun sebagai salah satu bentuk "
        "pertanggungjawaban atas pelaksanaan final project mata kuliah Internet of Things.",
    )
    body(
        doc,
        "StreamSense berawal dari kebutuhan sederhana: seorang streamer perlu menjaga kualitas "
        "cahaya, suara, suhu, dan kenyamanan ruangan, tetapi perhatiannya hampir seluruhnya "
        "tersedot ke konten yang sedang dibuat. Pemantauan manual mudah terlewat, terutama ketika "
        "sesi berlangsung lama. Karena itu, penulis merancang sistem yang tidak hanya menampilkan "
        "data sensor, tetapi juga menilai kesiapan studio, mengendalikan aktuator, mengingatkan "
        "postur dan istirahat, serta mengirim laporan sesi secara otomatis.",
    )
    body(
        doc,
        "Penulis menyadari bahwa laporan ini memiliki keterbatasan. Perangkat keras belum dirakit "
        "karena pin mapping ESP32 belum final, sehingga pengujian utama dilakukan pada perangkat "
        "lunak dan simulator. Integrasi OBS WebSocket juga belum diuji secara langsung karena server "
        "OBS belum diaktifkan. Keterbatasan tersebut disampaikan secara terbuka di dalam laporan agar "
        "pembaca dapat menilai capaian proyek secara jujur dan melihat arah pengembangan berikutnya.",
    )
    body(
        doc,
        "Pada kesempatan ini penulis mengucapkan terima kasih kepada Bapak Husni selaku dosen "
        "pengampu mata kuliah Internet of Things, keluarga yang selalu memberi dukungan, serta "
        "rekan-rekan Kelas C yang telah memberikan masukan selama proses pengerjaan. Penulis juga "
        "berterima kasih kepada pengelola laboratorium dan seluruh pihak yang membantu kelancaran "
        "proyek ini. Semoga laporan ini bermanfaat bagi pembaca dan menjadi pijakan yang baik untuk "
        "pengembangan StreamSense selanjutnya.",
    )
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(18)
    run = p.add_run("Desember 2026")
    set_run_font(run, size=12, color=BLACK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(30)
    run = p.add_run("Penulis")
    set_run_font(run, size=12, bold=True, color=NAVY)

    heading1(doc, "DAFTAR ISI", page_break=True, center=True)
    add_toc_field(doc, 'TOC \\o "1-2" \\h \\z \\u', "Daftar isi akan diperbarui otomatis oleh Word.")

    heading1(doc, "DAFTAR GAMBAR", page_break=True, center=True)
    add_toc_field(doc, 'TOC \\h \\z \\t "Caption Gambar,1"', "Daftar gambar akan diperbarui otomatis oleh Word.")

    heading1(doc, "DAFTAR TABEL", page_break=True, center=True)
    add_toc_field(doc, 'TOC \\h \\z \\t "Caption Tabel,1"', "Daftar tabel akan diperbarui otomatis oleh Word.")

    heading1(doc, "DAFTAR SINGKATAN", page_break=True, center=True)
    abbreviations = [
        ("API", "Application Programming Interface"),
        ("CSV", "Comma-Separated Values"),
        ("GPIO", "General-Purpose Input/Output"),
        ("HTTP", "Hypertext Transfer Protocol"),
        ("IoT", "Internet of Things"),
        ("JSON", "JavaScript Object Notation"),
        ("MAE", "Mean Absolute Error"),
        ("ML", "Machine Learning"),
        ("MQTT", "Message Queuing Telemetry Transport"),
        ("OBS", "Open Broadcaster Software"),
        ("PWM", "Pulse Width Modulation"),
        ("R²", "Koefisien determinasi"),
        ("REST", "Representational State Transfer"),
        ("SQL", "Structured Query Language"),
        ("UI", "User Interface"),
        ("URL", "Uniform Resource Locator"),
        ("WebSocket", "Protokol komunikasi dua arah berbasis TCP"),
    ]
    add_table(
        doc,
        ["Singkatan", "Kepanjangan"],
        [[a, b] for a, b in abbreviations],
        [4.0, 10.0],
        "",
        "",
        font_size=9.5,
        first_col_bold=True,
    )


# --------------------------------------------------------------------------- #
# Bab 1 dan Bab 2
# --------------------------------------------------------------------------- #
def build_chapter1(doc: Document) -> None:
    heading1(doc, "BAB 1  PENDAHULUAN", page_break=False)

    heading2(doc, "1.1  Latar Belakang")
    body(
        doc,
        "Industri konten digital berkembang sangat cepat. Streamer, YouTuber, VTuber, dan kreator "
        "konten lainnya kini menghasilkan siaran langsung sebagai aktivitas utama. Kualitas siaran "
        "tidak hanya ditentukan oleh kamera atau mikrofon, tetapi juga oleh lingkungan studio: "
        "pencahayaan wajah yang konsisten, kebisingan ruangan yang terkendali, suhu dan kelembapan "
        "yang nyaman, udara yang tidak pengap, serta posisi duduk yang sehat. Semua faktor tersebut "
        "saling memengaruhi kualitas tayangan dan kesehatan kreator.",
    )
    body(
        doc,
        "Pada praktiknya, pemantauan lingkungan studio masih dilakukan secara manual. Kreator "
        "menyalakan lampu, menutup jendela, menyalakan kipas, atau mengatur posisi duduk berdasarkan "
        "perasaan dan pengalaman. Cara ini kurang andal karena perhatian utama tercurah pada konten. "
        "Akibatnya, masalah seperti wajah terlalu gelap, suara bising, ruangan panas, atau postur "
        "terlalu dekat dengan layar baru disadari setelah siaran berlangsung lama. Padahal, koreksi "
        "yang terlambat dapat menurunkan kualitas rekaman dan meningkatkan risiko kelelahan.",
    )
    body(
        doc,
        "Internet of Things (IoT) menawarkan pendekatan yang lebih sistematis. Perangkat fisik yang "
        "dilengkapi sensor dan aktuator dapat mengumpulkan data, mengirimkannya melalui jaringan, "
        "lalu mengambil tindakan secara otomatis. Pola sense-think-act ini memungkinkan studio "
        "memantau kondisinya sendiri, memberi peringatan ketika ada nilai yang keluar dari batas "
        "ideal, dan menyesuaikan lingkungan tanpa campur tangan pengguna [1], [2]. Protokol MQTT "
        "banyak dipilih untuk aplikasi semacam ini karena ringan, hemat bandwidth, dan menggunakan "
        "model publish/subscribe yang longgar [3].",
    )
    body(
        doc,
        "StreamSense dikembangkan sebagai jawaban atas kebutuhan tersebut. Sistem ini memadukan enam "
        "sensor, empat aktuator, server lokal, dashboard real-time, integrasi OBS, notifikasi Discord, "
        "dan model pembelajaran mesin untuk memperkirakan risiko kelelahan. Berbeda dari pemantau "
        "ruangan umum yang hanya menampilkan angka, StreamSense menutup rantai kendali: data sensor "
        "dinilai, aktuator digerakkan, pengguna diberi alert, dan sesi direkap menjadi laporan. "
        "Dengan demikian, sistem tidak berhenti pada observasi, tetapi membantu kreator mengambil "
        "keputusan sebelum dan selama siaran.",
    )
    body(
        doc,
        "Gagasan awal StreamSense mencakup enam sensor dan empat aktuator, dengan penekanan pada "
        "fitur Ready to Live, skor kesehatan kreator, pengingat istirahat, serta laporan sesi [19]. "
        "Proyek ini kemudian diimplementasikan sebagai perangkat lunak yang dapat didemokan tanpa "
        "perangkat keras melalui simulator. Pendekatan software-first dipilih karena pin mapping "
        "ESP32 belum final dan komponen belum dirakit. Meskipun demikian, kontrak data, topik MQTT, "
        "API, dan perilaku sistem sudah disusun agar firmware dapat menyusul tanpa mengubah "
        "arsitektur utama.",
    )
    body(
        doc,
        "Laporan ini mendokumentasikan proses perancangan, implementasi, dan pengujian StreamSense. "
        "Fokus pembahasan adalah perangkat lunak yang telah berjalan, bukti pengujian yang tersedia, "
        "serta batasan yang masih terbuka. Dengan cara ini, pembaca memperoleh gambaran yang utuh "
        "tentang capaian proyek sekaligus mengetahui langkah yang diperlukan sebelum sistem dipakai "
        "pada studio nyata.",
    )

    heading2(doc, "1.2  Rumusan Masalah")
    numbered_list(
        doc,
        [
            "Bagaimana merancang sistem pemantauan studio yang mengintegrasikan enam sensor dan empat aktuator dengan ESP32, MQTT, dan server FastAPI?",
            "Bagaimana mengolah data sensor menjadi checklist Ready to Live, skor kesehatan, risiko kelelahan, dan alert yang mudah dipahami pengguna?",
            "Bagaimana mengotomasi lampu, kipas, buzzer, dan lampu ON AIR berdasarkan kondisi studio serta status siaran?",
            "Bagaimana memvalidasi sistem ketika perangkat keras belum tersedia, sehingga perangkat lunak tetap dapat diuji secara objektif?",
            "Sejauh mana implementasi perangkat lunak memenuhi tujuan proyek, dan apa saja keterbatasan yang perlu diselesaikan pada tahap berikutnya?",
        ],
    )

    heading2(doc, "1.3  Tujuan")
    numbered_list(
        doc,
        [
            "Membangun MVP StreamSense yang terdiri atas server FastAPI, dashboard web, jembatan MQTT, penyimpanan SQLite, dan simulator perangkat.",
            "Mengimplementasikan logika penilaian studio, manajemen sesi, alert, serta otomasi aktuator yang sesuai dengan kebutuhan streamer.",
            "Mengintegrasikan OBS WebSocket dan Discord webhook untuk status ON AIR serta pelaporan sesi otomatis.",
            "Melatih dan mengintegrasikan model pembelajaran mesin untuk memperkirakan risiko kelelahan, dengan heuristic sebagai cadangan.",
            "Menguji perangkat lunak melalui automated test dan smoke test end-to-end, lalu mendokumentasikan hasil serta batasannya secara jujur.",
        ],
    )

    heading2(doc, "1.4  Manfaat")
    body(
        doc,
        "Secara praktis, StreamSense membantu kreator menjaga kualitas siaran dan kesehatan selama "
        "bekerja. Checklist Ready to Live mempercepat persiapan, otomasi lampu dan kipas mengurangi "
        "pekerjaan manual, sedangkan pengingat postur dan istirahat membantu mencegah kebiasaan duduk "
        "yang kurang baik. Laporan sesi memberi umpan balik yang dapat dipakai untuk memperbaiki "
        "pengaturan studio pada sesi berikutnya.",
    )
    bullet_list(
        doc,
        [
            "**Bagi kreator:** lingkungan studio lebih terkendali, kualitas cahaya dan audio lebih konsisten, serta risiko kelelahan dapat dipantau.",
            "**Bagi pembelajaran:** proyek ini menjadi contoh integrasi IoT, web real-time, basis data, integrasi perangkat lunak eksternal, dan pembelajaran mesin dalam satu sistem.",
            "**Bagi pengembang berikutnya:** kontrak data, topik MQTT, API, dan struktur kode disusun modular sehingga firmware ESP32 dan fitur baru dapat ditambahkan tanpa membongkar arsitektur.",
            "**Bagi mata kuliah Internet of Things:** proyek ini menunjukkan bagaimana sensor, aktuator, jaringan, dan aplikasi dapat dirangkai menjadi solusi yang berorientasi pengguna.",
        ],
    )

    heading2(doc, "1.5  Batasan Masalah")
    numbered_list(
        doc,
        [
            "Perangkat keras belum dirakit dan firmware ESP32 belum dibuat karena pin mapping final belum tersedia. Pengujian perangkat keras tidak diklaim dalam laporan ini.",
            "Nilai sensor bersifat indikatif. MQ-135 dan MAX4466 menghasilkan indeks relatif, bukan pengukuran kualitas udara atau tekanan suara yang tersertifikasi.",
            "Broker MQTT yang dipakai untuk demo adalah broker publik HiveMQ tanpa autentikasi. Konfigurasi ini tidak ditujukan untuk produksi.",
            "Integrasi OBS WebSocket sudah diimplementasikan, tetapi belum diuji secara langsung karena server OBS WebSocket belum diaktifkan.",
            "Model risiko kelelahan dilatih pada dataset sintetis 5.000 baris. Model ini bukan alat diagnosis medis dan belum divalidasi pada data sesi nyata.",
            "Dashboard bersifat lokal, satu pengguna, dan belum memiliki autentikasi. Dashboard tidak boleh diekspos langsung ke internet tanpa lapisan keamanan tambahan.",
            "Pengujian utama dilakukan pada satu mesin pengembangan, menggunakan simulator, dan belum mencakup uji ketahanan jangka panjang atau banyak perangkat.",
        ],
    )

    heading2(doc, "1.6  Sistematika Penulisan")
    body(
        doc,
        "Laporan ini disusun dalam enam bab. **Bab 1** menjelaskan latar belakang, rumusan masalah, "
        "tujuan, manfaat, batasan, dan sistematika penulisan. **Bab 2** membahas landasan teori tentang "
        "IoT, ESP32, sensor, aktuator, MQTT, FastAPI, WebSocket, SQLite, OBS, Discord, dan Random "
        "Forest. **Bab 3** menyajikan analisis kebutuhan serta perancangan arsitektur, perangkat keras, "
        "kontrak data, basis data, API, dashboard, logika penilaian, model kelelahan, dan rencana "
        "pengujian.",
    )
    body(
        doc,
        "**Bab 4** menjelaskan implementasi setiap komponen, mulai dari struktur proyek, backend, "
        "jembatan MQTT, state machine sesi, scoring engine, model ML, dashboard, simulator, integrasi "
        "OBS dan Discord, penyimpanan data, hingga keamanan konfigurasi. **Bab 5** memaparkan hasil "
        "pengujian unit, integrasi, smoke test, evaluasi skenario, evaluasi model, dashboard, serta "
        "rencana pengujian OBS dan perangkat keras yang belum terlaksana. **Bab 6** berisi kesimpulan "
        "dan saran pengembangan. Daftar pustaka dan lampiran ditempatkan di bagian akhir.",
    )


def build_chapter2(doc: Document) -> None:
    heading1(doc, "BAB 2  LANDASAN TEORI")

    heading2(doc, "2.1  Internet of Things")
    body(
        doc,
        "Internet of Things (IoT) adalah konsep yang menghubungkan objek fisik dengan sensor, "
        "perangkat lunak, dan konektivitas jaringan sehingga objek tersebut dapat mengumpulkan dan "
        "bertukar data. Istilah ini dipopulerkan oleh Ashton pada 1999 dan sejak itu berkembang "
        "menjadi salah satu fondasi transformasi digital [1]. Kajian Atzori, Iera, dan Morabito "
        "menegaskan bahwa nilai IoT tidak hanya terletak pada perangkat, tetapi pada kemampuan "
        "mengubah data menjadi layanan yang berguna bagi pengguna [2].",
    )
    body(
        doc,
        "Arsitektur IoT umumnya dibagi menjadi beberapa lapisan. Lapisan persepsi berisi sensor dan "
        "aktuator; lapisan jaringan menghubungkan perangkat ke internet; lapisan pemrosesan "
        "mengolah data; dan lapisan aplikasi menyajikan informasi kepada pengguna. Pada sistem yang "
        "lebih matang, lapisan pemrosesan dapat berada di cloud, di tepi jaringan (edge), atau di "
        "komputer lokal. Pemilihan lokasi pemrosesan mempertimbangkan latensi, privasi, biaya, dan "
        "keandalan koneksi.",
    )
    body(
        doc,
        "StreamSense menerapkan pola **sense-think-act**. Sensor membaca kondisi studio, server "
        "menghitung skor dan menentukan tindakan, lalu aktuator mengubah lingkungan atau memberi "
        "peringatan. Pola ini membuat sistem tidak sekadar monitoring, tetapi memiliki umpan balik "
        "yang dapat memperbaiki kondisi secara otomatis. Pendekatan serupa banyak dipakai pada "
        "sistem bangunan cerdas untuk mengelola kenyamanan dan energi [18].",
    )

    heading2(doc, "2.2  Protokol Komunikasi untuk IoT")
    body(
        doc,
        "Pemilihan protokol komunikasi sangat memengaruhi konsumsi daya, latensi, dan kemudahan "
        "pengembangan. HTTP bersifat request-response dan mudah dipahami, tetapi header-nya relatif "
        "besar dan kurang efisien untuk pengiriman data sensor berulang. CoAP dirancang untuk "
        "perangkat dengan sumber daya sangat terbatas dan menggunakan model request-response di atas "
        "UDP. WebSocket menyediakan kanal dua arah yang persisten dan cocok untuk dashboard, tetapi "
        "bukan protokol utama untuk telemetri perangkat. MQTT menawarkan model publish/subscribe "
        "yang ringan, decoupled, dan banyak didukung oleh mikrokontroler serta broker populer [3].",
    )
    add_table(
        doc,
        ["Protokol", "Model", "Karakter utama", "Penggunaan pada StreamSense"],
        [
            ["MQTT", "Publish/subscribe", "Header ringan, QoS, retain, topik hierarkis", "Telemetri sensor dan perintah aktuator"],
            ["HTTP", "Request/response", "Mudah, banyak tool, overhead lebih besar", "REST API dashboard dan ingest simulator"],
            ["CoAP", "Request/response", "UDP, sangat ringan, cocok untuk perangkat terbatas", "Tidak dipakai; perangkat masih mampu menjalankan MQTT"],
            ["WebSocket", "Duplex persisten", "Push real-time, koneksi tetap terbuka", "Dashboard menerima state secara real-time"],
        ],
        [2.2, 3.2, 4.6, 4.0],
        "2.1",
        "Perbandingan protokol komunikasi yang relevan untuk sistem IoT.",
        align=["left", "left", "left", "left"],
        first_col_bold=True,
    )
    body(
        doc,
        "StreamSense memakai MQTT untuk jalur perangkat dan WebSocket untuk jalur dashboard. "
        "Kombinasi ini memisahkan dua kebutuhan yang berbeda: MQTT optimal untuk telemetri yang "
        "ringan dan tahan terhadap koneksi tidak stabil, sedangkan WebSocket optimal untuk mendorong "
        "state ke browser tanpa polling berlebihan.",
    )

    heading2(doc, "2.3  Mikrokontroler ESP32")
    body(
        doc,
        "ESP32 adalah mikrokontroler buatan Espressif Systems dengan prosesor dual-core Xtensa LX6, "
        "Wi-Fi 802.11 b/g/n, Bluetooth, dan beragam antarmuka seperti GPIO, ADC, I2C, SPI, UART, dan "
        "PWM LEDC [4]. Pada board DevKit yang umum dipakai, tersedia sekitar 34 pin GPIO, 18 kanal "
        "ADC 12-bit, memori flash 4 MB, dan regulator 3,3 V. Fitur tersebut cukup untuk membaca enam "
        "sensor, mengendalikan empat aktuator, dan menjaga koneksi Wi-Fi secara bersamaan.",
    )
    body(
        doc,
        "ESP32 dipilih karena beberapa alasan. Pertama, Wi-Fi sudah terintegrasi sehingga tidak perlu "
        "modul tambahan. Kedua, dukungan Arduino IDE dan PlatformIO memudahkan pengembangan firmware. "
        "Ketiga, harga board relatif terjangkau dan mudah ditemukan. Keempat, jumlah pin dan kanal ADC "
        "memadai untuk kebutuhan StreamSense. Namun, ada beberapa catatan desain: logika ESP32 bekerja "
        "pada 3,3 V, sehingga sensor 5 V seperti HC-SR04 memerlukan pembagi tegangan pada pin ECHO; "
        "beban seperti lampu strip dan kipas tidak boleh dihubungkan langsung ke GPIO, tetapi melalui "
        "MOSFET atau relay.",
    )

    heading2(doc, "2.4  Sensor")
    body(
        doc,
        "StreamSense menggunakan enam sensor yang mewakili kualitas visual, audio, kenyamanan, "
        "kualitas udara, postur, dan kehadiran. Tabel 2.2 merangkum fungsi serta karakteristik "
        "dasarnya. Rentang dan akurasi pada tabel adalah nilai tipikal dari datasheet; nilai aktual "
        "di lapangan dapat berbeda dan perlu dikalibrasi.",
    )
    add_table(
        doc,
        ["No", "Sensor", "Antarmuka", "Rentang / akurasi tipikal", "Fungsi dalam sistem"],
        [
            ["1", "BH1750", "I2C", "1–65.535 lux; sensitivitas tinggi", "Mengukur cahaya di area wajah sebagai dasar kontrol lampu"],
            ["2", "MAX4466", "ADC analog", "Gain dapat diatur; output relatif", "Mendeteksi level kebisingan ruangan secara indikatif"],
            ["3", "DHT22", "Digital one-wire", "-40–80 °C, ±0,5 °C; 0–100% RH, ±2–5%", "Mengukur suhu dan kelembapan ruangan"],
            ["4", "MQ-135", "ADC analog", "Indeks relatif 0–100; perlu pemanasan", "Menunjukkan kualitas udara relatif (pengap atau tidak)"],
            ["5", "HC-SR04", "Trig/Echo digital", "2–400 cm, akurasi sekitar ±3 mm", "Mengukur jarak pengguna ke layar untuk pemeriksaan postur"],
            ["6", "PIR HC-SR501", "Digital", "Jangkauan 3–7 m, sudut deteksi sekitar 100°", "Mendeteksi kehadiran untuk memulai dan mengakhiri sesi"],
        ],
        [0.8, 2.5, 2.4, 3.6, 4.7],
        "2.2",
        "Sensor yang digunakan pada StreamSense beserta fungsi dan karakteristiknya.",
        align=["center", "left", "left", "left", "left"],
        first_col_bold=True,
    )
    body(
        doc,
        "BH1750 dipilih karena keluarannya sudah digital dan tidak memerlukan kalibrasi analog yang "
        "rumit. DHT22 dipilih karena rentang suhu dan kelembapannya lebih baik daripada DHT11. "
        "MQ-135 dan MAX4466 sengaja dipakai sebagai indikator relatif: keduanya murah dan cukup untuk "
        "mendeteksi perubahan tren, tetapi tidak dapat menggantikan alat ukur profesional. HC-SR04 "
        "memberi jarak yang cukup akurat untuk mendeteksi posisi duduk terlalu dekat, sedangkan PIR "
        "memberi sinyal kehadiran yang sederhana dan berdaya rendah.",
    )
    add_callout(
        doc,
        "Catatan kalibrasi",
        "Nilai MQ-135 dan MAX4466 adalah indeks relatif, bukan ppm atau dB SPL tersertifikasi. "
        "Keduanya perlu dipanaskan dan dikalibrasi dengan baseline ruangan. Untuk laporan dan demo, "
        "yang dinilai adalah konsistensi tren dan ambang batas internal, bukan ketelitian metrologi.",
    )

    heading2(doc, "2.5  Aktuator")
    body(
        doc,
        "Aktuator mengubah keputusan sistem menjadi tindakan fisik. StreamSense menggunakan empat "
        "aktuator: lampu LED strip dengan kontrol PWM, kipas melalui relay, buzzer untuk peringatan "
        "postur, dan lampu ON AIR untuk menandakan status siaran. Tabel 2.3 merangkum cara "
        "pengendalian dan fungsi masing-masing.",
    )
    add_table(
        doc,
        ["No", "Aktuator", "Pengendalian", "Fungsi"],
        [
            ["1", "LED strip key light", "PWM 0–100% melalui MOSFET", "Menjaga pencahayaan wajah mendekati target 500 lux"],
            ["2", "Kipas mini", "Relay on/off dengan histeresis 28 °C dan 26 °C", "Menurunkan suhu saat ruangan panas dan mencegah relay berkedip"],
            ["3", "Buzzer", "Digital on/off", "Memberi peringatan lokal saat pengguna terlalu dekat ke layar"],
            ["4", "Lampu ON AIR", "Digital on/off dari status OBS atau manual", "Menandakan bahwa stream atau recording sedang berlangsung"],
        ],
        [0.8, 3.0, 5.0, 5.2],
        "2.3",
        "Aktuator yang digunakan pada StreamSense dan cara pengendaliannya.",
        align=["center", "left", "left", "left"],
        first_col_bold=True,
    )
    body(
        doc,
        "Kontrol lampu memakai PWM karena intensitas cahaya perlu disesuaikan secara halus, bukan "
        "sekadar on/off. Kipas memakai relay karena beban motor lebih mudah ditangani dengan sakelar "
        "mekanis/optik. Buzzer dipakai untuk umpan balik lokal yang langsung terasa, sedangkan lampu "
        "ON AIR memberi sinyal visual kepada orang di sekitar studio. Prinsip keselamatan yang "
        "dipakai adalah memisahkan jalur daya beban dari jalur logika 3,3 V dan menggunakan driver "
        "yang sesuai.",
    )

    heading2(doc, "2.6  MQTT")
    body(
        doc,
        "MQTT adalah protokol pesan ringan yang berjalan di atas TCP/IP dan menggunakan model "
        "publish/subscribe. Publisher mengirim pesan ke sebuah topik, broker meneruskan pesan kepada "
        "subscriber yang berlangganan topik tersebut, dan keduanya tidak perlu saling mengenal [3]. "
        "Topik berbentuk hierarki dengan pemisah garis miring, misalnya "
        "`streamsense/sensors`. Wildcard `+` mencakup satu level dan `#` mencakup semua level di "
        "bawahnya.",
    )
    add_table(
        doc,
        ["QoS", "Jaminan pengiriman", "Risiko", "Penggunaan umum"],
        [
            ["0", "Paling banyak sekali (at most once)", "Pesan dapat hilang", "Telemetri sensor yang toleran terhadap kehilangan sesekali"],
            ["1", "Minimal sekali (at least once)", "Pesan dapat terduplikasi", "Perintah yang penting dan boleh idempoten"],
            ["2", "Tepat sekali (exactly once)", "Overhead handshake paling besar", "Transaksi yang tidak boleh duplikat"],
        ],
        [1.6, 5.0, 3.4, 4.0],
        "2.4",
        "Tingkat QoS MQTT dan implikasinya.",
        align=["center", "left", "left", "left"],
        first_col_bold=True,
    )
    body(
        doc,
        "Fitur penting lain adalah **retain**, yaitu broker menyimpan pesan terakhir pada suatu topik "
        "sehingga subscriber baru langsung menerima nilai terakhir, dan **Last Will and Testament** "
        "yang mengirim pesan otomatis ketika klien terputus tanpa pemberitahuan. StreamSense memakai "
        "retain untuk topik `state` dan `onair`, tetapi tidak mempercayai pesan retained lama pada "
        "topik `onair` saat server baru mulai. Kebijakan ini mencegah dashboard tiba-tiba berstatus "
        "ON AIR hanya karena broker masih menyimpan pesan dari sesi sebelumnya.",
    )

    heading2(doc, "2.7  FastAPI, WebSocket, dan SQLite")
    body(
        doc,
        "FastAPI adalah framework web Python berbasis ASGI yang mendukung pemrograman asinkron, "
        "validasi data dengan Pydantic, dokumentasi OpenAPI otomatis, dan pengujian melalui "
        "TestClient [13]. FastAPI cocok untuk StreamSense karena server harus menangani ingest sensor, "
        "perintah aktuator, WebSocket, dan tugas latar belakang secara bersamaan. Uvicorn dipakai "
        "sebagai server ASGI yang menjalankan aplikasi.",
    )
    body(
        doc,
        "WebSocket menyediakan koneksi dua arah yang tetap terbuka sehingga server dapat mendorong "
        "state terbaru ke browser tanpa menunggu permintaan. Pada StreamSense, server membroadcast "
        "state setiap detik melalui WebSocket. Jika koneksi terputus, dashboard mencoba menyambung "
        "ulang dengan exponential backoff dan tetap memakai polling REST setiap lima detik sebagai "
        "cadangan.",
    )
    body(
        doc,
        "SQLite adalah basis data relasional tertanam yang tidak memerlukan server terpisah. SQLite "
        "mendukung transaksi ACID, indeks, dan mode WAL yang memungkinkan pembacaan dan penulisan "
        "berjalan lebih lancar [14]. Untuk aplikasi lokal satu pengguna seperti StreamSense, SQLite "
        "memberi keseimbangan yang baik antara kesederhanaan operasional dan kemampuan query. Data "
        "yang disimpan mencakup bacaan sensor, event, dan ringkasan sesi.",
    )

    heading2(doc, "2.8  Dashboard dan Chart.js")
    body(
        doc,
        "Dashboard StreamSense dibangun dengan HTML, CSS, dan JavaScript tanpa framework berat. "
        "Pendekatan ini menjaga ukuran aplikasi tetap kecil, mudah dirawat, dan tidak membutuhkan "
        "proses build. Chart.js dipakai untuk menampilkan grafik waktu nyata karena ringan, "
        "mendukung canvas, dan mudah dikonfigurasi [16]. Berkas Chart.js disimpan secara lokal di "
        "folder `static/vendor` agar dashboard tetap berfungsi tanpa akses internet.",
    )
    body(
        doc,
        "Tema gelap dipilih karena sesuai dengan konteks studio dan mengurangi silau di ruangan yang "
        "pencahayaannya diatur. Warna status dibuat konsisten: hijau untuk kondisi baik, kuning untuk "
        "peringatan, merah untuk kondisi kritis, dan biru untuk informasi. Prinsip desain yang "
        "dipakai adalah hierarki visual yang jelas, label berbahasa Indonesia, serta kontrol yang "
        "mudah dijangkau saat siaran.",
    )

    heading2(doc, "2.9  OBS WebSocket dan Discord Webhook")
    body(
        doc,
        "OBS Studio menyediakan server WebSocket yang memungkinkan aplikasi lain membaca status "
        "streaming atau recording dan mengirim perintah. Protokol obs-websocket versi 5 memakai "
        "autentikasi password dan event asynchronous [15]. StreamSense memanfaatkannya untuk "
        "menyalakan lampu ON AIR secara otomatis ketika OBS mulai streaming atau merekam, lalu "
        "mematikannya ketika berhenti.",
    )
    body(
        doc,
        "Discord webhook adalah URL khusus yang memungkinkan aplikasi mengirim pesan ke channel tanpa "
        "bot penuh [17]. StreamSense memakai webhook untuk mengirim alert, status ON AIR, dan ringkasan "
        "sesi dalam bentuk embed. Webhook cocok untuk kebutuhan ini karena sederhana, tidak perlu "
        "menjalankan bot, dan dapat diuji langsung dari dashboard.",
    )

    heading2(doc, "2.10  Random Forest")
    body(
        doc,
        "Random Forest adalah metode ensemble yang membangun banyak pohon keputusan pada sampel "
        "bootstrap dan subset fitur acak, lalu menggabungkan prediksinya. Untuk regresi, hasil akhir "
        "adalah rata-rata prediksi seluruh pohon [11]. Metode ini relatif tahan terhadap overfitting "
        "pada data tabular berukuran kecil hingga menengah, tidak memerlukan normalisasi fitur, dan "
        "dapat memberikan feature importance yang mudah diinterpretasikan.",
    )
    body(
        doc,
        "StreamSense memakai Random Forest karena data kelelahan memiliki fitur numerik yang "
        "terbatas, hubungan non-linear, dan kebutuhan interpretasi. Implementasi dilakukan dengan "
        "scikit-learn [12]. Evaluasi memakai Mean Absolute Error (MAE) untuk mengukur rata-rata "
        "kesalahan absolut dalam poin 0–100, dan R² untuk mengukur proporsi variansi target yang "
        "dapat dijelaskan model. Model ini bukan alat diagnosis medis; prediksinya adalah perkiraan "
        "berbasis fitur sesi dan lingkungan.",
    )

    heading2(doc, "2.11  Penelitian dan Proyek Terkait")
    body(
        doc,
        "Pemantauan ruangan berbasis ESP32 dan MQTT sudah banyak dilakukan, umumnya dengan sensor "
        "suhu, kelembapan, dan cahaya. Proyek semacam itu membuktikan bahwa mikrokontroler murah "
        "mampu mengirim data ke broker dan dashboard. Namun, sebagian besar berhenti pada visualisasi "
        "dan alert dasar. StreamSense mencoba melangkah lebih jauh dengan menggabungkan penilaian "
        "kesiapan studio, otomasi aktuator, manajemen sesi, integrasi OBS, laporan Discord, dan "
        "prediksi kelelahan dalam satu sistem.",
    )
    body(
        doc,
        "Pada domain kenyamanan bangunan, penelitian tentang kontrol pencahayaan dan HVAC menunjukkan "
        "bahwa umpan balik sensor dapat menghemat energi sekaligus meningkatkan kenyamanan [18]. "
        "StreamSense mengadopsi semangat yang sama dalam skala kecil: lampu mengejar target lux dan "
        "kipas menyala berdasarkan suhu, dengan histeresis untuk mencegah aktuasi berlebihan. "
        "Perbedaannya, target utama StreamSense adalah kualitas konten dan kesehatan kreator, bukan "
        "efisiensi energi gedung.",
    )
    body(
        doc,
        "Pada domain kesehatan, kelelahan dan burnout dipengaruhi oleh durasi kerja, lingkungan, dan "
        "kebiasaan istirahat. Organisasi Kesehatan Dunia mengklasifikasikan burnout sebagai fenomena "
        "okupasional, bukan diagnosis medis [21]. Karena itu, StreamSense memposisikan skor "
        "kelelahan sebagai alat bantu kesadaran diri, bukan pengganti penilaian profesional. "
        "Pendekatan ini juga menjaga agar fitur kesehatan tidak memberi klaim yang berlebihan.",
    )


if __name__ == "__main__":
    document = Document()
    configure_styles(document)
    document.core_properties.title = "Laporan Final Project Internet of Things - StreamSense"
    document.core_properties.author = "Yovi Prayudya Rizky Ramadhani"
    document.core_properties.subject = "Sistem Pemantauan dan Otomasi Studio Streaming Berbasis ESP32, MQTT, FastAPI, dan Dashboard Web Real-Time"
    document.core_properties.keywords = "IoT, MQTT, ESP32, FastAPI, StreamSense, OBS, Random Forest"
    build_cover(document)
    build_front_matter(document)
    build_chapter1(document)
    build_chapter2(document)
    document.save(OUTPUT)
    print(f"Laporan awal disimpan di {OUTPUT}")
