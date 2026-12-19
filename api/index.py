"""The website's server: scores resumes and passes questions to Gemini."""
import io
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai import AIError, analyze_resume, rewrite_bullet  # noqa: E402
from builder import BuildError, clean, file_name, to_docx  # noqa: E402
from resume import ResumeError, highlight, keywords_from_advert, parse_keywords, read_resume, score_resume  # noqa: E402

# On Vercel the files in public/ are served directly. This also serves them on your own computer.
app = Flask(__name__, static_folder=str(ROOT / "public"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 4_300_000  # Vercel refuses requests over about 4.5 MB

AI_USES_PER_HOUR = 10
recent_uses = defaultdict(deque)


class Refused(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def check_ai_allowed():
    """Slow down heavy use of the Gemini key.

    Vercel may run several copies of this server and each counts separately, so this is
    a speed bump. The firm limits are the quota in Google AI Studio and Vercel's firewall.
    """
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise Refused("The AI features are switched off because no Gemini API key is set.", 503)
    visitor = request.headers.get("X-Real-IP") or request.remote_addr
    now = time.time()
    if len(recent_uses) > 5000:
        recent_uses.clear()
    uses = recent_uses[visitor]
    while uses and uses[0] < now - 3600:
        uses.popleft()
    if len(uses) >= AI_USES_PER_HOUR:
        raise Refused(f"You have used the AI {AI_USES_PER_HOUR} times in the last hour. Please try again later.", 429)
    uses.append(now)


def ai_settings():
    return os.environ["GEMINI_API_KEY"].strip(), os.environ.get("GEMINI_MODEL", "").strip()


def json_text(name, limit):
    body = request.get_json(silent=True)
    value = body.get(name) if isinstance(body, dict) else None
    return value.strip()[:limit] if isinstance(value, str) else ""


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.post("/api/score")
def score():
    file = request.files.get("resume")
    keywords = parse_keywords(request.form.get("keywords", "")[:2000])
    if not file or not keywords:
        raise Refused("Please choose your resume and add at least one keyword.", 400)
    if not (file.filename or "").lower().endswith((".pdf", ".docx", ".txt")):
        raise Refused("Please upload a PDF, Word (.docx) or TXT file.", 400)
    text = read_resume(file.filename, file.read())[:30_000]
    result = score_resume(text, keywords)
    return jsonify({**result, "text": text, "pieces": highlight(text, result["matched"])})


@app.post("/api/keywords")
def keywords():
    advert = json_text("advert", 20_000)
    if not advert:
        raise Refused("Please paste the job advert first.", 400)
    return jsonify(keywords=keywords_from_advert(advert))


@app.post("/api/review")
def review():
    text, role = json_text("text", 30_000), json_text("role", 100)
    missing = parse_keywords(json_text("missing", 2000))
    if not text or not role:
        raise Refused("Please check your resume first.", 400)
    check_ai_allowed()
    return jsonify(answer=analyze_resume(*ai_settings(), text, role, missing))


@app.post("/api/rewrite")
def rewrite():
    bullet, role = json_text("bullet", 1000), json_text("role", 100)
    if not bullet or not role:
        raise Refused("Please fill in both the job and the bullet point.", 400)
    check_ai_allowed()
    return jsonify(answer=rewrite_bullet(*ai_settings(), bullet, role))


@app.errorhandler(Refused)
def refused(error):
    return jsonify(error=str(error)), error.status


@app.post("/api/docx")
def docx():
    """The resume builder's form as a Word file. Nothing is saved."""
    resume = clean(request.get_json(silent=True))
    return send_file(
        io.BytesIO(to_docx(resume)), as_attachment=True, download_name=file_name(resume),
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.errorhandler(BuildError)
def bad_build(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(ResumeError)
def bad_resume(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(AIError)
def ai_problem(error):
    return jsonify(error=str(error)), 502


@app.errorhandler(HTTPException)
def http_problem(error):
    message = "That file is too big. The limit is 4 MB." if error.code == 413 else error.description
    return jsonify(error=message), error.code
