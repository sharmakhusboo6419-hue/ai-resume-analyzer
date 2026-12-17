import io

import pytest
from pypdf import PdfWriter

from resume import ResumeError, has_keyword, parse_keywords, read_resume, score_resume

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
