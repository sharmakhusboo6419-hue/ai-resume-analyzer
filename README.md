# AI Resume Analyzer

Scores a resume against the keywords in a job advert, lists what to fix, and uses Google Gemini for a written review and for rewriting weak bullet points.

The website shows the resume with matched keywords, results and action verbs highlighted.

- Upload a PDF, Word (.docx) or TXT resume.
- Paste a job advert and the app picks out the skills it asks for as keywords.
- Other spellings of a skill count as a match: "JS" for JavaScript, "PowerBI" for Power BI, "Postgres" for PostgreSQL.
- Weak phrases such as "responsible for" or "worked on" are marked in red. Click one to send that line to the bullet rewriter.
- Build a resume from scratch at `/build.html`: fill in a form, watch a live preview, then download it as a PDF or an editable Word file, or send it straight to the checker. Progress is saved in the browser only.

## Run the website

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r api/requirements.txt
echo 'GEMINI_API_KEY=your-key' > .env
flask --app api/index run
```

Then open http://localhost:5000. Create a key at [Google AI Studio](https://aistudio.google.com/apikey). Git ignores `.env`. Without a key the scoring still works and the AI features are switched off.

## Put it on Vercel

1. Import this repository at [vercel.com/new](https://vercel.com/new). The settings come from `vercel.json`.
2. Under **Settings > Environment Variables**, add `GEMINI_API_KEY`, then redeploy.
3. Add your own address under **Settings > Domains**.

Never put the key in the code. The site allows each visitor about 10 AI requests an hour, but Vercel can run several copies that count separately. Set a quota for the key in Google as well.

## Streamlit version

`app.py` is the older Streamlit version and uses the same scoring. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`, add the key, then:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Files

- `public/`: the web pages (`index.html` is the checker, `build.html` the resume builder)
- `api/index.py`: the website's server
- `resume.py`: reading files, scoring and highlighting
- `builder.py`: turning the resume builder's form into a Word file
- `ai.py`: Gemini requests
- `app.py`: the Streamlit version
- `tests/`: run with `pip install pytest` and `python -m pytest` after installing both requirements files
