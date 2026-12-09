"""Build docs/ResumEdit_Guide.pdf for the ResumEdit repo."""
import sys
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)

OUT = sys.argv[1]
INK = colors.HexColor("#1b1f24")
ACCENT = colors.HexColor("#1f5fa8")
SOFT = colors.HexColor("#eef3f9")
LINE = colors.HexColor("#c9d4e2")
MUTED = colors.HexColor("#5a6472")

ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=10.5, leading=15,
                      textColor=INK, spaceAfter=7)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=12.5, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=20,
                    textColor=ACCENT, spaceBefore=14, spaceAfter=8)
h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12, leading=16,
                    spaceBefore=10, spaceAfter=5)
title = ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=26, leading=30,
                       textColor=INK, spaceAfter=6)
subtitle = ParagraphStyle("subtitle", parent=body, fontSize=13, leading=18, textColor=MUTED, spaceAfter=4)
cell = ParagraphStyle("cell", parent=body, fontSize=9.5, leading=13, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
code = ParagraphStyle("code", fontName="Courier", fontSize=9, leading=12.5, textColor=INK)
box = ParagraphStyle("box", parent=cell, alignment=TA_CENTER, fontSize=9, leading=12)
boxb = ParagraphStyle("boxb", parent=box, fontName="Helvetica-Bold", fontSize=10)

story = []
P = lambda t, s=body: story.append(Paragraph(t, s))


def bullets(items, style=body):
    story.append(ListFlowable([ListItem(Paragraph(i, style), leftIndent=12) for i in items],
                              bulletType="bullet", start="•", leftIndent=12, bulletFontSize=9))
    story.append(Spacer(1, 4))


def steps(items):
    story.append(ListFlowable([ListItem(Paragraph(i, body), leftIndent=16) for i in items],
                              bulletType="1", leftIndent=16, bulletFontName="Helvetica-Bold"))
    story.append(Spacer(1, 4))


def codeblock(text):
    t = Table([[Preformatted(text, code)]], colWidths=[6.5 * inch])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(t)
    story.append(Spacer(1, 8))


def table(rows, widths, header=True):
    data = [[Paragraph(c, cellb if (header and r == 0) else cell) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * inch for w in widths], repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), SOFT))
    t.setStyle(TableStyle(st))
    story.append(t)
    story.append(Spacer(1, 10))


def pipeline():
    """Flow diagram: inputs -> four steps -> outputs, as a row of boxes with arrows."""
    stages = [("Inputs", "Resume, job posting, optional URL and writing sample"),
              ("1. Tailor", "Rephrase, edit, cut and reorder the resume"),
              ("2. Find manager", "Web search for a named, sourced contact"),
              ("3. Points + draft", "Talking points and a draft letter, in parallel"),
              ("4. Humanize", "Rewrite in a human voice, then check for AI patterns"),
              ("Outputs", "Four tabs with downloads")]
    cells, widths = [], []
    for i, (name, desc) in enumerate(stages):
        cells.append([Paragraph(name, boxb), Paragraph(desc, box)])
        widths.append(0.98 * inch)
        if i < len(stages) - 1:
            cells.append(Paragraph("&#8594;", ParagraphStyle("arr", parent=boxb, fontSize=14, textColor=ACCENT)))
            widths.append(0.16 * inch)
    t = Table([cells], colWidths=widths)
    st = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 3),
          ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 6),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
    for c in range(0, len(cells), 2):
        fill = ACCENT if c in (0, len(cells) - 1) else SOFT
        st += [("BOX", (c, 0), (c, 0), 0.8, ACCENT), ("BACKGROUND", (c, 0), (c, 0), fill)]
    t.setStyle(TableStyle(st))
    story.append(t)
    story.append(Spacer(1, 10))


# ---------------------------------------------------------------- cover / summary
P("ResumEdit", title)
P("User guide and project overview", subtitle)
P("Lenny Ciotti &#183; December 2026 &#183; "
  "<link href='https://github.com/lennyciotti/ResumEdit' color='#1f5fa8'>github.com/lennyciotti/ResumEdit</link>", small)
story.append(Spacer(1, 10))
P("ResumEdit is a local web app that tailors a resume to a specific job posting and helps write the cover "
  "letter. It runs four steps on Anthropic's Claude API: it tailors the resume without inventing experience, "
  "searches the web for the hiring manager, produces talking points and a draft letter, and rewrites the "
  "letter to sound human. This guide explains how to install and use it, how it works, and what testing showed.")
pipeline()
P("<b>What to expect:</b> a full run takes about one to two minutes and costs roughly $0.20 to $0.50 in API "
  "usage. All results appear on one page with download buttons.", body)

# ---------------------------------------------------------------- setup
P("1. Before you start", h1)
table([["You need", "Details"],
       ["Python 3.10 or newer", "Check with <font name='Courier'>python3 --version</font>. Tested on Python 3.12."],
       ["Git", "To download the project. On a Mac it installs with the Xcode command-line tools."],
       ["An Anthropic API key", "Create one at <link href='https://console.anthropic.com' color='#1f5fa8'>console.anthropic.com</link> "
        "and add a few dollars of credit. The API is billed per use and is separate from a Claude.ai subscription."],
       ["About 10 minutes", "For the first setup. After that, starting the app takes one command."]],
      [1.7, 4.8])

P("2. Install", h1)
P("Open a terminal and run these commands one at a time:")
codeblock("git clone https://github.com/lennyciotti/ResumEdit.git\n"
          "cd ResumEdit\n"
          "python3 -m venv .venv\n"
          ".venv/bin/pip install -r requirements.txt")
P("Then give the app your API key. Replace the placeholder with your own key:")
codeblock("export ANTHROPIC_API_KEY=sk-ant-your-key-here")
P("That sets the key for the current terminal window only. To keep it, also save it in a file named "
  "<font name='Courier'>.env</font> in the project folder (the line <font name='Courier'>ANTHROPIC_API_KEY=sk-ant-...</font>). "
  "The file is git-ignored, so the key is never uploaded.", body)
P("On Windows, use <font name='Courier'>.venv\\Scripts\\pip</font> and <font name='Courier'>.venv\\Scripts\\streamlit</font> "
  "in place of the <font name='Courier'>.venv/bin/</font> paths, and <font name='Courier'>set ANTHROPIC_API_KEY=...</font> "
  "to set the key.", small)

P("3. Start the app", h1)
P("<b>From a terminal</b>, inside the ResumEdit folder:")
codeblock(".venv/bin/streamlit run app.py")
P("Your browser opens <font name='Courier'>http://localhost:8501</font>. The first time, Streamlit asks for an "
  "email address in the terminal; leave it blank and press Enter. Stop the app with Ctrl+C.")
P("<b>From VS Code</b>: open the ResumEdit folder, choose <i>Python: Select Interpreter</i> and pick the one in "
  "<font name='Courier'>.venv</font>, then open Run and Debug and start <i>Resume Tailor</i>. This reads the key from "
  "<font name='Courier'>.env</font>. Don't use the <i>Run Python File</i> play button: a Streamlit app has to be "
  "started with <font name='Courier'>streamlit run</font>.")

# ---------------------------------------------------------------- usage
P("4. Using the app", h1)
P("Fill in the page from top to bottom, then click <b>Tailor it</b>.")
table([["Field", "What to enter", "Required"],
       ["Your resume", "Upload a PDF, Word (.docx), text or Markdown file, or paste the text.", "Yes"],
       ["Job description", "Paste the full posting, including responsibilities and requirements.", "Yes"],
       ["Job posting URL", "The posting's link. Helps the hiring-manager search.", "No"],
       ["Cover letter notes", "Anything the letter should mention, such as a referral or relocation.", "No"],
       ["Look up the hiring manager", "Untick to skip the web search and save about 20 seconds.", "No"],
       ["Your writing voice", "150+ words the user wrote without AI help (an old letter or email). The rewrite "
        "copies its rhythm and word choice, not its content. Saved on the computer for next time.", "No"]],
      [1.55, 4.15, 0.8])
P("Results appear in four tabs:")
table([["Tab", "What it shows"],
       ["Tailored resume", "The edited resume (download as Markdown), a log of every change, the posting's keywords "
        "the resume matches, and requirements the resume does not support. Those gaps are listed, never added."],
       ["Talking points", "Notes for writing the letter yourself: the points to make in order, the resume facts behind "
        "each, a question per point that draws out a personal detail, and a list of facts to state carefully."],
       ["Cover letter", "The humanized letter (download as text), any AI-writing patterns still detected, and the "
        "draft before humanizing."],
       ["Hiring manager", "The name and title found, a confidence level and the source links, or a note that none was found."]],
      [1.4, 5.1])

# ---------------------------------------------------------------- how it works
P("5. How it works", h1)
P("The project has two Python files. <font name='Courier'>resumeedit.py</font> holds the pipeline and calls the "
  "Claude API; <font name='Courier'>app.py</font> is the Streamlit interface around it. Every request uses Claude "
  "Opus 5.5 with streaming, so long responses don't time out.")
table([["Step", "Function", "How it works", "Effort"],
       ["Read the resume", "extract_text", "pypdf for PDF, python-docx for Word, plain decoding for text.", "n/a"],
       ["1. Tailor", "tailor_resume", "Returns JSON through a strict schema: the tailored resume, a change log, "
        "matched keywords and gaps. The prompt forbids inventing employers, dates, skills or metrics.", "High"],
       ["2. Find manager", "find_hiring_manager", "Uses Claude's server-side web search (up to 6 searches) and web "
        "fetch for the posting URL. Returns a name only with a source, plus a confidence level.", "Medium"],
       ["3a. Talking points", "talking_points", "Structured JSON of points, evidence and questions. Runs in a parallel "
        "thread with the draft, so it adds no waiting time.", "Medium"],
       ["3b. Draft", "draft_cover_letter", "250 to 350 words from resume facts only, told as one story rather than "
        "a requirement-by-requirement list.", "High"],
       ["4. Humanize", "humanize", "A rewrite pass with explicit voice rules, then a regex check for banned phrases and "
        "AI-writing patterns. If any remain, one targeted repair pass runs.", "Low, or medium with a sample"]],
      [1.05, 1.3, 3.25, 0.9])
P("<b>Reliability features.</b> Requests opt into server-side refusal fallbacks, so a declined request is retried on "
  "a fallback model inside the same call. Web-search turns that pause are resumed automatically, up to six times. "
  "Truncated or refused responses raise a clear error, which the interface shows instead of crashing.")

P("6. Design decisions", h1)
P("No invented experience", h2)
P("Tailoring and drafting may only use facts from the resume. If the posting asks for something the candidate "
  "lacks, it goes in the <i>gaps</i> list for the user to address honestly.")
P("Humanizing without temperature", h2)
P("The original plan was to lower the sampling temperature for the cover letter. Current Claude models reject the "
  "temperature parameter, so humanizing is instead a separate rewrite with explicit style rules: mixed sentence "
  "lengths, contractions, plain words, no em dashes. It also bans 20 stock phrases and checks for ten common "
  "AI-writing patterns adapted from GPTZero's published list, such as overblown importance, \"not just X, but Y\" "
  "constructions and habitual lists of three. A lower effort level keeps the rewrite loose.")
P("Writing in the user's voice", h2)
P("A pasted writing sample lets the rewrite imitate how the user actually writes, instead of a generic human voice. "
  "The sample is used for style only, and stays in a local, git-ignored file.")
P("Talking points instead of only a finished letter", h2)
P("Testing showed that AI detectors still flag model-written letters (section 7). Talking points give the user "
  "everything needed to write the letter in their own sentences, which reads as theirs to both people and detectors.")

# ---------------------------------------------------------------- testing
P("7. Testing and results", h1)
P("<b>End-to-end run.</b> The full pipeline ran on a sample resume and a fictional posting. The tailoring step "
  "listed three genuine gaps instead of claiming them, the lookup correctly reported no hiring manager for a "
  "made-up company, and the final letter had no flagged phrases.")
P("<b>Humanizer check.</b> A deliberately AI-sounding sample letter triggered 12 of the app's pattern checks. After "
  "the humanize step, none remained, in about 4 seconds.")
P("<b>AI detectors.</b> A real letter produced by the app for a People Analytics role was submitted to three free "
  "online detectors, with contact details removed:")
table([["Text tested", "GPTZero", "Grammarly", "QuillBot"],
       ["App letter, standard humanizer", "100% AI", "100% AI", "2% AI"],
       ["Same letter, rewritten in the author's voice", "100% AI", "Not rechecked*", "Not rechecked"],
       ["A cover letter the author wrote by hand in 2019", "100% human", "Not tested", "Not tested"]],
      [2.9, 1.2, 1.2, 1.2])
P("* Grammarly required an account for further scans.", small)
P("The results show that style rules and voice imitation change how a letter reads but do not hide model authorship "
  "from GPTZero, which correctly identified the author's own writing as human. QuillBot's detector disagreed with the "
  "other two. Because detector results vary this much, the app adds talking points for users who need a letter "
  "entirely in their own words.")

# ---------------------------------------------------------------- limits + troubleshooting
P("8. Limitations and privacy", h1)
bullets([
    "Resume text, the job posting and any writing sample are sent to Anthropic's API to be processed. Nothing else "
    "leaves the computer; the API key and writing sample are stored only in local, git-ignored files.",
    "The hiring-manager search often finds no one, especially for large companies; the letter then uses a generic "
    "greeting.",
    "The model can misread a resume. Users should review the tailored resume and the change log before sending it.",
    "Each run costs money on the user's API key. Cost estimates in this guide are approximate.",
])

P("9. Troubleshooting", h1)
table([["Problem", "Fix"],
       ["<font name='Courier'>No such file or directory: .venv/bin/streamlit</font>",
        "The terminal is in the wrong folder. Run <font name='Courier'>cd ResumEdit</font> first."],
       ["<font name='Courier'>No module named 'streamlit'</font>",
        "Python is not using the project's environment. In VS Code, select the <font name='Courier'>.venv</font> "
        "interpreter, or start the app with <font name='Courier'>.venv/bin/streamlit run app.py</font>."],
       ["Authentication error from the API",
        "The key is missing or wrong. Set <font name='Courier'>ANTHROPIC_API_KEY</font> again and restart the app."],
       ["\"Credit balance is too low\"", "Add credit in the Anthropic Console under Billing."],
       ["Nothing happens after clicking Tailor it", "Check the terminal for an error message, then restart with Ctrl+C."]],
      [2.4, 4.1])


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(inch, 0.55 * inch, "ResumEdit user guide")
    canvas.drawRightString(7.5 * inch, 0.55 * inch, f"Page {doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=inch, rightMargin=inch, topMargin=0.85 * inch,
                        bottomMargin=0.85 * inch, title="ResumEdit: User Guide and Project Overview",
                        author="Lenny Ciotti")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
