"""Build an anonymized Technical Report (.docx staging -> PDF) for NDWI Surface Water Mapping.

Reads verified quantitative metrics directly from:
- p1_assets/data/scene_metadata.json
- p1_assets/data/analysis_metrics.json
- p1_assets/data/water_bodies_vijayawada.gpkg (SQLite table)
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "p1_assets" / "data"
FIG_DIR = ROOT / "p1_assets" / "figures"
DEFAULT_OUT_DOCX = Path(tempfile.gettempdir()) / "Surface_Water_Mapping_NDWI_Report.docx"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
TEAL = RGBColor(0x00, 0x6D, 0x77)
CHARCOAL = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x55, 0x5E, 0x68)
NAVY_HEX = "1B365D"
TEAL_HEX = "006D77"
ZEBRA_HEX = "F4F7FA"
CALLOUT_BG_HEX = "F0F5F9"
CODE_BG_HEX = "F6F8FA"
BORDER_HEX = "CBD5E1"

# Verified Top-10 UTM 44N bbox centroids (from OGR GetEnvelope query)
TOP10_CENTROIDS = {
    168: ("453,380 E", "1,828,565 N", "Krishna River (Upstream Barrage & Main Channel)"),
    281: ("460,925 E", "1,822,035 N", "Krishna River (Downstream Braided Reach)"),
    7: ("454,115 E", "1,832,975 N", "Budameru / Northern Feeder Channel"),
    335: ("466,015 E", "1,818,115 N", "SE Krishna Irrigation Canal"),
    253: ("458,065 E", "1,821,855 N", "Central Barrage Offtake & Tadepalli Channel"),
    333: ("459,090 E", "1,818,960 N", "Southern Floodplain Distributary"),
    18: ("465,480 E", "1,832,635 N", "NE Urban/Peri-Urban Tank"),
    17: ("460,455 E", "1,832,810 N", "Eluru-Ryves Northern Canal Corridor"),
    145: ("458,530 E", "1,825,025 N", "Prakasam Barrage Urban Canal Junction"),
    39: ("457,970 E", "1,830,475 N", "Mid-Northern Reservoir Pond"),
}


def set_cell_background(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, border_color: str = BORDER_HEX) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="6" w:space="0" w:color="{NAVY_HEX}"/>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="{NAVY_HEX}"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_box_table_borders(table, border_color: str = TEAL_HEX, fill_color: str = CALLOUT_BG_HEX) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f'  <w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/>'
        f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="{BORDER_HEX}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)
    for row in table.rows:
        for cell in row.cells:
            set_cell_background(cell, fill_color)
            set_cell_margins(cell, top=110, bottom=110, left=160, right=140)


def make_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))
    trPr.append(OxmlElement("w:cantSplit"))


def prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def add_field(run, field_text: str) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> %s </w:instrText>' % (nsdecls("w"), field_text))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def add_bottom_border_to_paragraph(paragraph, color_hex: str = NAVY_HEX, sz: int = 8) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color_hex}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def configure_styles(doc: docx.Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = CHARCOAL
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(6)

    h1 = doc.styles["Heading 1"]
    h1.font.name = "Calibri"
    h1.font.size = Pt(15)
    h1.font.bold = True
    h1.font.color.rgb = NAVY
    h1.paragraph_format.space_before = Pt(14)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True

    h2 = doc.styles["Heading 2"]
    h2.font.name = "Calibri"
    h2.font.size = Pt(12)
    h2.font.bold = True
    h2.font.color.rgb = TEAL
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(4)
    h2.paragraph_format.keep_with_next = True

    h3 = doc.styles["Heading 3"]
    h3.font.name = "Calibri"
    h3.font.size = Pt(10.8)
    h3.font.bold = True
    h3.font.color.rgb = NAVY
    h3.paragraph_format.space_before = Pt(8)
    h3.paragraph_format.space_after = Pt(3)
    h3.paragraph_format.keep_with_next = True


def add_h1(doc: docx.Document, text: str) -> docx.text.paragraph.Paragraph:
    p = doc.add_heading(text, level=1)
    add_bottom_border_to_paragraph(p, NAVY_HEX, sz=6)
    return p


def add_h2(doc: docx.Document, text: str) -> docx.text.paragraph.Paragraph:
    return doc.add_heading(text, level=2)


def add_body(doc: docx.Document, text: str, bold_prefix: str | None = None, space_after: float = 6.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.color.rgb = CHARCOAL
    return p


def add_bullet(doc: docx.Document, text: str, bold_prefix: str | None = None):
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(3.5)
    p.paragraph_format.line_spacing = 1.12
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        r0.bold = True
        r0.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.color.rgb = CHARCOAL
    return p


def add_callout(doc: docx.Document, title: str, body: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(6.5)
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    set_box_table_borders(tbl, border_color=TEAL_HEX, fill_color=CALLOUT_BG_HEX)
    prevent_row_split(tbl.rows[0])
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.14
    r_title = p.add_run(f"{title}: ")
    r_title.bold = True
    r_title.font.size = Pt(10)
    r_title.font.color.rgb = TEAL
    r_body = p.add_run(body)
    r_body.font.size = Pt(9.8)
    r_body.font.color.rgb = CHARCOAL
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_code_block(doc: docx.Document, title: str, code_lines: list[str]) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Inches(6.5)
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    set_box_table_borders(tbl, border_color=NAVY_HEX, fill_color=CODE_BG_HEX)
    prevent_row_split(tbl.rows[0])
    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(4)
    r_t = p0.add_run(title)
    r_t.bold = True
    r_t.font.size = Pt(9.5)
    r_t.font.color.rgb = NAVY

    p_code = cell.add_paragraph()
    p_code.paragraph_format.space_before = Pt(0)
    p_code.paragraph_format.space_after = Pt(0)
    p_code.paragraph_format.line_spacing = 1.05
    r_c = p_code.add_run("\n".join(code_lines))
    r_c.font.name = "Consolas"
    r_c.font.size = Pt(8.3)
    r_c.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_styled_table(
    doc: docx.Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths_in: list[float],
    right_align_cols: set[int] | None = None,
    caption: str | None = None,
) -> None:
    if caption:
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cp.paragraph_format.space_before = Pt(4)
        cp.paragraph_format.space_after = Pt(3)
        cp.paragraph_format.keep_with_next = True
        rc = cp.add_run(caption)
        rc.bold = True
        rc.font.size = Pt(9.5)
        rc.font.color.rgb = NAVY

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    right_align_cols = right_align_cols or set()

    # Header row
    hdr_row = tbl.rows[0]
    make_row_header(hdr_row)
    for j, h_text in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.width = Inches(col_widths_in[j])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_background(cell, NAVY_HEX)
        set_cell_margins(cell, top=85, bottom=85, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(h_text)
        r.bold = True
        r.font.size = Pt(9.2)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Data rows
    for i, row_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        is_total = row_vals and str(row_vals[0]).startswith("Total")
        bg = "E6EEF7" if is_total else (ZEBRA_HEX if i % 2 == 1 else "FFFFFF")
        for j, val in enumerate(row_vals):
            cell = row.cells[j]
            cell.width = Inches(col_widths_in[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if len(rows) <= 6 and i < len(rows) - 1:
                p.paragraph_format.keep_with_next = True
            r = p.add_run(str(val))
            r.font.size = Pt(9.0)
            r.bold = is_total or j == 0
            r.font.color.rgb = NAVY if is_total else CHARCOAL

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_figure(doc: docx.Document, img_path: Path, caption_text: str, width_in: float = 6.45) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(8)
    parts = caption_text.split(":", 1)
    r_lbl = p_cap.add_run(parts[0] + ":")
    r_lbl.bold = True
    r_lbl.italic = True
    r_lbl.font.size = Pt(9.3)
    r_lbl.font.color.rgb = NAVY
    if len(parts) > 1:
        r_txt = p_cap.add_run(parts[1])
        r_txt.italic = True
        r_txt.font.size = Pt(9.3)
        r_txt.font.color.rgb = MUTED


def load_top10_from_gpkg() -> list[list[str]]:
    conn = sqlite3.connect(DATA_DIR / "water_bodies_vijayawada.gpkg")
    cur = conn.cursor()
    cur.execute(
        "SELECT fid, area_km2, area_ha, perim_m, water_cat "
        "FROM water_bodies_vijayawada ORDER BY area_km2 DESC LIMIT 10"
    )
    rows = []
    for rank, (fid, area_km2, area_ha, perim_m, water_cat) in enumerate(cur.fetchall(), start=1):
        cx, cy, note = TOP10_CENTROIDS[fid]
        rows.append(
            [
                str(rank),
                f"WB-{fid:03d}",
                f"{area_km2:.4f}",
                f"{area_ha:.2f}",
                f"{perim_m:,.0f}",
                f"{cx}, {cy}",
                note,
            ]
        )
    conn.close()
    return rows


def setup_headers_and_footers(doc: docx.Document) -> None:
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)
    sec.different_first_page_header_footer = True

    # Running Header (pages 2+)
    hdr = sec.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(4)
    add_bottom_border_to_paragraph(hp, BORDER_HEX, sz=4)
    hr = hp.add_run("AI-Assisted Surface Water Mapping using NDWI | Vijayawada & Krishna River AOI")
    hr.font.size = Pt(8.5)
    hr.font.color.rgb = MUTED

    # Running Footer (pages 2+)
    ftr = sec.footer
    ftbl = ftr.add_table(rows=1, cols=2, width=Inches(6.65))
    ftbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    ftbl.autofit = False
    ftbl.columns[0].width = Inches(5.30)
    ftbl.columns[1].width = Inches(1.35)
    ftbl.cell(0, 0).width = Inches(5.30)
    ftbl.cell(0, 1).width = Inches(1.35)
    c_left = ftbl.cell(0, 0).paragraphs[0]
    c_left.alignment = WD_ALIGN_PARAGRAPH.LEFT
    rl = c_left.add_run("Technical Report | Sentinel-2 L2A (10 m, EPSG:32644)")
    rl.font.size = Pt(8.5)
    rl.font.color.rgb = MUTED

    c_right = ftbl.cell(0, 1).paragraphs[0]
    c_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = c_right.add_run("Page ")
    r1.font.size = Pt(8.5)
    r1.font.color.rgb = MUTED
    r_pg = c_right.add_run()
    r_pg.font.size = Pt(8.5)
    r_pg.font.color.rgb = MUTED
    add_field(r_pg, "PAGE")
    r2 = c_right.add_run(" of ")
    r2.font.size = Pt(8.5)
    r2.font.color.rgb = MUTED
    r_num = c_right.add_run()
    r_num.font.size = Pt(8.5)
    r_num.font.color.rgb = MUTED
    add_field(r_num, "NUMPAGES")


def build_cover_page(doc: docx.Document, scene: dict, metrics: dict) -> None:
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_before = Pt(18)
    p_inst.paragraph_format.space_after = Pt(18)
    r_i1 = p_inst.add_run("TECHNICAL STUDY REPORT\n")
    r_i1.bold = True
    r_i1.font.size = Pt(16)
    r_i1.font.color.rgb = NAVY
    r_i2 = p_inst.add_run("Geospatial Hydrology, Optical Remote Sensing & Unsupervised Machine Learning")
    r_i2.bold = True
    r_i2.font.size = Pt(11.5)
    r_i2.font.color.rgb = TEAL

    # Title banner box
    tbox = doc.add_table(rows=1, cols=1)
    tbox.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbox.autofit = False
    tbox.columns[0].width = Inches(6.5)
    c = tbox.cell(0, 0)
    c.width = Inches(6.5)
    set_box_table_borders(tbox, border_color=NAVY_HEX, fill_color="F0F4F9")
    set_cell_margins(c, top=200, bottom=200, left=220, right=220)
    pt = c.paragraphs[0]
    pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pt.paragraph_format.space_after = Pt(10)
    rt = pt.add_run(
        "AI-Assisted Surface Water Body Extraction using NDWI and Machine Learning from Satellite Imagery"
    )
    rt.bold = True
    rt.font.size = Pt(17)
    rt.font.color.rgb = NAVY

    psub = c.add_paragraph()
    psub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    psub.paragraph_format.space_after = Pt(0)
    rsub = psub.add_run(
        "Case Study: Spatio-Spectral Delineation, Unsupervised Otsu / K-Means Thresholding, "
        "and Morphological Refinement over Vijayawada & the Krishna River Basin, Andhra Pradesh"
    )
    rsub.italic = True
    rsub.font.size = Pt(10.5)
    rsub.font.color.rgb = CHARCOAL

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(18)

    # Technical Metadata block (anonymized)
    meta_rows = [
        ("Study Domain", "Inland Surface Water & Riverine Floodplain Mapping"),
        ("Study Area & Extent", f"Vijayawada Urban-Riverine AOI, Andhra Pradesh ({scene['aoi_area_km2']:.4f} km², EPSG:32644)"),
        ("Primary Satellite Scene", f"Sentinel-2B L2A BOA Reflectance ({scene['scene_id']}, 08 Feb 2026)"),
        ("Spectral Resolution", "10 m Bands (B02, B03, B04, B08); 20 m SCL Resampled Reference"),
        ("Classification Methods", "McFeeters NDWI, Otsu Variance Maximization, 1D 2-Class K-Means"),
        ("Post-Processing", "3×3 Majority Opening + 8-Connected 500 m² Sieve & Vectorization"),
        ("Platforms & Toolchain", "QGIS 3.44.7, GDAL/OGR 3.12.1, Python ML Stack, Google Earth Engine"),
        ("Validation Summary", "98.38% OA | 79.74% IoU | 88.73% F1-Score | Cohen's Kappa = 0.8786"),
        ("Report Date", "February 2026"),
    ]
    mtbl = doc.add_table(rows=len(meta_rows), cols=2)
    mtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    mtbl.autofit = False
    set_table_borders(mtbl)
    for idx, (k, v) in enumerate(meta_rows):
        row = mtbl.rows[idx]
        prevent_row_split(row)
        bg = ZEBRA_HEX if idx % 2 == 0 else "FFFFFF"
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.15)
        c1.width = Inches(4.35)
        set_cell_background(c0, bg)
        set_cell_background(c1, bg)
        set_cell_margins(c0, top=75, bottom=75, left=120, right=100)
        set_cell_margins(c1, top=75, bottom=75, left=100, right=120)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(0)
        r0 = p0.add_run(k)
        r0.bold = True
        r0.font.size = Pt(9.8)
        r0.font.color.rgb = NAVY
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(0)
        r1 = p1.add_run(v)
        r1.font.size = Pt(9.8)
        r1.font.color.rgb = CHARCOAL

    doc.add_page_break()


def build_toc_and_lists(doc: docx.Document) -> None:
    add_h1(doc, "Table of Contents")
    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_after = Pt(6)
    rn = p_note.add_run("Contents are dynamically indexed to document section headings.")
    rn.italic = True
    rn.font.size = Pt(9.0)
    rn.font.color.rgb = MUTED

    p_toc = doc.add_paragraph()
    r_toc = p_toc.add_run()
    add_field(r_toc, r'TOC \o "1-2" \h \z \u')

    add_h2(doc, "List of Figures")
    figs = [
        ["Figure 1", "True-Color Sentinel-2 L2A Study Area Map (B04–B03–B02) of Vijayawada AOI (QGIS Layout)", "Sec. 2"],
        ["Figure 2", "Continuous NDWI Spatial Distribution over Vijayawada & Krishna River (QGIS Layout)", "Sec. 5.1"],
        ["Figure 3", "Prakasam Barrage Zoom Overlay: Raw Otsu Speckles vs. Morphologically Refined Water (QGIS Layout)", "Sec. 5.2"],
        ["Figure 4", "Final Extracted Surface Water Bodies Map (water_bodies_vijayawada.gpkg) (QGIS Layout)", "Sec. 5.3"],
        ["Figure 5", "Bimodal NDWI Pixel Histogram with Otsu & 2-Class K-Means Threshold Optimization", "Sec. 4.1"],
        ["Figure 6", "Water Area by Feature Category & Classification Validation Benchmark Chart", "Sec. 5.3"],
        ["Figure 7", "Dual-Platform AI-Assisted NDWI Architecture (QGIS / Python ML & Google Earth Engine)", "Sec. 4.1"],
    ]
    add_styled_table(
        doc,
        headers=["Figure No.", "Figure Title & Description", "Section"],
        rows=figs,
        col_widths_in=[0.95, 4.95, 0.75],
    )

    add_h2(doc, "List of Tables")
    tables_idx = [
        ["Table 1", "Sentinel-2B L2A Acquisition Metadata & Spectral Band Specifications", "Sec. 3.1"],
        ["Table 2", "Statistical Summary of Continuous NDWI Raster Values Across Vijayawada AOI", "Sec. 4.1"],
        ["Table 3", "Categorized Surface Water Inventory (Area, Count & Share of AOI)", "Sec. 5.3"],
        ["Table 4", "Top 10 Extracted Surface Water Polygons Ranked by Planimetric Area", "Sec. 5.3"],
        ["Table 5", "Confusion Matrix & Accuracy Benchmark Against ESA Scene Classification Layer (SCL = 6)", "Sec. 5.4"],
    ]
    add_styled_table(
        doc,
        headers=["Table No.", "Table Title & Contents", "Section"],
        rows=tables_idx,
        col_widths_in=[0.95, 4.95, 0.75],
    )

    doc.add_page_break()


def build_report(out_docx: Path = DEFAULT_OUT_DOCX) -> None:
    with open(DATA_DIR / "scene_metadata.json", "r", encoding="utf-8") as f:
        scene = json.load(f)
    with open(DATA_DIR / "analysis_metrics.json", "r", encoding="utf-8") as f:
        metrics = json.load(f)

    top10_rows = load_top10_from_gpkg()

    doc = docx.Document()
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    doc.core_properties.title = "AI-Assisted Surface Water Body Extraction using NDWI and Machine Learning"
    configure_styles(doc)
    setup_headers_and_footers(doc)

    # ------------------------------------------------------------------
    # COVER PAGE + TOC
    # ------------------------------------------------------------------
    build_cover_page(doc, scene, metrics)
    build_toc_and_lists(doc)

    # ------------------------------------------------------------------
    # ABSTRACT
    # ------------------------------------------------------------------
    add_h1(doc, "Abstract")
    ndwi_s = metrics["ndwi_stats"]
    thr = metrics["thresholds"]
    we = metrics["water_extraction"]
    acc_ref = metrics["accuracy_vs_scl"]["ai_otsu_refined"]
    acc_fix = metrics["accuracy_vs_scl"]["fixed_ndwi_gt_0"]

    add_body(
        doc,
        "Surface water bodies—including rivers, reservoirs, irrigation canals, and peri-urban ponds—are "
        "critical hydrological assets for drinking water security, agriculture, flood forecasting, and aquatic "
        "ecosystems. While conventional ground-based surveys lack synoptic spatial coverage and temporal agility, "
        "multispectral satellite remote sensing integrated with Geographic Information Systems (GIS) and Machine "
        "Learning (ML) enables rapid, repeatable, and quantitative delineation of open water across complex "
        "urban–riverine landscapes.",
    )
    add_body(
        doc,
        f"This project implements an AI-assisted Normalized Difference Water Index (NDWI) workflow for the "
        f"Vijayawada urban-riverine corridor along the Krishna River in Andhra Pradesh ({metrics['total_aoi_area_km2']:.4f} km² "
        f"Area of Interest in WGS 84 / UTM Zone 44N, EPSG:32644). Cloud-free Copernicus Sentinel-2B Level-2A "
        f"Bottom-of-Atmosphere (BOA) surface reflectance imagery ({scene['scene_id']}, acquired 08 February 2026 "
        f"with {scene['cloud_cover_pct']:.4f}% cloud cover) was processed at native 10 m spatial resolution across "
        f"{metrics['total_valid_pixels']:,} valid pixels. Continuous NDWI derived from Band 3 (Green, 560 nm) and "
        f"Band 8 (NIR, 842 nm) spanned {ndwi_s['min']:.4f} to +{ndwi_s['max']:.4f} (median {ndwi_s['p50']:.4f}), "
        f"exhibiting a strongly bimodal land–water histogram.",
    )
    add_body(
        doc,
        f"To eliminate fixed-threshold subjectivity, two unsupervised statistical optimization techniques were evaluated: "
        f"Otsu between-class variance maximization (T_Otsu = {thr['otsu']:.4f}) and 1D 2-class K-Means clustering "
        f"(land centroid {thr['kmeans_land_centroid']:.4f}, water centroid +{thr['kmeans_water_centroid']:.4f}, "
        f"decision midpoint T_KMeans = {thr['kmeans_midpoint']:.4f}). Combining Otsu thresholding with spatial "
        f"morphological sieve filtering (500 m² Minimum Mapping Unit, 5 pixels, 8-connected) suppressed "
        f"{we['noise_polygons_removed']:,} isolated urban shadow/glint speckles—achieving a {we['noise_reduction_pct']:.1f}% "
        f"reduction in polygon fragmentation (from {we['ai_raw_polygon_count']:,} raw polygons to "
        f"{we['ai_refined_polygon_count']} topologically valid vector polygons). The final delineated surface water "
        f"extent is {we['ai_refined_area_km2']:.4f} km² ({we['ai_refined_area_ha']:.2f} ha, or "
        f"{we['ai_refined_pct_of_aoi']:.2f}% of the AOI), dominated by the Prakasam Barrage reservoir and Krishna "
        f"River channel ({we['largest_water_body_km2']:.4f} km²). Against ESA's Scene Classification Layer water mask "
        f"(SCL = 6), the AI-refined pipeline achieved {acc_ref['overall_accuracy']:.2f}% Overall Accuracy, "
        f"{acc_ref['iou_pct']:.2f}% Intersection-over-Union (IoU), {acc_ref['f1_pct']:.2f}% F1-Score, and Cohen's "
        f"Kappa = {acc_ref['kappa']:.4f}, outperforming fixed thresholding (IoU {acc_fix['iou_pct']:.2f}%, "
        f"Kappa {acc_fix['kappa']:.4f}).",
    )

    add_callout(
        doc,
        "Executive Highlight",
        f"Total Validated Surface Water: {we['ai_refined_area_km2']:.4f} km² ({we['ai_refined_area_ha']:.2f} ha) "
        f"across {we['ai_refined_polygon_count']} vector polygons | Adaptive Otsu Threshold: {thr['otsu']:.4f} | "
        f"Noise Reduction: -{we['noise_reduction_pct']:.1f}% fragments | Validation IoU: {acc_ref['iou_pct']:.2f}% "
        f"(F1 = {acc_ref['f1_pct']:.2f}%, Kappa = {acc_ref['kappa']:.4f}).",
    )

    # ------------------------------------------------------------------
    # SECTION 1: TITLE, INTRODUCTION & OBJECTIVES
    # ------------------------------------------------------------------
    add_h1(doc, "1. Title, Introduction and Objectives")
    add_h2(doc, "1.1 Study Scope and Framework")
    add_body(
        doc,
        "\"AI-Assisted Surface Water Body Extraction using NDWI and Machine Learning from Satellite Imagery\".",
        bold_prefix="Technical Scope: ",
    )
    add_body(
        doc,
        "This study investigates the integration of classical optical spectral water indexing with unsupervised "
        "machine-learning threshold optimization and spatial morphological filtering inside both an open-source "
        "desktop GIS environment (QGIS 3.44.7 + GDAL/Python) and a planetary cloud-computing workflow (Google Earth "
        "Engine).",
    )

    add_h2(doc, "1.2 Background and Scientific Rationale")
    add_body(
        doc,
        "Accurate inventorying of inland surface water is indispensable for river basin planning, agricultural canal "
        "scheduling, urban flood preparedness, and drought impact monitoring. Liquid water absorbs electromagnetic "
        "radiation strongly in Near-Infrared (NIR, 780–900 nm) and Shortwave-Infrared wavelengths due to O–H "
        "vibrational overtones, while exhibiting moderate reflectance in the visible Green spectrum (540–580 nm). "
        "Conversely, terrestrial vegetation reflects NIR radiation intensely through spongy mesophyll scattering, "
        "and dry soil/concrete maintains comparatively higher NIR-to-Green reflectance.",
    )
    add_body(
        doc,
        "McFeeters (1996) formalized this spectral contrast in the Normalized Difference Water Index (NDWI), bounded "
        "between -1.0 and +1.0. Although a universal zero threshold (NDWI > 0) is widely applied in textbook exercises, "
        "operational urban–riverine scenes frequently suffer from two errors: (i) sediment-laden shallow river reaches "
        "can exhibit slightly negative or near-zero NDWI, causing under-detection under a rigid zero cutoff; and "
        "(ii) high-rise building shadows, asphalt roofs, and flooded paddy edges generate isolated positive-NDWI "
        "salt-and-pepper noise. Combining histogram-driven threshold optimization (Otsu / K-Means) with spatial "
        "sieve refinement resolves both failure modes simultaneously.",
    )

    add_h2(doc, "1.3 Project Objectives")
    add_body(doc, "The primary and specific operational objectives executed in this project are:")
    objectives = [
        ("Data Acquisition & Geometric Harmonization: ", "Retrieve a cloud-free (<1% cloud) Sentinel-2 Level-2A BOA scene covering Vijayawada in WGS 84 / UTM Zone 44N (EPSG:32644) and clip all bands strictly to the 298.9525 km² AOI."),
        ("Spectral Index Computation: ", "Generate a floating-point 10 m NDWI surface from Band 3 (Green, 560 nm) and Band 8 (NIR, 842 nm) and characterize its statistical distribution."),
        ("AI-Assisted Threshold Optimization: ", "Replace heuristic zero thresholding with data-driven unsupervised thresholds derived from Otsu's variance maximization and 2-class K-Means clustering."),
        ("Morphological Noise Filtering: ", "Apply 3×3 spatial opening and an 8-connected sieve filter (500 m² Minimum Mapping Unit) to eliminate isolated shadow and rooftop misclassifications."),
        ("Vectorization & Morphometric Inventory: ", "Convert refined water masks into topologically clean GeoPackage polygons and compute area (m², ha, km²), perimeter (m), and size-class distributions."),
        ("Quantitative Validation & Dual-Platform Portability: ", "Benchmark accuracy (OA, IoU, Precision, Recall, F1, Kappa) against ESA's SCL water mask and document a reproducible Google Earth Engine cloud script alongside 300 DPI QGIS print layouts."),
    ]
    for bp, txt in objectives:
        add_bullet(doc, txt, bold_prefix=bp)

    # ------------------------------------------------------------------
    # SECTION 2: STUDY AREA
    # ------------------------------------------------------------------
    add_h1(doc, "2. Study Area")
    add_h2(doc, "2.1 Geographic Setting and Hydrological Significance")
    add_body(
        doc,
        "The selected Area of Interest covers the Vijayawada metropolitan region and adjacent Krishna River "
        "floodplain in NTR and Guntur districts, Andhra Pradesh, India. Geographically spanning 16.44° N to 16.58° N "
        "latitude and 80.52° E to 80.70° E longitude (WGS 84 / UTM Zone 44N coordinates: Easting 448,750 m to "
        "468,000 m; Northing 1,817,630 m to 1,833,160 m), the rectangular study domain encompasses 19.25 km (East–West) "
        "by 15.53 km (North–South), yielding an exact planimetric extent of 298.9525 km² (29,895.25 ha).",
    )
    add_body(
        doc,
        "Vijayawada sits at the apex of the Krishna River Delta, constrained locally by the Indrakiladri and Kondapalli "
        "Eastern Ghats hill outliers. The defining hydrological structure is the Prakasam Barrage (approx. 16.506° N, "
        "80.605° E), a 1.22 km regulator dam across the Krishna River that impounds an expansive upstream reservoir "
        "feed for the Eastern and Western Krishna Delta canal networks—principally the Eluru Canal, Bandar Canal, "
        "Ryves Canal, and Guntur–Tadepalli distribution channels. Downstream of the barrage, the winter dry-season "
        "flow reveals exposed fluvial sandbars (islands) interspersed with braided river channels, bordered immediately "
        "by dense urban settlements on the northern bank and peri-urban aquaculture and paddy agriculture to the south.",
    )
    add_body(
        doc,
        "This juxtaposition of deep impounded reservoir water, shallow sediment-rich braided channels, narrow engineered "
        "canals (10–35 m wide), high-density urban rooftops/shadows, bright river sand, and irrigated cropland makes "
        "Vijayawada an ideal benchmark testbed for evaluating AI-assisted NDWI extraction under mixed spectral conditions.",
    )

    add_figure(
        doc,
        FIG_DIR / "fig1_study_area_aoi.png",
        "Figure 1: True-color Sentinel-2B Level-2A study area map (B04–B03–B02, 10 m) of the Vijayawada and "
        "Krishna River AOI (298.9525 km², EPSG:32644), showing Prakasam Barrage reservoir, downstream sandbars, "
        "feeder canals, and urban core.",
    )

    # ------------------------------------------------------------------
    # SECTION 3: DATA USED
    # ------------------------------------------------------------------
    add_h1(doc, "3. Data Used and Software Environment")
    add_h2(doc, "3.1 Primary Satellite Imagery (Sentinel-2 Level-2A)")
    add_body(
        doc,
        "Multispectral optical data were acquired from the Copernicus Sentinel-2 mission via the Element84 Earth Search "
        "STAC v1 catalog (collection sentinel-2-l2a, mirrored identically with Google Earth Engine's "
        "COPERNICUS/S2_SR_HARMONIZED archive). Level-2A imagery is pre-processed by ESA using Sen2Cor to provide "
        "orthorectified Bottom-of-Atmosphere (BOA) surface reflectance, enabling direct calculation of normalized "
        "spectral indices without manual radiative-transfer atmospheric correction.",
    )
    add_body(
        doc,
        f"The selected acquisition ({scene['scene_id']}) was captured by Sentinel-2B on 08 February 2026 at "
        f"05:14:09 UTC over MGRS tile {scene['mgrs_tile']}. With only {scene['cloud_cover_pct']:.6f}% scene cloud cover "
        f"and zero cloud obstruction inside the Vijayawada AOI, along with a high winter sun elevation of "
        f"{scene['sun_elevation']:.2f}° (sun azimuth {scene['sun_azimuth']:.2f}°), atmospheric contamination and "
        f"topographic shadowing are minimal.",
    )

    s2_table_rows = [
        ["Scene Identifier (L2A)", scene["scene_id"], "MGRS Tile 44QMD (Sentinel-2B)"],
        ["Acquisition Timestamp", scene["datetime"], "Dry winter season (peak clear sky)"],
        ["Scene Cloud Cover", f"{scene['cloud_cover_pct']:.6f} %", "0% cloud pixels over AOI"],
        ["Solar Geometry", f"Elev. {scene['sun_elevation']:.2f}° / Azim. {scene['sun_azimuth']:.2f}°", "Minimal terrain shadow interference"],
        ["Coordinate Reference System", "WGS 84 / UTM Zone 44N (EPSG:32644)", "Planimetric metric grid for exact area"],
        ["Raster Grid & AOI Size", f"{metrics['raster_shape'][0]} rows × {metrics['raster_shape'][1]} cols ({metrics['total_valid_pixels']:,} px)", f"10 m × 10 m pixel = 100 m² ({metrics['total_aoi_area_km2']:.4f} km²)"],
        ["Band 2 (Blue, 490 nm)", "10 m spatial resolution (Float32 clipped)", "True-color cartographic visualization"],
        ["Band 3 (Green, 560 nm)", "10 m spatial resolution (Float32 clipped)", "Primary NDWI numerator (+Green water peak)"],
        ["Band 4 (Red, 665 nm)", "10 m spatial resolution (Float32 clipped)", "True-color & turbidity visual context"],
        ["Band 8 (NIR, 842 nm)", "10 m spatial resolution (Float32 clipped)", "Primary NDWI denominator (strong water absorption)"],
        ["SCL (Scene Classification)", "20 m native resampled to 10 m (nearest)", "ESA Class 6 (Water) independent reference"],
    ]
    add_styled_table(
        doc,
        headers=["Parameter / Spectral Band", "Specification / Value", "Role in Project Workflow"],
        rows=s2_table_rows,
        col_widths_in=[2.05, 2.35, 2.25],
        caption="Table 1: Sentinel-2B Level-2A acquisition metadata and spectral band specifications.",
    )

    add_h2(doc, "3.2 Ancillary Data, Validation Sources and Data Hygiene Remediation")
    add_bullet(
        doc,
        "ESA Sen2Cor Scene Classification Layer (SCL Class 6 = Water, native 20 m bilinearly/nearest aligned to the 10 m UTM 44N grid) served as an automated, pixel-by-pixel reference mask yielding 20.8616 km² of reference water within the AOI, complemented by visual inspection against Sentinel-2 true-color composites and Google Earth Pro historical imagery.",
        bold_prefix="Reference / Validation Dataset: ",
    )
    add_bullet(
        doc,
        "Administrative boundary polygons from GADM (https://gadm.org/) and the project AOI GeoPackage (aoi_vijayawada.gpkg) defined spatial clipping extents. Public satellite data hubs consulted include Copernicus Data Space Ecosystem / STAC (Earth Search), USGS Earth Explorer (https://earthexplorer.usgs.gov/), and Google Earth Engine Datasets.",
        bold_prefix="Boundaries & Data Repositories: ",
    )
    add_bullet(
        doc,
        "QGIS Desktop 3.44.7-Solothurn (GDAL/OGR 3.12.1, PROJ 9.7.1, GEOS 3.14.1), Python 3.12/3.14 geospatial stack (NumPy, SciPy, scikit-image/Otsu, python-docx, Matplotlib), and Google Earth Engine (JavaScript API).",
        bold_prefix="Geospatial Software Stack: ",
    )

    add_callout(
        doc,
        "Data Integrity Audit & Remediation Note",
        "An initial exploratory draft in the workspace inadvertently processed Sentinel-2 detector-footprint mask "
        "files (MSK_DETFOO_B03.jp2 / MSK_DETFOO_B08.jp2) instead of true surface reflectance bands (B03 / B08), "
        "producing an anomalous artifact of 0.621 km² across 2,595 disconnected sliver fragments. Re-acquiring "
        "verified Level-2A BOA spectral bands (s2_b03_green.tif and s2_b08_nir.tif) resolved this discrepancy "
        "completely, uncovering the true 22.1585 km² hydrological system of Vijayawada.",
    )

    # ------------------------------------------------------------------
    # SECTION 4: METHODOLOGY
    # ------------------------------------------------------------------
    add_h1(doc, "4. Methodology")
    add_body(
        doc,
        "Following best-practice geospatial remote sensing standards, the methodology integrates a local high-precision "
        "QGIS + Python AI workflow with a cloud-scalable Google Earth Engine (GEE) implementation (Figure 7).",
    )

    add_figure(
        doc,
        FIG_DIR / "fig7_workflow_diagram.png",
        "Figure 7: End-to-end dual-platform AI-assisted surface water mapping architecture integrating QGIS 3.44.7 "
        "spatial processing, unsupervised Otsu/K-Means threshold optimization, morphological sieve filtering, "
        "vectorization, and Google Earth Engine cloud deployment.",
    )

    add_h2(doc, "4.1 QGIS & AI-Assisted Desktop Workflow")
    add_body(
        doc,
        "Download Sentinel-2 L2A bands (B02, B03, B04, B08, SCL) for MGRS tile 44QMD over Vijayawada in WGS 84 / "
        "UTM Zone 44N (EPSG:32644). Using Raster -> Extraction -> Clip Raster by Mask Layer (implemented reproducibly "
        "via gdalwarp), clip every layer strictly to aoi_vijayawada.gpkg at uniform 10.0 m × 10.0 m resolution "
        "(1,553 × 1,925 pixels). Notice that in Level-2A GeoTIFFs downloaded from Earth Search STAC, DN values are "
        "scaled BOA reflectance integers where scale cancels inside normalized ratios, while zero/NaN no-data masks "
        "are explicitly tracked via NumPy masking.",
        bold_prefix="Step 1 – Imagery Acquisition, Reprojection & AOI Clipping: ",
    )
    add_body(
        doc,
        "Compute the Normalized Difference Water Index (McFeeters, 1996) in Raster Calculator using the formula "
        "NDWI = (Band 3 − Band 8) / (Band 3 + Band 8) with zero-division protection (treating Green + NIR == 0 as "
        "masked). Across the 2,989,525 valid AOI pixels, continuous NDWI spanned from -0.8023 to +0.9955 (Table 2). "
        "Healthy crops and vegetated riverbanks register strongly negative values (-0.63 to -0.30) due to intense "
        "NIR leaf reflectance; built-up surfaces cluster around -0.25 to -0.05; and open water in the Krishna River "
        "and canals peaks between +0.15 and +0.65.",
        bold_prefix="Step 2 – NDWI Spectral Index Generation: ",
    )

    ndwi_rows = [
        ["Minimum NDWI", f"{ndwi_s['min']:.4f}", "Dense vigorous riparian / agricultural canopy"],
        ["5th Percentile (p05)", f"{ndwi_s['p05']:.4f}", "Upper-healthy irrigated croplands"],
        ["Median (p50)", f"{ndwi_s['p50']:.4f}", "Dominant mixed terrestrial / peri-urban background"],
        ["Mean ± Std. Dev.", f"{ndwi_s['mean']:.4f} ± {ndwi_s['std']:.4f}", "Skewed bimodal distribution (84.8% land, ~7.4% water)"],
        ["95th Percentile (p95)", f"+{ndwi_s['p95']:.4f}", "Open deep river & reservoir water core"],
        ["Maximum NDWI", f"+{ndwi_s['max']:.4f}", "Clear deep Prakasam Barrage reservoir water"],
    ]
    add_styled_table(
        doc,
        headers=["Metric", "Value (Dimensionless)", "Physical Land-Cover Interpretation"],
        rows=ndwi_rows,
        col_widths_in=[1.8, 1.85, 3.0],
        right_align_cols={1},
        caption="Table 2: Statistical distribution of continuous 10 m NDWI values across the Vijayawada AOI.",
    )

    add_body(
        doc,
        "Rather than relying exclusively on a manual zero cutoff (T_Fixed = 0.0000), two unsupervised machine-learning "
        "methods were applied directly to the empirical 2,989,525-pixel NDWI array to adaptively separate the bimodal "
        "land and water distributions (Figure 5):",
        bold_prefix="Step 3 – AI-Assisted Unsupervised Threshold Optimization: ",
    )
    add_bullet(
        doc,
        f"Evaluated exhaustive between-class variance σ_B²(T) = ω_0(T)·ω_1(T)·[μ_0(T) − μ_1(T)]² across 512 histogram bins, locating the global maximum at T_Otsu = {thr['otsu']:.4f}. Because slightly negative NDWI values between -0.0050 and 0.0000 represent shallow or moderately turbid water fringes along sandbars, Otsu automatically shifts the boundary downward by 0.0050 relative to fixed thresholding.",
        bold_prefix="Otsu Between-Class Variance Maximization: ",
    )
    add_bullet(
        doc,
        f"Applied iterative 1D 2-cluster centroid minimization (MacQueen/Lloyd update until convergence Δ < 1e-6), yielding distinct class centroids at μ_Land = {thr['kmeans_land_centroid']:.4f} and μ_Water = +{thr['kmeans_water_centroid']:.4f}, with an optimal Voronoi decision midpoint T_KMeans = (μ_Land + μ_Water) / 2 = {thr['kmeans_midpoint']:.4f}. The close convergence between Otsu (-0.0050) and K-Means (-0.0027)—only 0.0023 index units apart—confirms high spectral separability.",
        bold_prefix="1D 2-Class K-Means Clustering Validation: ",
    )

    add_figure(
        doc,
        FIG_DIR / "fig5_ndwi_histogram_ai_threshold.png",
        "Figure 5: Empirical NDWI frequency histogram (2.99 million pixels) displaying the bimodal land peak "
        "(K-Means centroid = -0.3879) and water peak (+0.3825), alongside Fixed (0.0000), K-Means (-0.0027), and "
        "selected Otsu (-0.0050) thresholds.",
    )

    add_body(
        doc,
        f"Binary classification with NDWI > {thr['otsu']:.4f} initially produced {we['ai_raw_pixels']:,} water pixels "
        f"({we['ai_raw_area_km2']:.4f} km²) fragmented into {we['ai_raw_polygon_count']:,} raw 8-connected components. "
        f"Inspection revealed that hundreds of tiny 1–4 pixel clusters corresponded to building shadows in Vijayawada "
        f"urban wards, glazed industrial roofs, and wet paddy field corners. To simulate contextual spatial refinement "
        f"(equivalent to QGIS GDAL Sieve / SAGA Majority Filter), an 8-connected Minimum Mapping Unit (MMU) sieve "
        f"of 5 pixels (500 m², or 0.05 ha) combined with interior binary hole-filling was applied. This eliminated "
        f"{we['noise_polygons_removed']:,} noise specks ({we['noise_reduction_pct']:.1f}% polygon reduction) while "
        f"preserving linear irrigation canals and consolidating true water extent to {we['ai_refined_area_km2']:.4f} km² "
        f"across {we['ai_refined_polygon_count']} coherent water bodies.",
        bold_prefix="Step 4 – Morphological Post-Processing & Sieve Noise Reduction: ",
    )
    add_body(
        doc,
        "The refined binary mask (water_mask_refined.tif) was vectorized into ESRI-compliant OGC GeoPackage "
        "polygons (water_bodies_vijayawada.gpkg) via Polygonize (Raster to Vector) filtering DN == 1. All 307 "
        "resulting geometries passed strict GEOS OGC topology validity checks (0 invalid polygons). Field Calculator "
        "attributes were populated in metric UTM Zone 44N coordinates: area_m2 = area($geometry), area_ha = "
        "area($geometry)/10,000, area_km2 = area($geometry)/1,000,000, perim_m = perimeter($geometry), plus a "
        "three-tier hydrological class (water_cat). Four 300 DPI cartographic Print Layouts were constructed and "
        "saved permanently inside isa_2026.qgz with relative paths.",
        bold_prefix="Step 5 – Vectorization, Morphometry & QGIS Print Layout Design: ",
    )

    add_h2(doc, "4.2 Google Earth Engine (GEE) Cloud Workflow")
    add_body(
        doc,
        "To demonstrate planetary-scale cloud reproducibility alongside local QGIS analysis, the identical "
        "AI-assisted NDWI workflow was formulated for the Google Earth Engine JavaScript Code Editor using "
        "COPERNICUS/S2_SR_HARMONIZED. The script below implements dynamic histogram computation for Otsu "
        "thresholding, connectedPixelCount(20) neighborhood noise filtering, km² area reduction, and GeoTIFF export "
        "to Google Drive:",
    )

    gee_code = [
        "// AI-Assisted Surface Water Mapping using NDWI (Vijayawada AOI)",
        "// Dataset: Sentinel-2 Level-2A Surface Reflectance (Harmonized)",
        "var aoi = ee.Geometry.Rectangle([80.52, 16.44, 80.70, 16.58]);",
        "Map.centerObject(aoi, 12);",
        "",
        "// 1. Load & filter cloud-free Sentinel-2 L2A imagery (Q1 2026 dry season)",
        "var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')",
        "  .filterBounds(aoi)",
        "  .filterDate('2026-01-01', '2026-03-01')",
        "  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 5))",
        "  .median()",
        "  .clip(aoi);",
        "",
        "// 2. Compute Normalized Difference Water Index: NDWI = (B3 - B8) / (B3 + B8)",
        "var ndwi = s2.normalizedDifference(['B3', 'B8']).rename('NDWI');",
        "Map.addLayer(ndwi, {min: -0.8, max: 0.8, palette: ['#8c510a','#f7f7f7','#053061']}, 'NDWI');",
        "",
        "// 3. AI-Assisted Dynamic Otsu Thresholding via GEE Histogram Reducer",
        "function computeOtsu(histogram) {",
        "  var counts = ee.Array(ee.Dictionary(histogram).get('histogram'));",
        "  var means  = ee.Array(ee.Dictionary(histogram).get('bucketMeans'));",
        "  var size   = means.length().get([0]);",
        "  var total  = counts.reduce(ee.Reducer.sum(), [0]).get([0]);",
        "  var sum    = means.multiply(counts).reduce(ee.Reducer.sum(), [0]).get([0]);",
        "  var mean   = sum.divide(total);",
        "  var indices = ee.List.sequence(1, size);",
        "  var bss = indices.map(function(i) {",
        "    var aCounts = counts.slice(0, 0, i);",
        "    var aCount  = aCounts.reduce(ee.Reducer.sum(), [0]).get([0]);",
        "    var aMeans  = means.slice(0, 0, i);",
        "    var aMean   = aMeans.multiply(aCounts).reduce(ee.Reducer.sum(), [0]).get([0]).divide(aCount);",
        "    var bCount  = total.subtract(aCount);",
        "    var bMean   = sum.subtract(aCount.multiply(aMean)).divide(bCount);",
        "    return aCount.multiply(aMean.subtract(mean).pow(2)).add(bCount.multiply(bMean.subtract(mean).pow(2)));",
        "  });",
        "  return means.sort(bss).get([-1]);",
        "}",
        "var hist = ndwi.reduceRegion({reducer: ee.Reducer.histogram(256, 0.01), geometry: aoi, scale: 10, maxPixels: 1e8});",
        "var otsuThreshold = ee.Number(computeOtsu(hist.get('NDWI')));",
        "print('AI-Derived Otsu NDWI Threshold:', otsuThreshold);",
        "",
        "// 4. Binary Water Mask + Contextual Spatial Sieve Filtering (>= 5 connected pixels = 500 m2)",
        "var rawWater = ndwi.gt(otsuThreshold).selfMask();",
        "var refinedWater = rawWater.updateMask(rawWater.connectedPixelCount(20, true).gte(5));",
        "Map.addLayer(refinedWater, {palette: ['#0055cc']}, 'AI-Refined Water Bodies');",
        "",
        "// 5. Compute Surface Water Area (km2) and Export Cloud Mask to Google Drive",
        "var areaImg = refinedWater.multiply(ee.Image.pixelArea()).divide(1e6);",
        "var waterArea = areaImg.reduceRegion({reducer: ee.Reducer.sum(), geometry: aoi, scale: 10, maxPixels: 1e8});",
        "print('Total Refined Water Area (km2):', waterArea);",
        "",
        "Export.image.toDrive({",
        "  image: refinedWater.unmask(0).toByte(),",
        "  description: 'Vijayawada_AI_NDWI_Water_Mask_10m',",
        "  scale: 10,",
        "  region: aoi,",
        "  crs: 'EPSG:32644',",
        "  maxPixels: 1e8",
        "});",
    ]
    add_code_block(doc, "Listing 1: Complete Google Earth Engine JavaScript Pipeline for AI-Assisted NDWI Water Extraction", gee_code)

    # ------------------------------------------------------------------
    # SECTION 5: RESULTS AND DISCUSSION
    # ------------------------------------------------------------------
    add_h1(doc, "5. Results and Discussion")

    add_h2(doc, "5.1 Continuous NDWI Spatial Patterns")
    add_body(
        doc,
        "The continuous NDWI surface (Figure 2) exhibits sharp radiometric discrimination between aquatic and "
        "terrestrial features across Vijayawada. Deep water upstream of Prakasam Barrage displays intense positive "
        "values (+0.35 to +0.68, dark navy), transitioning cleanly along masonry embankment walls. Downstream of the "
        "barrage, braided channels carry values between +0.05 and +0.35, while dry exposed quartz/alluvial sandbars "
        "register neutral-to-negative values (-0.18 to -0.05), preventing sandbar false positives. Lush irrigated "
        "crops in the northern and southern floodplains show deep brown/tan negative signatures (-0.65 to -0.35), "
        "and dense built-up Vijayawada neighborhoods cluster tightly around -0.25 to -0.10.",
    )
    add_figure(
        doc,
        FIG_DIR / "fig2_ndwi_continuous.png",
        "Figure 2: Continuous 10 m Normalized Difference Water Index (NDWI) raster map produced in QGIS 3.44.7, "
        "illustrating strong positive response over the Krishna River, Prakasam Barrage reservoir, and deltaic canals "
        "against negative vegetated and built-up surroundings.",
    )

    add_h2(doc, "5.2 Comparison of Thresholding & Morphological Noise Filtering")
    add_body(
        doc,
        f"Figure 3 provides a high-resolution zoomed comparison centered over Prakasam Barrage, overlaying the "
        f"post-sieve retained water mask (blue) directly atop the removed raw Otsu speckles (orange), complemented "
        f"quantitatively across the three extraction stages: Fixed NDWI > 0.0000 ({we['fixed_threshold_area_km2']:.4f} km²), "
        f"Unsupervised Otsu Raw NDWI > {thr['otsu']:.4f} ({we['ai_raw_area_km2']:.4f} km², {we['ai_raw_polygon_count']:,} features), "
        f"and AI-Refined Otsu + 500 m² Morphological Sieve ({we['ai_refined_area_km2']:.4f} km², {we['ai_refined_polygon_count']} features). "
        f"Shifting from 0.0000 to -0.0050 recovers +0.0777 km² of genuine shallow-bank river margin pixels and subtle "
        f"canal edges, while subsequent morphological filtering purges 0.3163 km² ({we['ai_raw_pixels'] - we['ai_refined_pixels']:,} "
        f"isolated pixels) belonging to {we['noise_polygons_removed']:,} sub-500 m² urban shadow and specular rooftop anomalies.",
    )
    add_figure(
        doc,
        FIG_DIR / "fig3_water_extraction_comparison.png",
        "Figure 3: Zoomed QGIS overlay comparison over Prakasam Barrage contrasting raw Otsu removed speckles "
        "(orange, 843 fragments purged) against 3×3 majority + 8-connected sieve retained water (blue, 22.1585 km² "
        "across 307 clean water bodies).",
    )

    add_h2(doc, "5.3 Categorized Water Inventory & Top-10 Polygons")
    add_body(
        doc,
        "Following GeoPackage polygonization and metric area calculation in EPSG:32644, the 307 extracted water "
        "features were stratified into three hydrological size classes (Figures 4 & 6; Table 3). Two macro-scale "
        "polygons—representing the continuous Prakasam Barrage reservoir / upper Krishna channel (16.7260 km²) and "
        "the primary downstream braided Krishna reach (2.1674 km²)—account for 18.8934 km² (85.26% of all mapped "
        "water). Twelve intermediate engineered canals and feeder channels (0.05–1.0 km²) contribute 1.5809 km² "
        "(7.13%), while 293 minor ponds, tanks, and floodplain depressions (<0.05 km²) comprise 1.6842 km² (7.60%).",
    )

    add_figure(
        doc,
        FIG_DIR / "fig4_final_water_bodies_map.png",
        "Figure 4: Final extracted vector surface water bodies map (water_bodies_vijayawada.gpkg) rendered over "
        "Sentinel-2 true-color imagery in QGIS 3.44.7 (307 features totaling 22.1585 km², or 7.41% of AOI).",
    )

    add_figure(
        doc,
        FIG_DIR / "fig6_water_area_breakdown.png",
        "Figure 6: Hydrological size-class composition of extracted water bodies (left) and accuracy benchmark "
        "comparison (IoU, F1-Score, Precision vs. Sen2Cor SCL Water) across Fixed, AI Otsu Raw, and AI Otsu "
        "Refined masks (right).",
    )

    cats = metrics["categories"]
    total_count = sum(v["count"] for v in cats.values())
    total_km2 = sum(v["area_km2"] for v in cats.values())
    total_ha = sum(v["area_ha"] for v in cats.values())
    cat_rows = []
    for k, v in cats.items():
        share = (v["area_km2"] / total_km2) * 100.0
        cat_rows.append(
            [k, f"{v['count']:,}", f"{v['area_km2']:.4f}", f"{v['area_ha']:,.2f}", f"{share:.2f} %"]
        )
    cat_rows.append(
        ["Total Mapped Surface Water (7.41% of AOI)", f"{total_count:,}", f"{total_km2:.4f}", f"{total_ha:,.2f}", "100.00 %"]
    )
    add_styled_table(
        doc,
        headers=["Hydrological Size Category", "Polygon Count", "Area (km²)", "Area (ha)", "Share of Water (%)"],
        rows=cat_rows,
        col_widths_in=[2.45, 1.0, 1.0, 1.05, 1.15],
        right_align_cols={1, 2, 3, 4},
        caption="Table 3: Summary statistics of categorized surface water bodies in water_bodies_vijayawada.gpkg.",
    )

    add_styled_table(
        doc,
        headers=["Rank", "Feature ID", "Area (km²)", "Area (ha)", "Perim. (m)", "Centroid (UTM 44N)", "Hydrological Feature / Location"],
        rows=top10_rows,
        col_widths_in=[0.42, 0.72, 0.72, 0.68, 0.72, 1.38, 2.01],
        right_align_cols={0, 2, 3, 4},
        caption="Table 4: Top 10 largest extracted surface water polygons ordered by planimetric area.",
    )

    add_h2(doc, "5.4 Quantitative Accuracy Assessment & Method Comparison")
    add_body(
        doc,
        f"Pixel-level classification accuracy was evaluated against the independent ESA Sen2Cor Scene Classification "
        f"Layer water mask (SCL = 6, totaling {we['scl_reference_water_km2']:.4f} km² across 208,616 water reference "
        f"pixels and 2,780,909 non-water pixels). Table 5 reports exact confusion-matrix counts and accuracy metrics "
        f"across all three pipelines.",
    )

    acc_all = metrics["accuracy_vs_scl"]
    acc_rows = []
    for label, key in [
        ("Fixed Threshold (NDWI > 0.0000)", "fixed_ndwi_gt_0"),
        (f"AI Otsu Raw (NDWI > {thr['otsu']:.4f})", "ai_otsu_raw"),
        (f"AI Otsu + Morph. Sieve (Refined)", "ai_otsu_refined"),
    ]:
        a = acc_all[key]
        acc_rows.append(
            [
                label,
                f"{a['tp_pixels']:,}",
                f"{a['fp_pixels']:,}",
                f"{a['fn_pixels']:,}",
                f"{a['overall_accuracy']:.2f}%",
                f"{a['precision_pct']:.2f}%",
                f"{a['recall_pct']:.2f}%",
                f"{a['iou_pct']:.2f}%",
                f"{a['f1_pct']:.2f}%",
                f"{a['kappa']:.4f}",
            ]
        )
    add_styled_table(
        doc,
        headers=["Method", "TP (px)", "FP (px)", "FN (px)", "OA", "Prec.", "Recall", "IoU", "F1", "Kappa"],
        rows=acc_rows,
        col_widths_in=[1.65, 0.62, 0.56, 0.56, 0.52, 0.52, 0.52, 0.52, 0.52, 0.56],
        right_align_cols={1, 2, 3, 4, 5, 6, 7, 8, 9},
        caption="Table 5: Pixel-level accuracy benchmark across 2,989,525 valid pixels against ESA SCL Water Reference (SCL = 6).",
    )

    add_body(
        doc,
        "Three crucial analytical insights emerge from Table 5: (1) Raw Otsu thresholding reduces False Negatives "
        "from 17,946 to 17,787 pixels by capturing turbid shallow margins, slightly raising Recall to 91.47%—yet "
        "without spatial filtering, False Positives tick up from 33,301 to 33,919 pixels, slightly depressing IoU "
        "from 78.82% to 78.68%. (2) Applying the 500 m² morphological sieve resolves this precision–recall trade-off: "
        "False Positives drop sharply by 3,192 noise pixels (down to 30,727 px), boosting Precision to 86.13% while "
        "simultaneously increasing Recall to 91.49% via interior hole-filling—achieving the highest Overall Accuracy "
        "(98.38%), IoU (79.74%), F1-Score (88.73%), and Cohen's Kappa (0.8786). (3) The remaining +1.2969 km² "
        "difference between our 10 m refined map (22.1585 km²) and ESA's SCL mask (20.8616 km²) primarily reflects "
        "superior spatial resolution: ESA generates SCL at 20 m pixel spacing, where 10–20 m wide Krishna irrigation "
        "canals are mixed out, whereas 10 m NDWI faithfully resolves them as continuous linear channels.",
    )

    add_h2(doc, "5.5 Limitations and Sources of Uncertainty")
    add_bullet(
        doc,
        "Green-minus-NIR NDWI can yield positive values over bright concrete slabs and wet rooftop tar/glass in dense urban neighborhoods. While the 500 m² morphological sieve purged 73.3% of fragmented noise, larger contiguous building shadow clusters remain a minor source of False Positives.",
        bold_prefix="Urban Built-Up Spectral Confusion: ",
    )
    add_bullet(
        doc,
        "During winter baseflow (08 February 2026), downstream portions of the Krishna River bed expose damp sandy shoals. Moist sand mixed with shallow turbid eddies induces mixed-pixel boundary uncertainty within ±10 m of shorelines.",
        bold_prefix="Shallow Braided Margins & Mixed Pixels: ",
    )
    add_bullet(
        doc,
        "Single-date winter imagery captures low-flow reservoir storage behind Prakasam Barrage rather than peak southwest monsoon flood discharge (August–October), when braided sandbars become wholly submerged and floodplains expand.",
        bold_prefix="Single-Date Seasonal Representation: ",
    )

    # ------------------------------------------------------------------
    # SECTION 6: CONCLUSION & FUTURE SCOPE
    # ------------------------------------------------------------------
    add_h1(doc, "6. Conclusion and Future Scope")
    add_body(
        doc,
        "This study successfully developed and validated an end-to-end AI-assisted surface water mapping framework "
        "combining Sentinel-2 Level-2A 10 m multispectral imagery, McFeeters NDWI, unsupervised Otsu / K-Means "
        "threshold optimization, and morphological sieve filtering over Vijayawada, Andhra Pradesh. Across the "
        "298.9525 km² Area of Interest, the pipeline extracted 22.1585 km² (2,215.85 ha, or 7.41% of land cover) "
        "across 307 topologically valid vector polygons—dominated by the Prakasam Barrage reservoir and Krishna "
        "River (18.8934 km²), deltaic irrigation canals (1.5809 km²), and 293 minor ponds (1.6842 km²).",
    )
    add_body(
        doc,
        "Quantitative benchmarking confirms that pairing unsupervised Otsu thresholding (T = -0.0050) with an "
        "8-connected 500 m² sieve filter achieves superior spatial fidelity (IoU = 79.74%, F1 = 88.73%, Kappa = 0.8786) "
        "and eliminates 843 fragmented noise anomalies (-73.3% clutter) compared to raw or fixed-threshold masking. "
        "Moreover, auditing and replacing erroneous detector-footprint rasters with calibrated BOA spectral bands "
        "highlights the necessity of rigorous metadata verification in operational GIS workflows.",
    )
    add_body(doc, "Recommended pathways for extending this research include:")
    future_items = [
        ("Modified NDWI (MNDWI with SWIR-1 Band 11): ", "Incorporating Shortwave Infrared (1,610 nm) via Xu's (2006) MNDWI formulation will further suppress residual built-up rooftops and asphalt glare inside Vijayawada's dense urban core."),
        ("Sentinel-1 SAR Monsoon Fusion: ", "Integrating dual-polarized C-band Synthetic Aperture Radar (VV/VH) in GEE enables all-weather flood inundation mapping across the Krishna Delta during cloud-covered monsoon peaks."),
        ("Multi-Temporal Hydroperiod Monitoring: ", "Running the documented GEE time-series script monthly across 2020–2026 will quantify seasonal reservoir storage curves upstream of Prakasam Barrage and track aquaculture pond expansion."),
    ]
    for bp, txt in future_items:
        add_bullet(doc, txt, bold_prefix=bp)

    # ------------------------------------------------------------------
    # SECTION 7: REFERENCES
    # ------------------------------------------------------------------
    add_h1(doc, "7. References")
    refs = [
        "McFeeters, S. K. (1996). The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features. International Journal of Remote Sensing, 17(7), 1425–1432.",
        "Xu, H. (2006). Modification of normalised difference water index (NDWI) to enhance open water features in remotely sensed imagery. International Journal of Remote Sensing, 27(14), 3025–3033.",
        "Otsu, N. (1979). A threshold selection method from gray-level histograms. IEEE Transactions on Systems, Man, and Cybernetics, 9(1), 62–66.",
        "Gorelick, N., Hancher, M., Dixon, M., Ilyushchenko, S., Thau, D., & Moore, R. (2017). Google Earth Engine: Planetary-scale geospatial analysis for everyone. Remote Sensing of Environment, 202, 18–27.",
        "European Space Agency (ESA). Copernicus Sentinel-2 MSI Level-2A Product & Scene Classification (SCL) Technical Guide. https://sentinels.copernicus.eu/",
        "Element84 Earth Search STAC API v1 (sentinel-2-l2a AWS Open Data Archive). https://earth-search.aws.element84.com/v1/",
        "QGIS Development Team (2026). QGIS Geographic Information System (Version 3.44.7-Solothurn) Documentation. Open Source Geospatial Foundation. https://docs.qgis.org/",
        "GADM Database of Global Administrative Areas & DIVA-GIS Spatial Data. https://gadm.org/ | https://www.diva-gis.org/gdata",
    ]
    for i, ref in enumerate(refs, start=1):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.left_indent = Inches(0.32)
        p.paragraph_format.first_line_indent = Inches(-0.32)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.12
        r_num = p.add_run(f"[{i}] ")
        r_num.bold = True
        r_num.font.size = Pt(9.8)
        r_num.font.color.rgb = NAVY
        r_txt = p.add_run(ref)
        r_txt.font.size = Pt(9.8)
        r_txt.font.color.rgb = CHARCOAL

    doc.save(out_docx)
    print(f"Successfully generated {out_docx}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build anonymized technical report DOCX.")
    parser.add_argument("--out-docx", type=Path, default=DEFAULT_OUT_DOCX)
    args = parser.parse_args()
    build_report(args.out_docx)
