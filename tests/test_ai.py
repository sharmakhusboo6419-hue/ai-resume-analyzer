from types import SimpleNamespace

import pytest
from google.genai import errors

import ai


def fake_gemini(monkeypatch, reply):
    def generate_content(**request):
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply)
    monkeypatch.setattr(ai.genai, "Client", lambda **_: SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)))


def test_returns_the_answer(monkeypatch):
    fake_gemini(monkeypatch, "- Built it")
    assert ai.rewrite_bullet("key", "", "made it", "Engineer") == "- Built it"


@pytest.mark.parametrize("reply,message", [
    (errors.ClientError(429, {"error": {"message": "quota"}}), "usage limit"),
    (errors.ClientError(400, {"error": {"message": "API key not valid"}}), "API key"),
    (errors.ClientError(404, {"error": {"message": "no model"}}), "not available"),
    (errors.ServerError(503, {"error": {"message": "busy"}}), "try again"),
    (ConnectionError("offline"), "Could not reach"),
    ("", "empty answer"),
])
def test_problems_become_clear_messages(monkeypatch, reply, message):
    fake_gemini(monkeypatch, reply)
    with pytest.raises(ai.AIError, match=message):
        ai.analyze_resume("key", "", "text", "Engineer", [])
