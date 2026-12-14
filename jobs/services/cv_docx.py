"""Build a one-page .docx CV from a TailoredCV.

Two templates:
- ``two_column``: maroon accent, Verdana headings, Arial body, shaded sidebar with
  skills, education, certifications and languages.
- ``classic``: single column with teal section rules, matching the current PDF CV.

If LibreOffice is installed, ``build_cv`` renders the file and drops the least
relevant bullets until it fits on one page.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.shared import Inches, Pt, RGBColor

from .tailoring import TailoredCV, TailoredExperience

TEMPLATES = {
    "two_column": "Two columns, maroon (sidebar)",
    "classic": "Classic, one column (current PDF style)",
}

MAROON = RGBColor(0x80, 0x1F, 0x2E)
TEAL = RGBColor(0x2A, 0x7F, 0x8E)
DARK = RGBColor(0x1F, 0x2A, 0x37)
GREY = RGBColor(0x55, 0x55, 0x55)
SIDEBAR_FILL = "F4ECEC"


# ---------------------------------------------------------------- low-level helpers

def _font(run, name="Arial", size=9, bold=False, italic=False, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    return run


def _spacing(paragraph, before=0, after=0, line=1.0):
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = line


def _hyperlink(paragraph, text, url, font="Arial", size=8.5, color=None):
    part = paragraph.part
    r_id = part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attr), font)
    rpr.append(fonts)
    if color is not None:
        c = OxmlElement("w:color")
        c.set(qn("w:val"), str(color))
        rpr.append(c)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(underline)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(size * 2)))
    rpr.append(sz)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    link.append(run)
    paragraph._p.append(link)


def _bottom_border(paragraph, color="2A7F8E", size=6):
    ppr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    ppr.append(borders)


def _shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def _cell_margins(cell, top=0, bottom=0, left=0, right=0):
    tcpr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for side, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(int(value * 1440)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcpr.append(mar)


def _no_borders(table):
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblpr.append(borders)


def _fixed_layout(table):
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)


def _bullet(container, text, size=8.5, indent=0.14, font="Arial", after=1):
    p = container.add_paragraph()
    _spacing(p, after=after, line=1.05)
    p.paragraph_format.left_indent = Inches(indent)
    p.paragraph_format.first_line_indent = Inches(-indent)
    _font(p.add_run("•\t"), font, size)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(indent))
    _font(p.add_run(text), font, size)
    return p


def _new_document(margins=0.5):
    doc = Document()
    section = doc.sections[0]
    section.page_height = Inches(11.69)  # A4
    section.page_width = Inches(8.27)
    for side in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, side, Inches(margins))
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(9)
    _spacing(style, after=0)
    return doc


def _contact_line(paragraph, profile, color, size=8.5, sep=" | "):
    parts = [profile.location, profile.email, profile.phone]
    _font(paragraph.add_run(sep.join(p for p in parts if p)), "Arial", size, color=GREY)
    for label, url in (("LinkedIn", profile.linkedin_url), ("GitHub", profile.github_url)):
        if url:
            _font(paragraph.add_run(sep), "Arial", size, color=GREY)
            _hyperlink(paragraph, label, url, size=size, color=color)


def _credential_line(cred):
    bits = [cred.issuer, cred.date]
    tail = ", ".join(b for b in bits if b)
    return cred.name, tail, cred.details


# ---------------------------------------------------------------- two-column template

def _side_heading(cell, text):
    p = cell.add_paragraph()
    _spacing(p, before=8, after=3)
    _font(p.add_run(text.upper()), "Verdana", 9.5, bold=True, color=MAROON)
    _bottom_border(p, color="801F2E", size=4)


def _main_heading(cell, text):
    p = cell.add_paragraph()
    _spacing(p, before=8, after=3)
    _font(p.add_run(text.upper()), "Verdana", 10.5, bold=True, color=MAROON)
    _bottom_border(p, color="801F2E", size=6)


def render_two_column(cv: TailoredCV) -> Document:
    profile = cv.profile
    doc = _new_document(margins=0.45)

    name = doc.add_paragraph()
    _spacing(name, after=1)
    _font(name.add_run(profile.full_name), "Verdana", 20, bold=True, color=MAROON)
    headline = doc.add_paragraph()
    _spacing(headline, after=2)
    _font(headline.add_run(profile.headline), "Verdana", 9.5, bold=True, color=DARK)
    contact = doc.add_paragraph()
    _spacing(contact, after=4)
    _contact_line(contact, profile, color="801F2E")
    _bottom_border(contact, color="801F2E", size=12)

    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _no_borders(table)
    _fixed_layout(table)
    side, main = table.rows[0].cells
    side.width, main.width = Inches(2.35), Inches(5.0)
    _shade(side, SIDEBAR_FILL)
    _cell_margins(side, top=0.02, bottom=0.05, left=0.12, right=0.12)
    _cell_margins(main, top=0.0, bottom=0.0, left=0.18, right=0.0)

    # Sidebar: skills, education, certifications, training, languages.
    side.paragraphs[0].text = ""
    _side_heading(side, "Skills")
    for group, skills in cv.skill_groups:
        p = side.add_paragraph()
        _spacing(p, after=1)
        _font(p.add_run(group), "Verdana", 8, bold=True, color=DARK)
        p = side.add_paragraph()
        _spacing(p, after=4, line=1.05)
        _font(p.add_run(", ".join(skills)), "Arial", 8)

    sections = [
        ("Education", ["education"]),
        ("Certifications", ["certification"]),
        ("Training", ["training"]),
    ]
    for heading, kinds in sections:
        creds = [c for c in profile.credentials.filter(confirmed=True) if c.kind in kinds]
        if not creds:
            continue
        _side_heading(side, heading)
        for cred in creds:
            title, tail, details = _credential_line(cred)
            p = side.add_paragraph()
            _spacing(p, after=0, line=1.05)
            _font(p.add_run(title), "Arial", 8, bold=True)
            if tail:
                p = side.add_paragraph()
                _spacing(p, after=0 if details else 4, line=1.05)
                _font(p.add_run(tail), "Arial", 8, color=GREY)
            if details:
                p = side.add_paragraph()
                _spacing(p, after=4, line=1.05)
                _font(p.add_run(details), "Arial", 8, italic=True, color=GREY)

    langs = list(profile.languages.filter(confirmed=True))
    if langs:
        _side_heading(side, "Languages")
        for lang in langs:
            p = side.add_paragraph()
            _spacing(p, after=1)
            _font(p.add_run(f"{lang.name}: "), "Arial", 8, bold=True)
            _font(p.add_run(lang.level), "Arial", 8)

    # Main column: profile and experience.
    main.paragraphs[0].text = ""
    _main_heading(main, "Profile")
    p = main.add_paragraph()
    _spacing(p, after=2, line=1.08)
    _font(p.add_run(cv.summary), "Arial", 8.8)

    _main_heading(main, "Experience")
    for item in cv.experiences:
        _experience_block(main, item, accent=MAROON, heading_font="Verdana")
    return doc


def _experience_block(container, item: TailoredExperience, accent, heading_font):
    exp = item.experience
    p = container.add_paragraph()
    _spacing(p, before=4, after=0)
    _font(p.add_run(exp.title), heading_font, 9, bold=True, color=DARK)
    _font(p.add_run(f", {exp.company}"), heading_font, 9, bold=True, color=accent)
    p = container.add_paragraph()
    _spacing(p, after=1)
    meta = " | ".join(x for x in (exp.location, f"{exp.start} - {exp.end}") if x)
    _font(p.add_run(meta), "Arial", 8, color=GREY)
    if exp.description:
        p = container.add_paragraph()
        _spacing(p, after=2, line=1.05)
        _font(p.add_run(exp.description), "Arial", 8.3, italic=True, color=GREY)
    for bullet in item.bullets:
        _bullet(container, bullet.text, size=8.5)


# ---------------------------------------------------------------- classic template

def _classic_heading(doc, text):
    p = doc.add_paragraph()
    _spacing(p, before=7, after=3)
    _font(p.add_run(text.upper()), "Arial", 10.5, bold=True, color=TEAL)
    _bottom_border(p, color="2A7F8E", size=6)


def render_classic(cv: TailoredCV) -> Document:
    profile = cv.profile
    doc = _new_document(margins=0.55)

    p = doc.add_paragraph()
    _spacing(p, after=0)
    _font(p.add_run(profile.full_name), "Arial", 18, bold=True, color=DARK)
    p = doc.add_paragraph()
    _spacing(p, after=1)
    _font(p.add_run(profile.headline), "Arial", 9.5, bold=True, color=DARK)
    p = doc.add_paragraph()
    _contact_line(p, profile, color="2A7F8E")

    _classic_heading(doc, "Profile")
    p = doc.add_paragraph()
    _spacing(p, after=0, line=1.05)
    _font(p.add_run(cv.summary), "Arial", 8.8)

    _classic_heading(doc, "Skills")
    for group, skills in cv.skill_groups:
        p = _bullet(doc, "", size=8.5, after=0)
        _font(p.add_run(f"{group}: "), "Arial", 8.5, bold=True)
        _font(p.add_run(", ".join(skills)), "Arial", 8.5)
    langs = list(profile.languages.filter(confirmed=True))
    if langs:
        p = _bullet(doc, "", size=8.5, after=0)
        _font(p.add_run("Languages: "), "Arial", 8.5, bold=True)
        _font(p.add_run(", ".join(f"{l.name} ({l.level.lower()})" for l in langs)), "Arial", 8.5)

    _classic_heading(doc, "Experience")
    for item in cv.experiences:
        exp = item.experience
        p = doc.add_paragraph()
        _spacing(p, before=3, after=0)
        _font(p.add_run(f"{exp.title}, {exp.company}"), "Arial", 9, bold=True)
        meta = " | ".join(x for x in (exp.location, f"{exp.start} - {exp.end}") if x)
        _font(p.add_run(f" | {meta}"), "Arial", 9)
        if exp.description:
            p = doc.add_paragraph()
            _font(p.add_run(exp.description), "Arial", 8.5, italic=True, color=GREY)
        for bullet in item.bullets:
            _bullet(doc, bullet.text, size=8.5, after=0)

    _classic_heading(doc, "Education and certifications")
    for cred in profile.credentials.filter(confirmed=True):
        title, tail, details = _credential_line(cred)
        p = _bullet(doc, "", size=8.5, after=0)
        _font(p.add_run(title), "Arial", 8.5, bold=True)
        rest = ", ".join(x for x in (tail, details) if x)
        if rest:
            _font(p.add_run(f", {rest}"), "Arial", 8.5)
    return doc


RENDERERS = {"two_column": render_two_column, "classic": render_classic}


# ---------------------------------------------------------------- one-page fitting

def page_count(docx_bytes: bytes) -> int | None:
    """Render with LibreOffice and count pages; None if LibreOffice is unavailable."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "cv.docx"
        src.write_bytes(docx_bytes)
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                check=True, capture_output=True, timeout=90,
            )
        except (subprocess.SubprocessError, OSError):
            return None
        pdf = Path(tmp) / "cv.pdf"
        return len(PdfReader(str(pdf)).pages) if pdf.exists() else None


def to_bytes(doc: Document) -> bytes:
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_cv(cv: TailoredCV, template: str = "two_column", fit_one_page: bool = True) -> bytes:
    render = RENDERERS[template]
    data = to_bytes(render(cv))
    if not fit_one_page:
        return data
    for _ in range(8):
        pages = page_count(data)
        if pages is None or pages <= 1:
            return data
        # Drop the last bullet of the longest role (bullets are ordered by relevance or profile order).
        longest = max(cv.experiences, key=lambda e: len(e.bullets))
        if len(longest.bullets) <= 2:
            break
        longest.bullets = longest.bullets[:-1]
        data = to_bytes(render(cv))
    if (page_count(data) or 1) > 1:
        cv.to_confirm.append("The CV is still longer than one page: trim it in Word before sending.")
    return data
