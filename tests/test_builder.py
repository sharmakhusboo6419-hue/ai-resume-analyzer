import io
import zipfile

import pytest

from api import index
from builder import BuildError, clean, file_name, to_docx
from resume import read_resume, score_resume

FORM = {
    "name": "Asha Rao", "role": "Data Analyst", "email": "asha@example.com", "phone": "+91 98765 43210",
    "location": "Bengaluru", "links": "github.com/asharao",
    "summary": "Final-year BCA student who builds dashboards & reports <fast>.",
    "experience": [
        {"role": "Data Intern", "org": "Acme Retail", "dates": "Jun – Aug 2025",
         "bullets": "Built a sales dashboard used by 200+ staff\n- Cut weekly report time by 30%\n\n• Trained 40 students in Excel"},
        {"role": "", "org": "", "dates": "", "bullets": ""},
    ],
    "projects": [{"name": "Library app", "tech": "Python, Flask", "link": "", "bullets": "Designed a booking app for 3 colleges"}],
    "education": [{"degree": "BCA", "school": "Presidency College", "dates": "2022 – 2025", "score": "CGPA 8.4"}],
    "skills": "Python, SQL,\nExcel, Power BI",
    "extras": "Google Data Analytics Certificate",
}


def test_built_resume_reads_back_and_scores_well():
    text = read_resume("cv.docx", to_docx(clean(FORM)))
    assert "dashboards & reports <fast>" in text
    assert "• Cut weekly report time by 30%" in " ".join(text.split("  "))
    for heading in ("SUMMARY", "EXPERIENCE", "PROJECTS", "EDUCATION", "SKILLS"):
        assert heading in text
    result = score_resume(text, ["Python", "SQL", "Power BI"])
    assert result["scores"]["Keywords"] == 100
    # Headings, bullets and contact details all come through, so only the content decides the score.
    assert result["scores"]["Education"] == 100 and result["scores"]["Experience"] >= 80


def test_empty_entries_and_unknown_fields_are_dropped():
    resume = clean({**FORM, "evil": "x", "projects": "not a list", "education": [5, {"degree": "BCA"}]})
    assert len(resume["experience"]) == 1
    assert resume["projects"] == []
    assert resume["education"] == [{"degree": "BCA", "school": "", "dates": "", "score": ""}]
    assert "evil" not in resume and "role" not in resume


def test_long_text_is_cut_and_name_is_needed():
    assert len(clean({**FORM, "name": "A" * 999})["name"]) == 200
    assert len(clean({**FORM, "experience": [{"role": "x"}] * 50})["experience"]) == 12
    for bad in (None, [], {"name": "  "}):
        with pytest.raises(BuildError):
            clean(bad)


def test_docx_is_a_valid_package():
    with zipfile.ZipFile(io.BytesIO(to_docx(clean(FORM)))) as archive:
        assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml"} <= set(archive.namelist())


def test_file_names():
    assert file_name(clean(FORM)) == "Asha-Rao-resume.docx"
    assert file_name(clean({"name": "李 ✨"})) == "my-resume.docx"


def test_docx_endpoint():
    client = index.app.test_client()
    reply = client.post("/api/docx", json=FORM)
    assert reply.status_code == 200
    assert "Asha-Rao-resume.docx" in reply.headers["Content-Disposition"]
    assert "Asha Rao" in read_resume("cv.docx", reply.data)
    bad = client.post("/api/docx", json={"name": ""})
    assert bad.status_code == 400 and bad.get_json()["error"] == "Please add your name first."
