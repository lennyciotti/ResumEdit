# ResumEdit

An AI tool that edits your resume and tailors it to the job description, then helps you with the cover letter. It runs on Claude.

**New here?** Read the [user guide and project overview](https://claude.ai/artifact/G3m7QqsrfpCUZwGN4vbcvn).

Paste a job description and upload your resume (PDF, Word or text). The app:

1. **Tailors the resume:** rephrases, edits, cuts and reorders it to match the posting. It never invents experience; requirements you don't meet are listed as gaps instead.
2. **Looks up the hiring manager** with web search, and only uses a name it actually found in a source.
3. **Writes talking points** so you can write the letter yourself: your matching facts in order, plus a question per point that pulls out the personal detail only you know.
4. **Drafts a cover letter and humanizes it,** optionally in your own voice from a writing sample you provide, then flags common AI-writing patterns that remain.

## Setup

You need Python 3.10+ and an Anthropic API key from [console.anthropic.com](https://console.anthropic.com). The key is billed per use and is separate from a Claude subscription. A full run costs roughly $0.20 to $0.50 on Claude Opus 5.5.

```bash
git clone <this repo's URL> resumEdit
cd resumEdit
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env
```

## Run

```bash
.venv/bin/streamlit run app.py
```

The app opens at http://localhost:8501. Running from a terminal needs the key in your environment (`export ANTHROPIC_API_KEY=...`). In VS Code, open the folder and use **Run and Debug → Resume Tailor**, which reads `.env` for you.

## Your writing voice (optional)

Paste 150+ words you wrote yourself into **Your writing voice** and the humanizer will match your rhythm and word choices. The sample is saved locally in `voice_sample.txt`, which is git-ignored.

AI detectors such as GPTZero can still flag a letter the model wrote, even in your voice. The talking points are there so you can write it in your own sentences.

## Files

- `resumeedit.py` – the pipeline (tailor, lookup, talking points, draft, humanize)
- `app.py` – the Streamlit interface
- `.vscode/launch.json` – VS Code run configuration
