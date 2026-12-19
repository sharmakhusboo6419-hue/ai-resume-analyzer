"""Reading a resume file and scoring it. No AI and no screen code in here."""
import io
import re
import zipfile
from xml.etree import ElementTree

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


# Phrases that describe duties instead of achievements. Highlighted so they can be rewritten.
WEAK = re.compile(
    r"\b(?:responsible for|duties (?:included?|were)|worked on|helped(?: with| to)?|assisted (?:with|in)|"
    r"involved in|participated in|tasked with|in charge of)\b",
    re.I,
)

# Different ways of writing the same skill. A keyword matches any spelling in its group.
SYNONYMS = [
    ["JavaScript", "JS"], ["TypeScript", "TS"], ["Node.js", "NodeJS"], ["React", "React.js", "ReactJS"],
    ["Vue", "Vue.js", "VueJS"], ["Next.js", "NextJS"], ["Express.js", "ExpressJS"],
    ["PostgreSQL", "Postgres"], ["MongoDB", "Mongo"], ["MS SQL", "SQL Server", "MSSQL"],
    ["C#", "CSharp", "C Sharp"], ["Golang", "Go language"], ["HTML", "HTML5"], ["CSS", "CSS3"],
    ["Machine Learning", "ML"], ["Artificial Intelligence", "AI"], ["Deep Learning"],
    ["Natural Language Processing", "NLP"], ["Computer Vision"], ["Large Language Models", "LLM", "LLMs"],
    ["scikit-learn", "sklearn", "scikit learn"], ["Amazon Web Services", "AWS"], ["Google Cloud", "GCP", "Google Cloud Platform"],
    ["Microsoft Azure", "Azure"], ["Kubernetes", "K8s"], ["CI/CD", "CICD", "continuous integration"],
    ["Excel", "MS Excel", "Microsoft Excel"], ["MS Office", "Microsoft Office"], ["PowerPoint", "MS PowerPoint"],
    ["Power BI", "PowerBI"], ["Google Sheets", "GSheets"], ["User Experience", "UX"], ["User Interface", "UI"],
    ["Search Engine Optimization", "Search Engine Optimisation", "SEO"], ["Customer Relationship Management", "CRM"],
    ["Object Oriented Programming", "Object-Oriented Programming", "OOP", "OOPs"],
    ["Data Structures and Algorithms", "DSA"], ["REST API", "REST APIs", "RESTful API", "RESTful"],
    ["Data Analysis", "Data Analytics"], ["Data Visualization", "Data Visualisation"],
    ["Communication", "Communication Skills"], ["Teamwork", "Team Work", "Team Player"],
    ["Problem Solving", "Problem-Solving"], ["Time Management"], ["Leadership"],
]
_SYNONYMS = {name.lower(): group for group in SYNONYMS for name in group}

# Skills to look for in a pasted job advert. Each group's first name is the one shown.
SKILLS = SYNONYMS + [[name] for name in (
    "Python Java C++ SQL MySQL SQLite Oracle MATLAB Kotlin Swift Dart Flutter PHP Ruby Rust Scala Bash Linux "
    "Django Flask FastAPI Angular Bootstrap Tailwind jQuery GraphQL Redis Docker Jenkins Terraform Git GitHub "
    "Pandas NumPy TensorFlow PyTorch Keras OpenCV Tableau Looker Snowflake Spark Hadoop Airflow Databricks ETL "
    "Statistics Figma Canva Photoshop Illustrator Wireframing Prototyping Selenium Jira Agile Scrum Salesforce SAP "
    "Tally GST Accounting Bookkeeping Auditing Taxation Budgeting Forecasting Recruitment Payroll Onboarding "
    "Negotiation Sales Marketing Copywriting Branding Presentation Research Documentation Testing Debugging"
).split()] + [[name] for name in (
    "Spring Boot", "Digital Marketing", "Social Media", "Content Writing", "Email Marketing", "Google Analytics", "Google Ads",
    "Financial Analysis", "Financial Modelling", "Financial Modeling", "Market Research", "Business Analysis",
    "Project Management", "Product Management", "Stakeholder Management", "Customer Service", "Lead Generation",
    "Data Entry", "Data Cleaning", "Data Mining", "Data Modelling", "Data Modeling", "A/B Testing", "Unit Testing",
    "Manual Testing", "Automation Testing", "Cloud Computing", "Cyber Security", "Cybersecurity", "Networking",
    "Version Control", "Microservices", "System Design", "Prompt Engineering", "Generative AI", "Attention to Detail",
    "Critical Thinking", "Public Speaking", "Written Communication", "Microsoft Word", "VLOOKUP", "Pivot Tables",
)]

_KNOWN = {name.lower() for group in SKILLS for name in group}


class ResumeError(Exception):
    """A problem with the file, worded for the person who uploaded it."""


def read_resume(name, data):
    """Return the text of a PDF or TXT resume, or raise ResumeError."""
    if name.lower().endswith(".docx"):
        text = _read_docx(data)
    elif name.lower().endswith(".pdf"):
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


def _read_docx(data):
    """Text of a Word file: headers first (contact details often sit there), then the body."""
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            parts = sorted(n for n in archive.namelist() if re.fullmatch(r"word/header\d*\.xml", n))
            parts.append("word/document.xml")
            lines = []
            for part in parts:
                if part not in archive.namelist() or archive.getinfo(part).file_size > 20_000_000:
                    continue
                for paragraph in ElementTree.fromstring(archive.read(part)).iter(f"{word}p"):
                    pieces = []
                    # Only text runs: a paragraph's settings also contain <w:tab> elements (tab stops).
                    for node in (node for run in paragraph.iter(f"{word}r") for node in run.iter()):
                        if node.tag == f"{word}t":
                            pieces.append(node.text or "")
                        elif node.tag == f"{word}tab":
                            pieces.append("\t")
                        elif node.tag in (f"{word}br", f"{word}cr"):
                            pieces.append("\n")
                    line = "".join(pieces)
                    # Word keeps list bullets outside the text. Put one back so bullets are counted.
                    if line.strip() and paragraph.find(f"{word}pPr/{word}numPr") is not None:
                        line = "• " + line.lstrip()
                    lines.append(line)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, ValueError, OSError) as error:
        raise ResumeError("This Word file could not be read. Try saving it again as .docx or as a PDF.") from error
    return "\n".join(lines)


def parse_keywords(raw):
    """Split on commas and new lines, dropping blanks and repeats."""
    unique = {}
    for word in re.split(r"[,\n]", raw):
        word = " ".join(word.split())
        if word:
            unique.setdefault(word.lower(), word)
    return list(unique.values())


def _keyword_pattern(spelling, plural):
    parts = spelling.split()
    # "Power BI" also matches "PowerBI" and "Power-BI".
    pattern = r"[\s-]*".join(re.escape(part) for part in parts) if len(parts) > 1 else re.escape(spelling)
    # Simple plurals: "dashboard" matches "dashboards". Known skill names and short words are left
    # exact, so "excels" is not taken for Excel.
    if plural and len(spelling) >= 4 and spelling[-1].isalpha() and spelling[-1].lower() != "s":
        pattern += "s?"
    return pattern


def find_keyword(text, keyword):
    """Whole-word matches of the keyword or another spelling of it.

    "Java" is not found in "JavaScript", nor "C" in "C++", but "JS" counts for "JavaScript".
    """
    known = " ".join(keyword.split()).lower() in _KNOWN
    spellings = _SYNONYMS.get(" ".join(keyword.split()).lower(), [keyword])
    if keyword.lower() not in (name.lower() for name in spellings):
        spellings = [keyword, *spellings]
    # Longest first, so "Microsoft Excel" is highlighted whole rather than just "Excel".
    either = "|".join(_keyword_pattern(name, not known) for name in sorted(spellings, key=len, reverse=True))
    return re.finditer(rf"(?<![a-z0-9])(?:{either})(?![a-z0-9+#])", text, re.I)


def has_keyword(text, keyword):
    return any(find_keyword(text, keyword))


def keywords_from_advert(advert):
    """Skills named in a job advert, in the order they first appear, spelled as the advert spells them."""
    found = []
    for group in SKILLS:
        match = next(find_keyword(advert, group[0]), None)
        if match:
            written = " ".join(match[0].split()).lower()
            name = next((name for name in group if name.lower() == written), group[0])
            found.append((match.start(), name))
    names, seen = [], set()
    for _, name in sorted(found):
        if name.lower() not in seen:
            seen.add(name.lower())
            names.append(name)
    return names[:40]


def weak_lines(text):
    """Lines that describe duties ("responsible for...") instead of results."""
    return [line.strip(" \t•●▪◦‣*-–") for line in text.splitlines() if WEAK.search(line)]


def highlight(text, keywords):
    """Cut the text into [piece, kind] pairs. Kind is "weak", "keyword", "result", "verb" or ""."""
    found = [(m.span(), "weak") for m in WEAK.finditer(text)]
    found += [(m.span(), "keyword") for word in keywords for m in find_keyword(text, word)]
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
    weak = weak_lines(text)
    if weak:
        tips.append(
            f"{len(weak)} line{'s' if len(weak) > 1 else ''} describe{'' if len(weak) > 1 else 's'} duties "
            "(“responsible for”, “worked on”) instead of results. They are marked in red on your resume: "
            "click one to rewrite it.")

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
