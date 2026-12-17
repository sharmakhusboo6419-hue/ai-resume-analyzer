"""Reading a resume file and scoring it. No AI and no screen code in here."""
import io
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError

WEIGHTS = {"Keywords": 0.4, "Experience": 0.3, "Education": 0.15, "Structure": 0.15}

ACTION_VERBS = set(
    "achieved analyzed analysed automated built collaborated conducted coordinated created "
    "delivered designed developed directed drove engineered established implemented improved "
    "increased launched led managed mentored negotiated optimized optimised organized organised "
    "planned presented produced reduced researched resolved saved spearheaded streamlined "
    "supervised tested trained wrote".split()
)

DEGREE = re.compile(
    r"\b(bachelor|master|doctorate|diploma|degree|ph\.?\s?d|mba|bba|bca|mca|"
    r"b\.?\s?tech|m\.?\s?tech|b\.?\s?sc|m\.?\s?sc|b\.?\s?com|m\.?\s?com|b\.e\.|m\.e\.|b\.a\.|m\.a\.)(?![a-z])",
    re.I,
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?\d[\d\s().-]{8,}\d")
BULLET = re.compile(r"^\s*[•●▪◦‣*\-–]\s*\S", re.M)
# "30%", "₹2 lakh", "$500", "200+ users", "3 projects": results with a number attached.
RESULT = re.compile(
    r"\d[\d,.]*\s?%|[$₹€£]\s?\d|\b\d[\d,]*\+|"
    r"\b\d[\d,]*\s+(?:users|customers|clients|students|people|members|projects|events|teams|hours|reports)\b",
    re.I,
)


class ResumeError(Exception):
    """A problem with the file, worded for the person who uploaded it."""


def read_resume(name, data):
    """Return the text of a PDF or TXT resume, or raise ResumeError."""
    if name.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted and not reader.decrypt(""):
                raise ResumeError("This PDF is password protected. Please upload one without a password.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except ResumeError:
            raise
        except (PyPdfError, ValueError, KeyError, TypeError, OSError, NotImplementedError) as error:
            raise ResumeError("This PDF could not be read. Try saving it again as a PDF, or upload a TXT file.") from error
    else:
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ResumeError("This text file could not be read. Please save it as UTF-8 text.")

    if len(text.split()) < 30:
        raise ResumeError(
            "Almost no text was found in this file. If it is a scan or a picture, "
            "export your resume as a normal PDF from Word or Google Docs. Hiring software cannot read scans either."
        )
    return text


def parse_keywords(raw):
    """Split on commas and new lines, dropping blanks and repeats."""
    unique = {}
    for word in re.split(r"[,\n]", raw):
        word = " ".join(word.split())
        if word:
            unique.setdefault(word.lower(), word)
    return list(unique.values())


def find_keyword(text, keyword):
    """Whole-word matches, so "Java" is not found in "JavaScript", nor "C" in "C++"."""
    pattern = r"\s+".join(re.escape(part) for part in keyword.split())
    return re.finditer(rf"(?<![a-z0-9]){pattern}(?![a-z0-9+#])", text, re.I)


def has_keyword(text, keyword):
    return any(find_keyword(text, keyword))


def highlight(text, keywords):
    """Cut the text into [piece, kind] pairs. Kind is "keyword", "result", "verb" or ""."""
    found = [(m.span(), "keyword") for word in keywords for m in find_keyword(text, word)]
    found += [(m.span(), "result") for m in RESULT.finditer(text)]
    found += [(m.span(), "verb") for m in re.finditer(r"[a-z]+", text, re.I) if m[0].lower() in ACTION_VERBS]

    pieces, position = [], 0
    for (start, end), kind in sorted(found, key=lambda item: (item[0][0], -item[0][1])):
        if start < position:
            continue  # already inside an earlier highlight
        if start > position:
            pieces.append([text[position:start], ""])
        pieces.append([text[start:end], kind])
        position = end
    if position < len(text):
        pieces.append([text[position:], ""])
    return pieces


def has_heading(text, *names):
    """True when a short line looks like one of these section headings."""
    return any(
        len(line.split()) <= 5 and re.search(rf"\b({'|'.join(names)})\b", line, re.I)
        for line in text.splitlines()
    )


def score_resume(text, keywords):
    """Score each area out of 100. Every lost point has a matching tip."""
    matched = [word for word in keywords if has_keyword(text, word)]
    missing = [word for word in keywords if word not in matched]
    tips = []

    def check(passed, points, tip):
        if not passed:
            tips.append(tip)
        return points if passed else 0

    if missing:
        tips.append(f"Add these keywords if you truly have the skill: {', '.join(missing)}.")

    verbs = len({word for word in re.findall(r"[a-z]+", text.lower()) if word in ACTION_VERBS})
    results = len(RESULT.findall(text))
    experience = check(
        has_heading(text, "experience", "employment", "internships?", "projects?", "work history"), 40,
        "Add a section headed Experience, Internships or Projects.")
    experience += min(verbs, 5) * 6
    if verbs < 5:
        tips.append("Start more bullet points with action verbs, such as built, led, designed or improved.")
    experience += min(results, 3) * 10
    if results < 3:
        tips.append("Show results with numbers, for example “cut report time by 30%” or “trained 40 students”.")

    education = check(has_heading(text, "education", "academic", "qualifications?"), 50,
                      "Add a section headed Education.")
    education += check(DEGREE.search(text), 50, "Name your degree or diploma, for example BCA, B.Tech or Bachelor of Commerce.")

    words = len(text.split())
    structure = check(EMAIL.search(text), 20, "Add your email address.")
    structure += check(PHONE.search(text), 20, "Add your phone number.")
    structure += check(has_heading(text, "skills?", "technologies"), 20, "Add a section headed Skills.")
    structure += check(len(BULLET.findall(text)) >= 3, 20, "Use bullet points instead of long paragraphs.")
    structure += check(200 <= words <= 1100, 20,
                       f"Aim for one to two pages (about 200 to 1,100 words). Yours has {words}.")

    scores = {
        "Keywords": 100 * len(matched) / len(keywords) if keywords else 0,
        "Experience": experience,
        "Education": education,
        "Structure": structure,
    }
    return {
        "scores": scores,
        "total": sum(scores[area] * weight for area, weight in WEIGHTS.items()),
        "matched": matched,
        "missing": missing,
        "tips": tips,
    }
