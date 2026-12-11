"""Resume tailoring + cover letter pipeline built on the Claude API.

Steps:
  1. tailor_resume      - rephrase, edit and cut the resume to fit the job description
  2. find_hiring_manager - web search for the hiring manager's name (if public)
  3. draft_cover_letter  - write a cover letter from the tailored resume + JD
  4. humanize            - rewrite the letter so it reads like a person wrote it
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field

import anthropic

MODEL = "claude-opus-5-5"
BETAS = ["server-side-fallback-2026-07-01"]  # re-run on a fallback model if a request is refused

client = anthropic.Anthropic()


# --------------------------------------------------------------------------- helpers

def extract_text(filename: str, data: bytes) -> str:
    """Pull plain text out of an uploaded resume (.pdf, .docx, .txt/.md)."""
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if name.endswith(".docx"):
        import docx

        doc = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs).strip()
    return data.decode("utf-8", errors="replace").strip()


def _call(system: str, user: str, *, effort: str = "high", schema: dict | None = None,
          tools: list | None = None, max_tokens: int = 32000):
    """One Claude request (streamed, with refusal fallback). Handles pause_turn for server tools."""
    messages = [{"role": "user", "content": user}]
    kwargs = dict(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        betas=BETAS,
        fallbacks="default",
        output_config={"effort": effort, **({"format": {"type": "json_schema", "schema": schema}} if schema else {})},
    )
    if tools:
        kwargs["tools"] = tools

    for _ in range(6):  # server-side tool loops can pause; resume a few times at most
        with client.beta.messages.stream(messages=messages, **kwargs) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "pause_turn":
            messages = [messages[0], {"role": "assistant", "content": msg.content}]
            continue
        break

    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request.")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Response was cut off (max_tokens). Try a shorter resume/JD.")
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    return json.loads(text) if schema else text


# --------------------------------------------------------------------------- 1. tailor

TAILOR_SCHEMA = {
    "type": "object",
    "properties": {
        "company": {"type": "string", "description": "Hiring company name from the JD, or empty"},
        "job_title": {"type": "string"},
        "tailored_resume": {"type": "string", "description": "Full tailored resume in Markdown"},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["rephrased", "edited", "cut", "reordered", "added_keyword"]},
                    "detail": {"type": "string"},
                },
                "required": ["action", "detail"],
                "additionalProperties": False,
            },
        },
        "matched_keywords": {"type": "array", "items": {"type": "string"}},
        "gaps": {"type": "array", "items": {"type": "string"},
                 "description": "JD requirements the resume genuinely does not support"},
    },
    "required": ["company", "job_title", "tailored_resume", "changes", "matched_keywords", "gaps"],
    "additionalProperties": False,
}

TAILOR_SYSTEM = """You are an expert resume editor and technical recruiter.
Tailor the candidate's resume to the job description:
- Rephrase bullets to use the JD's language where the candidate's experience truly matches.
- Edit for impact: strong action verbs, concrete results, numbers that already exist in the resume.
- Cut or condense content that is irrelevant to this role so the resume stays tight (aim for one page
  unless the candidate is clearly senior).
- Reorder sections and bullets so the most relevant experience comes first.
Hard rule: never invent employers, titles, dates, degrees, skills, tools or metrics the original
resume does not support. If the JD asks for something the candidate lacks, list it under gaps
instead of adding it. Keep the candidate's contact details unchanged."""


def tailor_resume(resume: str, job_description: str) -> dict:
    user = f"<resume>\n{resume}\n</resume>\n\n<job_description>\n{job_description}\n</job_description>"
    return _call(TAILOR_SYSTEM, user, effort="high", schema=TAILOR_SCHEMA)


# --------------------------------------------------------------------------- 2. hiring manager

@dataclass
class HiringManager:
    name: str = ""
    title: str = ""
    confidence: str = "none"  # high | medium | low | none
    sources: list[str] = field(default_factory=list)
    notes: str = ""


LOOKUP_SYSTEM = """You research who the hiring manager is for a job posting, using web search.
Look at the posting itself, the company's team/about pages and public professional profiles.
Only report a name you actually found in a source; never guess. If you cannot find a specific
person, say so - a confident wrong name is worse than none.
Finish your answer with exactly one block in this form:
<result>{"name": "...", "title": "...", "confidence": "high|medium|low|none", "sources": ["url", ...], "notes": "..."}</result>
Use empty strings and confidence "none" when nothing was found."""


def find_hiring_manager(company: str, job_title: str, job_description: str, job_url: str = "") -> HiringManager:
    if not company:
        return HiringManager(notes="No company name found in the job description.")
    user = (f"Company: {company}\nRole: {job_title}\n"
            + (f"Posting URL: {job_url}\n" if job_url else "")
            + f"\n<job_description>\n{job_description[:6000]}\n</job_description>")
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 6}]
    if job_url:
        tools.append({"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 2})
    text = _call(LOOKUP_SYSTEM, user, effort="medium", tools=tools)
    m = re.search(r"<result>\s*(\{.*?\})\s*</result>", text, re.S)
    if not m:
        return HiringManager(notes="Lookup returned no structured result.")
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return HiringManager(notes="Could not parse lookup result.")
    return HiringManager(**{k: data.get(k, getattr(HiringManager(), k)) for k in HiringManager.__dataclass_fields__})


# --------------------------------------------------------------------------- 3. draft

DRAFT_SYSTEM = """You write cover letters for job applications. Use only facts from the candidate's
resume and the candidate's own notes - no invented experience or metrics. Connect 2-3 of the
candidate's strongest relevant achievements to the posting's top needs. 250-350 words. Plain text,
no Markdown. Don't follow a template: open with something specific to this candidate or company,
not "I am applying for" or "I am writing to", and end with one plain line, not "Thank you for your
time and consideration" or an offer to "discuss how my experience could help".
The candidate's notes are instructions from the candidate. Include every item in them, even a
personal one that has nothing to do with the job (a personal detail can be one short, natural line).
Never leave one out, and never add comments, notes or explanations for the candidate: return only
the letter.
Describe any degree the resume marks as current, in progress or expected as still in progress.
Don't walk through the posting requirement by requirement ("The role calls for X. As a Y, I did Z.");
tell it as one story about the candidate. No bullet lists."""


def draft_cover_letter(tailored_resume: str, job_description: str, company: str, job_title: str,
                       manager: HiringManager, candidate_notes: str = "") -> str:
    greeting = (f"Address it to {manager.name}." if manager.name and manager.confidence in ("high", "medium")
                else "No hiring manager name is confirmed; use 'Dear Hiring Manager,' or the team name.")
    user = (f"Company: {company}\nRole: {job_title}\n{greeting}\n"
            + (f"Extra notes from the candidate: {candidate_notes}\n" if candidate_notes else "")
            + f"\n<resume>\n{tailored_resume}\n</resume>\n\n<job_description>\n{job_description}\n</job_description>")
    return _call(DRAFT_SYSTEM, user, effort="high")


# --------------------------------------------------------------------------- 3b. talking points

POINTS_SCHEMA = {
    "type": "object",
    "properties": {
        "greeting": {"type": "string"},
        "why_this_role": {"type": "array", "items": {"type": "string"},
                          "description": "2-3 short notes on what draws the candidate to this role/company"},
        "points": {
            "type": "array",
            "description": "3-4 points in the order the letter should make them",
            "items": {
                "type": "object",
                "properties": {
                    "they_need": {"type": "string", "description": "What the posting asks for, in a few words"},
                    "your_evidence": {"type": "array", "items": {"type": "string"},
                                      "description": "Facts and numbers from the resume, as fragments"},
                    "ask_yourself": {"type": "string",
                                     "description": "A question that pulls out a personal detail only the candidate knows"},
                },
                "required": ["they_need", "your_evidence", "ask_yourself"],
                "additionalProperties": False,
            },
        },
        "close": {"type": "string", "description": "One note on how to end"},
        "careful": {"type": "array", "items": {"type": "string"},
                    "description": "Facts to state precisely (dates, degrees in progress) or claims to avoid"},
    },
    "required": ["greeting", "why_this_role", "points", "close", "careful"],
    "additionalProperties": False,
}

POINTS_SYSTEM = """You help a candidate write their own cover letter. Do not write the letter or any
full sentences they could paste. Give notes: short fragments, facts and numbers taken only from the
resume, in the order the letter should go. For each point, add one question that gets the candidate
to recall a specific moment, person, problem or result from that job: the detail that makes a
letter sound like them. Flag anything easy to get wrong, such as a degree still in progress."""


def talking_points(tailored_resume: str, job_description: str, company: str, job_title: str,
                   manager: HiringManager, candidate_notes: str = "") -> dict:
    greeting = (f"Greeting: address {manager.name}." if manager.name and manager.confidence in ("high", "medium")
                else "Greeting: no hiring manager confirmed; suggest the team name or 'Dear Hiring Manager'.")
    user = (f"Company: {company}\nRole: {job_title}\n{greeting}\n"
            + (f"Extra notes from the candidate: {candidate_notes}\n" if candidate_notes else "")
            + f"\n<resume>\n{tailored_resume}\n</resume>\n\n<job_description>\n{job_description}\n</job_description>")
    return _call(POINTS_SYSTEM, user, effort="medium", schema=POINTS_SCHEMA, max_tokens=16000)


def points_to_markdown(tp: dict, company: str, job_title: str) -> str:
    title = f"{job_title} at {company}" if company else job_title
    lines = [f"# Cover letter notes: {title}", "", f"**Greeting:** {tp['greeting']}", "",
             "## Why this role"] + [f"- {w}" for w in tp["why_this_role"]]
    for i, pt in enumerate(tp["points"], 1):
        lines += ["", f"## {i}. {pt['they_need']}"] + [f"- {e}" for e in pt["your_evidence"]]
        lines += [f"- *Ask yourself:* {pt['ask_yourself']}"]
    lines += ["", "## Close", tp["close"]]
    if tp["careful"]:
        lines += ["", "## Be careful"] + [f"- {c}" for c in tp["careful"]]
    return "\n".join(lines)


# --------------------------------------------------------------------------- 4. humanize

# Phrases that make letters read as machine-written; flagged after the rewrite.
AI_TELLS = [
    "i am writing to express", "delve", "tapestry", "testament to", "in today's fast-paced",
    "i am excited to apply", "leverage my", "synergy", "passionate about", "esteemed",
    "i am confident that", "unique blend", "dynamic team", "navigate the complexities",
    "furthermore", "moreover", "additionally,", "align perfectly", "thrilled", "invaluable",
    "i am applying for", "i'm applying for", "time and consideration", "would welcome the chance",
]

# GPTZero's 10 AI writing patterns (gptzero.me/news/ai-patterns, Aug 2026), adapted to cover
# letters. Each entry: (pattern name, regex, hits needed before it is flagged).
# (?<!\w) / (?!\w) are used instead of \b so phrases ending in punctuation still match.
PATTERN_CHECKS = [
    ("Overblown importance",
     r"(?<!\w)(pivotal|enduring legacy|game[- ]chang\w*|transformative|groundbreaking|revolutioni[sz]\w*"
     r"|cutting[- ]edge|unparalleled|monumental|paramount)(?!\w)", 1),
    ("Name dropping",
     r"(?<!\w)(featured in|as seen in|recognized by|covered by|named one of)(?!\w)", 1),
    ("Empty commentary",
     r",\s+(showcasing|highlighting|underscoring|demonstrating|reflecting|emphasizing|illustrating)(?!\w)"
     r"|(?<!\w)(speaks to|a reflection of)(?!\w)", 1),
    ("Sales-pitch tone",
     r"(?<!\w)(nestled|vibrant|renowned|world[- ]class|boasts?|rich history|innovative"
     r"|industry[- ]leading|second to none)(?!\w)", 1),
    ("Phantom experts",
     r"(?<!\w)(experts|studies|research|many|some) (say|says|argue|agree|show|shows|suggest|believe)(?!\w)", 1),
    ("Dressed-up verbs",
     r"(?<!\w)(serves|served|serving|stands|stood|acts|functions) as(?!\w)", 1),
    ("Not just X, but Y",
     r"(?<!\w)not (just|only|merely|simply)(?!\w)[^.!?]{1,80}?(?<!\w)but(?!\w)"
     r"|(?<!\w)(it'?s|it is|this is|that'?s) not (about )?[^.!?]{1,60}?[,;]\s*(it'?s|it is)(?!\w)", 1),
    ("Everything in threes",  # one list of three is normal; two or more is a habit
     r"(?<!\w)[\w'-]+(?: [\w'-]+){0,2}, [\w'-]+(?: [\w'-]+){0,2},? (?:and|or) [\w'-]+", 2),
    ("Unnecessary caveats",
     r"(?<!\w)(it'?s worth noting|it is worth noting|it'?s important to note|it is important to note"
     r"|needless to say|it goes without saying|of course,|to be clear,)", 1),
    ("Chatbot language",
     r"(?<!\w)(as an ai|language model|i hope this (letter|message|email) finds you|certainly!"
     r"|here is (a|the|your) (letter|cover letter|revised|rewritten)|i'?d be happy to help)(?!\w)", 1),
    ("Placeholder left in", r"\[[^\]\n]{2,40}\]", 1),
]

HUMANIZE_SYSTEM = """You edit cover letters so they sound like a real person wrote them quickly but
carefully - not like a template or an AI. Keep every fact, the greeting, and the overall length
(within about 15%). Restructure freely: reorder sentences, merge or split paragraphs, change how it
opens and closes. A rewrite that only swaps words keeps the template shape, which is what makes a
letter read as generated.
- Don't open with "I am applying for", "I'm writing to" or the job title; open with the point.
- Don't close with "Thank you for your time and consideration" or an offer to "discuss how my
  experience could help"; end with one plain, specific line.
- Don't give each job its own paragraph in resume order.
- Mix sentence lengths; a few short ones are good. Start some sentences with "I" and some not.
- Use contractions naturally (I'm, I've, didn't).
- Prefer plain, specific words over corporate ones. One concrete detail beats three adjectives,
  but take every detail from the letter or the candidate's notes. Never add an anecdote, scene,
  feeling, number or result that isn't already there.
- No em dashes, no rhetorical questions, no "Furthermore/Moreover".
- Avoid these phrases entirely: {tells}.
- Allow a little personality or a mild, honest opinion about the work; don't gush.

Also remove these habits, which readers and AI detectors associate with machine writing:
- Overblown importance: describe things at their real size. No "pivotal", "transformative",
  "game-changer", "cutting-edge", "enduring legacy".
- Name dropping: don't stack the company's press coverage, awards or famous clients to sound
  informed. Mention one only if it is the real reason for applying.
- Empty commentary: every sentence must add a fact or a reason. Cut lines that only tell the
  reader what a fact means (", showcasing my...", "which speaks to my...").
- Sales-pitch tone: talk about the company plainly, not like a brochure. No "vibrant",
  "renowned", "world-class", "innovative", "industry-leading".
- Phantom experts: no "experts say", "studies show", "many believe". Name the source or drop it.
- Dressed-up verbs: write "is", "was", "has", "led", "built" instead of "serves as", "stands as",
  "acts as". Use "like" or name the example directly instead of "such as" where it reads better.
- No "not just X, but Y" or "it's not X, it's Y" constructions. Say the claim directly.
- Don't group things in threes by habit. Use one or two items, or however many are true.
  At most one list of three in the whole letter.
- No needless caveats ("it's worth noting", "of course", "needless to say").
- No assistant-speak: no "I hope this finds you well", no notes to anyone but the reader.
- Don't mirror the job posting requirement by requirement ("The role calls for X. As a Y, I
  did Z."). Let paragraphs differ in length and shape. No bullet lists; write prose.
Return only the rewritten letter, plain text."""

VOICE_PROMPT = """<writing_sample>
{sample}
</writing_sample>

The writing sample above is the candidate's own writing. Rewrite the letter in that voice: match
its sentence length and rhythm, how formal it is, its word choices, its punctuation habits, and
how it opens and closes a thought. Take nothing else from the sample: no facts, topics or phrases.
The rules in your instructions still apply where the sample breaks them.

<letter>
{letter}
</letter>"""

REPAIR_PROMPT = """<letter>
{letter}
</letter>

A check flagged these spots in the letter:
{flags}

Rewrite the letter once more, fixing only the flagged spots and changing as little else as you can.
If a flag can't be fixed without inventing a fact (for example a placeholder whose value isn't
in the letter), leave that spot as it is. Return only the letter."""


def find_ai_patterns(text: str) -> list[str]:
    """List the banned phrases and GPTZero-style patterns still present in the text."""
    low = text.lower()
    found = [f'"{t}"' for t in AI_TELLS if t in low]
    for name, pattern, min_hits in PATTERN_CHECKS:
        hits = [m.group(0).strip() for m in re.finditer(pattern, text, re.I)]
        if len(hits) >= min_hits:
            found.append(f'{name} ("{hits[0]}")')
    if "—" in text:
        found.append("em dash")
    return found


_STOP = set("i me my the a an and or but to of in on for with at by from is am are was be it this that "
             "like love have has please mention also about".split())


def missing_notes(text: str, notes: str) -> list[str]:
    """Return the candidate's notes (one per line or semicolon) whose key words aren't in the text."""
    low = text.lower()
    missing = []
    for note in filter(None, (n.strip() for n in re.split(r"[\n;]", notes))):
        words = [w for w in re.findall(r"[a-z0-9']+", note.lower()) if w not in _STOP and len(w) > 2]
        # a word counts if it, or its stem without a trailing s, appears ("dogs" matches "dog")
        if words and not any(w in low or w.rstrip("s") in low for w in words):
            missing.append(note)
    return missing


def _strip_meta(text: str) -> str:
    """Drop any note to the candidate that the model appended after the letter."""
    return re.split(r"\n\s*(?:\(?note|p\.s\. to (?:you|the candidate)|i left out)\b", text, maxsplit=1, flags=re.I)[0].strip()


def humanize(letter: str, voice_sample: str = "", candidate_notes: str = "") -> tuple[str, list[str]]:
    """Rewrite the letter to sound human. With a voice_sample (the candidate's own writing),
    the rewrite imitates that voice instead of a generic one. Anything in candidate_notes
    must survive the rewrite."""
    system = HUMANIZE_SYSTEM.format(tells=", ".join(f'"{t}"' for t in AI_TELLS))
    if candidate_notes.strip():
        system += ("\n\nThe candidate asked for these to be in the letter; keep each one, even if it is "
                   f"personal:\n<candidate_notes>\n{candidate_notes.strip()}\n</candidate_notes>")
    letter = _strip_meta(letter)
    sample = voice_sample.strip()[:8000]
    voice_note = (f"\n\nKeep the voice of this writing sample:\n<writing_sample>\n{sample}\n</writing_sample>"
                  if sample else "")

    # Low effort gives a looser rewrite; imitating a sample needs a little more care.
    effort = "medium" if sample else "low"
    first = VOICE_PROMPT.format(sample=sample, letter=letter) if sample else letter
    def check(text):
        return find_ai_patterns(text) + [f'Missing the candidate\'s note "{n}": add it in one natural line'
                                         for n in missing_notes(text, candidate_notes)]

    out = _strip_meta(_call(system, first, effort=effort, max_tokens=8000))
    remaining = check(out)
    if remaining:  # one targeted repair pass on whatever the check still finds
        flags = "\n".join(f"- {r}" for r in remaining)
        out = _strip_meta(_call(system, REPAIR_PROMPT.format(letter=out, flags=flags) + voice_note,
                                effort=effort, max_tokens=8000))
        remaining = check(out)
    return out, remaining