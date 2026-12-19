import io

import pytest

from api import index
from resume import highlight
from tests.test_resume import GOOD


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    index.recent_uses.clear()
    return index.app.test_client()


def upload(client, name="asha.txt", data=GOOD.encode(), keywords="Python, Java"):
    return client.post("/api/score", data={"keywords": keywords, "resume": (io.BytesIO(data), name)})


def test_score(client):
    result = upload(client).get_json()
    assert result["matched"] == ["Python"] and result["missing"] == ["Java"]
    assert ["Python", "keyword"] in result["pieces"]
    assert "".join(piece for piece, _ in result["pieces"]) == result["text"]


def test_highlights_do_not_overlap():
    pieces = highlight("Built Power BI reports, up 30%", ["Power BI", "BI"])
    assert pieces == [["Built", "verb"], [" ", ""], ["Power BI", "keyword"], [" reports, up ", ""], ["30%", "result"]]


def test_bad_uploads(client):
    assert upload(client, keywords=" , ").status_code == 400
    assert upload(client, name="cv.doc").get_json()["error"] == "Please upload a PDF, Word (.docx) or TXT file."
    assert "Word file" in upload(client, name="cv.docx").get_json()["error"]
    assert upload(client, name="cv.pdf").status_code == 400
    too_big = upload(client, data=b"a " * 2_500_000)
    assert too_big.status_code == 413 and "4 MB" in too_big.get_json()["error"]


def test_review_and_rewrite(client, monkeypatch):
    monkeypatch.setattr(index, "analyze_resume", lambda key, model, text, role, missing: f"{role}:{missing}")
    monkeypatch.setattr(index, "rewrite_bullet", lambda key, model, bullet, role: bullet.upper())
    reply = client.post("/api/review", json={"text": "cv", "role": "Analyst", "missing": "Java, C"})
    assert reply.get_json() == {"answer": "Analyst:['Java', 'C']"}
    assert client.post("/api/rewrite", json={"bullet": "hi", "role": "x"}).get_json() == {"answer": "HI"}


def test_wrong_json_is_refused_politely(client):
    for body in ([], {"text": 5, "role": {}}, None):
        assert client.post("/api/review", json=body).status_code == 400


def test_hourly_limit_and_missing_key(client, monkeypatch):
    monkeypatch.setattr(index, "rewrite_bullet", lambda *_: "ok")
    ask = lambda ip: client.post("/api/rewrite", json={"bullet": "a", "role": "b"}, headers={"X-Real-IP": ip}).status_code
    assert [ask("1.1.1.1") for _ in range(11)] == [200] * 10 + [429]
    assert ask("2.2.2.2") == 200
    monkeypatch.delenv("GEMINI_API_KEY")
    assert ask("3.3.3.3") == 503


def test_keywords_from_advert(client):
    reply = client.post("/api/keywords", json={"advert": "Must know SQL, PowerBI and Excel."})
    assert reply.get_json() == {"keywords": ["SQL", "PowerBI", "Excel"]}
    assert client.post("/api/keywords", json={"advert": " "}).status_code == 400


def test_weak_phrases_are_highlighted():
    assert highlight("• Responsible for the website", []) == [["• ", ""], ["Responsible for", "weak"], [" the website", ""]]
