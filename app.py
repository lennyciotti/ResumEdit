"""Streamlit UI:  streamlit run app.py"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import streamlit as st

import resumeedit as p

# Your writing sample is kept here between runs (git-ignored, never uploaded anywhere but the API call).
VOICE_FILE = Path(__file__).with_name("voice_sample.txt")

st.set_page_config(page_title="Resume Tailor", layout="wide")
st.title("Resume Tailor + Cover Letter")

left, right = st.columns(2)
with left:
    upload = st.file_uploader("Your resume", type=["pdf", "docx", "txt", "md"])
    resume_paste = st.text_area("…or paste it", height=200)
with right:
    jd = st.text_area("Job description", height=260)
    job_url = st.text_input("Job posting URL (optional, helps the hiring-manager lookup)")
notes = st.text_input("Anything the cover letter should mention? (optional)")
do_lookup = st.checkbox("Look up the hiring manager", value=True)

saved_voice = VOICE_FILE.read_text() if VOICE_FILE.exists() else ""
with st.expander("Your writing voice" + (" (saved)" if saved_voice else " (optional)"), expanded=not saved_voice):
    st.caption("Paste 150+ words you wrote yourself, with no AI help: an old cover letter, an email, "
               "a personal statement. The humanizer copies its rhythm and word choices, not its content. "
               "It's saved on this computer for next time.")
    voice_upload = st.file_uploader("Upload a writing sample", type=["pdf", "docx", "txt", "md"], key="voice_file")
    voice = st.text_area("…or paste it", value=saved_voice, height=180, key="voice_text")
    if voice_upload:
        voice = p.extract_text(voice_upload.name, voice_upload.getvalue())
    if voice.strip() != saved_voice.strip():
        VOICE_FILE.write_text(voice.strip())
        saved_voice = voice.strip()
    if saved_voice and len(saved_voice.split()) < 150:
        st.warning(f"The sample is {len(saved_voice.split())} words. 150 or more gives a better match.")

if st.button("Tailor it", type="primary"):
    resume = p.extract_text(upload.name, upload.getvalue()) if upload else resume_paste.strip()
    if not resume or not jd.strip():
        st.error("Add both a resume and a job description.")
        st.stop()

    try:
        with st.status("Working…", expanded=True) as status:
            st.write("Tailoring resume…")
            t = p.tailor_resume(resume, jd)

            manager = p.HiringManager()
            if do_lookup:
                st.write(f"Searching for the hiring manager at {t['company'] or 'the company'}…")
                manager = p.find_hiring_manager(t["company"], t["job_title"], jd, job_url)

            st.write("Drafting cover letter and talking points…")
            args = (t["tailored_resume"], jd, t["company"], t["job_title"], manager, notes)
            with ThreadPoolExecutor(2) as pool:  # independent calls: run side by side
                points_job = pool.submit(p.talking_points, *args)
                draft = p.draft_cover_letter(*args)
                st.write("Humanizing" + (" in your voice…" if saved_voice else "…"))
                letter, tells = p.humanize(draft, saved_voice, notes)
                points = points_job.result()
            points_md = p.points_to_markdown(points, t["company"], t["job_title"])
            status.update(label="Done", state="complete")
    except Exception as e:  # surface API/parse errors in the UI
        st.error(f"{type(e).__name__}: {e}")
        st.stop()

    tab1, tab_pts, tab2, tab3 = st.tabs(["Tailored resume", "Talking points", "Cover letter", "Hiring manager"])
    with tab_pts:
        st.caption("Notes for writing the letter yourself. A letter in your own sentences reads as yours "
                   "to people and to AI detectors; answer the 'ask yourself' questions for the details.")
        st.markdown(points_md)
        st.download_button("Download notes (.md)", points_md, "cover_letter_notes.md")
    with tab1:
        st.markdown(t["tailored_resume"])
        st.download_button("Download resume (.md)", t["tailored_resume"], "tailored_resume.md")
        with st.expander("What changed"):
            for c in t["changes"]:
                st.write(f"**{c['action']}** – {c['detail']}")
        c1, c2 = st.columns(2)
        c1.write("**Matched keywords**"); c1.write(", ".join(t["matched_keywords"]) or "—")
        c2.write("**Gaps (not claimed)**"); c2.write("\n".join(f"- {g}" for g in t["gaps"]) or "—")
    with tab2:
        st.text_area("Final letter", letter, height=420)
        st.download_button("Download letter (.txt)", letter, "cover_letter.txt")
        if tells:
            st.warning("Still contains: " + ", ".join(tells))
        with st.expander("Pre-humanized draft"):
            st.text(draft)
    with tab3:
        if manager.name:
            st.write(f"**{manager.name}** — {manager.title} (confidence: {manager.confidence})")
        else:
            st.write("No hiring manager found. The letter uses a generic greeting.")
        if manager.notes:
            st.caption(manager.notes)
        for s in manager.sources:
            st.write(s)
