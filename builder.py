"""Turning the resume builder's form into a Word (.docx) file. No AI and no screen code in here.

The file is written by hand as Office Open XML with the standard library, so no extra package
is needed. It uses one column, plain headings and real text, which hiring software reads well.
"""
import io
import re
import zipfile
from xml.sax.saxutils import escape

LIMITS = {"short": 200, "long": 3000, "items": 12}
SECTIONS = ("education", "experience", "projects")


class BuildError(Exception):
    """A problem with the builder's form, worded for the person filling it in."""


def clean(data):
    """Keep only the expected fields, as trimmed strings of a sensible length."""
    if not isinstance(data, dict):
        raise BuildError("The resume could not be read. Please reload the page and try again.")

    def text(value, limit=LIMITS["short"]):
        return value.strip()[:limit] if isinstance(value, str) else ""

    resume = {name: text(data.get(name)) for name in ("name", "email", "phone", "location", "links")}
    resume["summary"] = text(data.get("summary"), LIMITS["long"])
    resume["skills"] = text(data.get("skills"), LIMITS["long"])
    resume["extras"] = text(data.get("extras"), LIMITS["long"])
    fields = {
        "education": ("degree", "school", "dates", "score"),
        "experience": ("role", "org", "dates"),
        "projects": ("name", "tech", "link"),
    }
    for section, names in fields.items():
        items = data.get(section)
        entries = []
        for item in items[:LIMITS["items"]] if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            entry = {name: text(item.get(name)) for name in names}
            if section != "education":
                entry["bullets"] = text(item.get("bullets"), LIMITS["long"])
            if any(entry.values()):
                entries.append(entry)
        resume[section] = entries
    if not resume["name"]:
        raise BuildError("Please add your name first.")
    return resume


def bullets(raw):
    """One bullet per line, without any bullet signs the person typed."""
    return [line.strip(" \t•●▪◦‣*-–") for line in raw.splitlines() if line.strip(" \t•●▪◦‣*-–")]


def skill_list(raw):
    return [word.strip() for word in re.split(r"[,\n]", raw) if word.strip()]


def contact_line(resume):
    return "  |  ".join(part for part in (resume["email"], resume["phone"], resume["location"], resume["links"]) if part)


# Word measures in twentieths of a point (twips) and half-points.
PAGE_WIDTH, MARGIN = 11906, 1000  # A4, about 1.8 cm margins
RIGHT_TAB = PAGE_WIDTH - 2 * MARGIN


def _run(text, bold=False, size=None, colour=None):
    style = ""
    if bold:
        style += "<w:b/>"
    if colour:
        style += f'<w:color w:val="{colour}"/>'
    if size:
        style += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    style = f"<w:rPr>{style}</w:rPr>" if style else ""
    pieces = text.split("\t")
    body = "<w:tab/>".join(f'<w:t xml:space="preserve">{escape(piece)}</w:t>' for piece in pieces)
    return f"<w:r>{style}{body}</w:r>"


def _paragraph(runs, before=0, after=60, align=None, tab=False, indent=False, border=False, keep=False):
    props = f'<w:spacing w:before="{before}" w:after="{after}"/>'
    if keep:
        props = "<w:keepNext/>" + props
    if border:
        props = '<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="0E5A47"/></w:pBdr>' + props
    if tab:
        props += f'<w:tabs><w:tab w:val="right" w:pos="{RIGHT_TAB}"/></w:tabs>'
    if indent:
        props += '<w:ind w:left="300" w:hanging="200"/>'
    if align:
        props += f'<w:jc w:val="{align}"/>'
    return f"<w:p><w:pPr>{props}</w:pPr>{''.join(runs)}</w:p>"


def _heading(title):
    return _paragraph([_run(title.upper(), bold=True, size=22, colour="0E5A47")], before=220, after=80, border=True, keep=True)


def _entry(title, detail, dates):
    runs = [_run(title, bold=True)]
    if detail:
        runs.append(_run(f", {detail}" if title else detail))
    if dates:
        runs.append(_run(f"\t{dates}"))
    return _paragraph(runs, before=100, after=30, tab=True, keep=True)


def _bullet(text):
    # A typed bullet sign rather than Word numbering: it survives copying and every reader sees it.
    return _paragraph([_run(f"•  {text}")], after=30, indent=True)


def document_body(resume):
    parts = [_paragraph([_run(resume["name"], bold=True, size=40)], after=40, align="center")]
    if contact_line(resume):
        parts.append(_paragraph([_run(contact_line(resume), size=19)], after=120, align="center"))
    if resume["summary"]:
        parts += [_heading("Summary"), _paragraph([_run(resume["summary"])])]
    if resume["experience"]:
        parts.append(_heading("Experience"))
        for job in resume["experience"]:
            parts.append(_entry(job["role"], job["org"], job["dates"]))
            parts += [_bullet(line) for line in bullets(job["bullets"])]
    if resume["projects"]:
        parts.append(_heading("Projects"))
        for project in resume["projects"]:
            detail = " | ".join(part for part in (project["tech"], project["link"]) if part)
            parts.append(_entry(project["name"], "", detail))
            parts += [_bullet(line) for line in bullets(project["bullets"])]
    if resume["education"]:
        parts.append(_heading("Education"))
        for course in resume["education"]:
            parts.append(_entry(course["degree"], course["school"], course["dates"]))
            if course["score"]:
                parts.append(_paragraph([_run(course["score"])], after=30))
    if skill_list(resume["skills"]):
        parts += [_heading("Skills"), _paragraph([_run(", ".join(skill_list(resume["skills"])))])]
    if bullets(resume["extras"]):
        parts.append(_heading("Certifications and achievements"))
        parts += [_bullet(line) for line in bullets(resume["extras"])]
    return "".join(parts)


WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
FILES = {
    "[Content_Types].xml": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        "</Types>"
    ),
    "_rels/.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="word/document.xml" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>'
        "</Relationships>"
    ),
    "word/_rels/document.xml.rels": (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="styles.xml" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"/>'
        "</Relationships>"
    ),
    "word/styles.xml": (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{WORD}">'
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
        '<w:sz w:val="21"/><w:szCs w:val="21"/><w:color w:val="1B2420"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
        "</w:styles>"
    ),
}


def to_docx(resume):
    """The resume as the bytes of a .docx file."""
    page = (
        f'<w:sectPr><w:pgSz w:w="{PAGE_WIDTH}" w:h="16838"/>'
        f'<w:pgMar w:top="{MARGIN}" w:right="{MARGIN}" w:bottom="{MARGIN}" w:left="{MARGIN}" '
        'w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>'
    )
    document = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{WORD}">'
        f"<w:body>{document_body(resume)}{page}</w:body></w:document>"
    )
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in FILES.items():
            archive.writestr(name, content)
        archive.writestr("word/document.xml", document)
    return data.getvalue()


def file_name(resume):
    words = re.findall(r"[A-Za-z0-9]+", resume["name"])
    return ("-".join(words[:4]) or "my") + "-resume.docx"
