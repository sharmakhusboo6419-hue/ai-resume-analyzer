import io
import zipfile

import pytest
from pypdf import PdfWriter

from resume import (ResumeError, has_keyword, keywords_from_advert, parse_keywords, read_resume, score_resume,
                    weak_lines)

GOOD = """Asha Rao
asha@example.com | +91 98765 43210
Skills
Python, SQL, C++, Power BI
Experience
• Built a sales dashboard used by 200+ users
• Reduced report time by 30%
• Led a team and trained 40 students
• Designed and automated weekly reports
Education
BCA, Presidency College
""" + "Worked closely with teachers and students on useful data projects. " * 20


@pytest.mark.parametrize("text,keyword,found", [
    ("I know JavaScript", "Java", False),
    ("I know C++ well", "C", False),
    ("I know C++ well", "C++", True),
    ("Uses power\nBI daily", "Power BI", True),
    ("Skilled in SQL.", "sql", True),
    ("Node.js, .NET", ".NET", True),
    ("Used JS and Postgres", "JavaScript", True),
    ("Used JS and Postgres", "PostgreSQL", True),
    ("Built dashboards in PowerBI", "Power BI", True),
    ("Built dashboards in PowerBI", "dashboard", True),
    ("Advanced Microsoft Excel", "Excel", True),
    ("She excels at maths", "Excel", False),
    ("Sent my CV", "Computer Vision", False),
    ("Studied ML", "machine learning", True),
])
def test_whole_word_keywords(text, keyword, found):
    assert has_keyword(text, keyword) is found


def test_keywords_are_cleaned():
    assert parse_keywords("Python, sql,, SQL\n Power  BI ,") == ["Python", "sql", "Power BI"]


def test_strong_resume_gets_full_marks():
    result = score_resume(GOOD, ["Python", "SQL"])
    assert result["total"] == pytest.approx(100), result
    assert result["tips"] == []


def test_weak_resume_scores_low_with_tips():
    result = score_resume("I am a hard working person " * 10, ["Python"])
    assert result["total"] < 20
    assert result["missing"] == ["Python"]
    assert len(result["tips"]) >= 8


@pytest.mark.parametrize("degree", ["B.Tech in CS", "BCA", "B.Com", "BSc Physics", "MBA", "Bachelor of Arts"])
def test_common_degrees_count(degree):
    assert score_resume(f"Education\n{degree}", ["x"])["scores"]["Education"] == 100


def test_bad_files_give_clear_errors():
    blank = PdfWriter()
    blank.add_blank_page(200, 200)
    scan = io.BytesIO()
    blank.write(scan)
    blank.encrypt("secret")
    locked = io.BytesIO()
    blank.write(locked)
    with pytest.raises(ResumeError, match="could not be read"):
        read_resume("a.pdf", b"not a pdf")
    with pytest.raises(ResumeError, match="Almost no text"):
        read_resume("a.pdf", scan.getvalue())
    with pytest.raises(ResumeError, match="password"):
        read_resume("a.pdf", locked.getvalue())


def test_text_files():
    assert "Asha" in read_resume("a.TXT", GOOD.encode())
    assert "café" in read_resume("a.txt", ("café " * 40).encode("cp1252"))


def test_keywords_from_advert_keep_order_and_spelling():
    advert = "We want SQL and MS Excel. AWS is a plus, as is machine learning. Excellent communication skills."
    assert keywords_from_advert(advert) == ["SQL", "MS Excel", "AWS", "Machine Learning", "Communication Skills"]
    assert keywords_from_advert("Spring 2027 start, express your interest") == []


def test_weak_lines_get_a_tip():
    text = GOOD + "\n• Responsible for the college website\n- Worked on bug fixes"
    assert weak_lines(text) == ["Responsible for the college website", "Worked on bug fixes"]
    assert any("2 lines describe duties" in tip for tip in score_resume(text, ["Python"])["tips"])


def docx(*paragraphs, header=None):
    word = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    def body(items):
        return "".join(
            f'<w:p>{"<w:pPr><w:numPr/></w:pPr>" if item.startswith("*") else ""}<w:r><w:t>{item.lstrip("*")}</w:t></w:r></w:p>'
            for item in items)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document {word}><w:body>{body(paragraphs)}</w:body></w:document>")
        if header:
            archive.writestr("word/header1.xml", f"<w:hdr {word}>{body([header])}</w:hdr>")
    return data.getvalue()


def test_word_files():
    lines = GOOD.splitlines()
    text = read_resume("cv.DOCX", docx(*lines[2:], "*Presented findings to 30 managers", header=lines[1]))
    assert text.startswith("asha@example.com")
    assert "• Presented findings to 30 managers" in text
    assert score_resume(text, ["Python"])["scores"]["Structure"] == 100
    with pytest.raises(ResumeError, match="Word file"):
        read_resume("cv.docx", b"not a zip")
