import os

import streamlit as st

from ai import AIError, analyze_resume, rewrite_bullet
from resume import WEIGHTS, ResumeError, parse_keywords, read_resume, score_resume

st.set_page_config(page_title="AI Resume Analyzer", page_icon="📄", layout="wide")


def setting(name):
    """Read a setting from Streamlit secrets, or from an environment variable."""
    try:
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except FileNotFoundError:
        pass  # no secrets file: use the environment
    return os.environ.get(name, "").strip()


API_KEY = setting("GEMINI_API_KEY")
MODEL = setting("GEMINI_MODEL")


def show_result(result):
    st.divider()
    left, right = st.columns([2, 3], gap="large")
    score = result["score"]

    with left:
        st.metric("Estimated score", f"{score['total']:.0f} / 100")
        for area, weight in WEIGHTS.items():
            value = score["scores"][area]
            st.progress(round(value), text=f"**{area}**: {value:.0f} / 100 (counts for {weight:.0%})")
        st.caption("A guide based on common resume advice. Each company's hiring software works differently.")

    with right:
        st.subheader("What to fix")
        if score["tips"]:
            st.markdown("\n".join(f"- {tip}" for tip in score["tips"]))
        else:
            st.success("All the basic checks passed.")
        st.markdown(f"**Keywords found:** {', '.join(score['matched']) or 'none'}")

    st.subheader("AI review")
    if result["review"]:
        st.markdown(result["review"])
        st.download_button("Download review", result["review"], file_name="resume-review.md", on_click="ignore")
    else:
        st.warning(result["problem"])


st.title("AI Resume Analyzer")
st.write("See how well your resume fits a job, and what to fix first.")

if not API_KEY:
    st.info("The AI features are off because no Gemini API key is set. Resume scoring still works.")

check_tab, bullet_tab, about_tab = st.tabs(["Check my resume", "Improve a bullet point", "About"])

with check_tab:
    with st.form("resume_form"):
        left, right = st.columns(2)
        role = left.text_input("Job you are applying for", placeholder="e.g. Data Analyst", max_chars=100)
        file = left.file_uploader("Your resume (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"])
        raw_keywords = right.text_area(
            "Keywords from the job advert, separated by commas",
            placeholder="e.g. Python, SQL, Power BI, Excel", height=180, max_chars=2000)
        submitted = st.form_submit_button("Check my resume", type="primary")
    if API_KEY:
        st.caption("Your resume is sent to Google Gemini for the AI review. This app does not save it.")

    if submitted:
        st.session_state.pop("result", None)
        keywords = parse_keywords(raw_keywords)
        if not (role.strip() and file and keywords):
            st.error("Please fill in the job, upload your resume and add at least one keyword.")
        else:
            try:
                text = read_resume(file.name, file.getvalue())
                result = {"score": score_resume(text, keywords), "review": None,
                          "problem": "The AI review is off because no Gemini API key is set."}
                if API_KEY:
                    with st.spinner("Reading your resume..."):
                        try:
                            result["review"] = analyze_resume(
                                API_KEY, MODEL, text, role.strip(), result["score"]["missing"])
                        except AIError as error:
                            result["problem"] = str(error)
                st.session_state["result"] = result
            except ResumeError as error:
                st.error(str(error))

    # Kept in the session so the result stays when another part of the page is used.
    if "result" in st.session_state:
        show_result(st.session_state["result"])

with bullet_tab:
    with st.form("bullet_form"):
        bullet_role = st.text_input("Job you are applying for", placeholder="e.g. Software Engineering Intern", max_chars=100)
        bullet = st.text_area("Bullet point to improve", max_chars=1000,
                              placeholder="e.g. I was responsible for the company website and fixing bugs.")
        rewrite = st.form_submit_button("Rewrite it", type="primary", disabled=not API_KEY)
    if rewrite:
        st.session_state.pop("rewrite", None)
        if not (bullet_role.strip() and bullet.strip()):
            st.error("Please fill in both the job and the bullet point.")
        else:
            with st.spinner("Rewriting..."):
                try:
                    st.session_state["rewrite"] = rewrite_bullet(API_KEY, MODEL, bullet.strip(), bullet_role.strip())
                except AIError as error:
                    st.error(str(error))
    if "rewrite" in st.session_state:
        st.markdown(st.session_state["rewrite"])
        st.caption("Replace every [X] with your real number, and only use what is true.")

with about_tab:
    st.markdown("""
**How the score works**

- **Keywords (40%)**: how many of your keywords appear in the resume as whole words.
- **Experience (30%)**: an experience or projects section, action verbs, and results with numbers.
- **Education (15%)**: an education section and a named degree or diploma.
- **Structure (15%)**: contact details, a skills section, bullet points and a sensible length.

The score is worked out by fixed rules, so the same resume always gets the same score.
The written review comes from Google Gemini and can make mistakes.

Built with Python, Streamlit, pypdf and Google Gemini by Khusboo Sharma.
""")
