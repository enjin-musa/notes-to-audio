import asyncio
import io
import string

import edge_tts
import streamlit as st
from docx import Document

STOP_HEADINGS = {"references", "bibliography"}
END_PUNCT = string.punctuation + "…–—“”‘’"
VOICES = {
    "Nigerian English (female)": "en-NG-EzinneNeural",
    "Nigerian English (male)": "en-NG-AbeoNeural",
}


def words(text):
    return len(text.split())


def is_heading(para):
    text = para.text.strip()
    if not text:
        return False
    if para.style.name.startswith("Heading"):
        return True
    if text[-1] in END_PUNCT:
        return False
    runs = [r for r in para.runs if r.text.strip()]
    return bool(runs) and all(r.bold or r.underline for r in runs)


def read_notes(file):
    doc = Document(file)
    all_words = sum(words(p.text) for p in doc.paragraphs)
    sections = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if is_heading(para):
            sections.append({"title": text, "body": []})
        elif sections and text:
            sections[-1]["body"].append(text)
    # skip the title page
    for k, s in enumerate(sections):
        if words(" ".join(s["body"])) >= 20:
            sections = sections[k:]
            break
    # stop at References
    for k, s in enumerate(sections):
        if s["title"].strip().lower() in STOP_HEADINGS:
            sections = sections[:k]
            break
    return sections, all_words, len(doc.tables)


async def make_audio(sections, voice, rate, progress):
    out = io.BytesIO()
    for i, s in enumerate(sections, start=1):
        spoken = s["title"] + ".\n\n" + "\n\n".join(s["body"])
        async for chunk in edge_tts.Communicate(spoken, voice, rate=rate).stream():
            if chunk["type"] == "audio":
                out.write(chunk["data"])
        progress(i, len(sections), s["title"])
    return out.getvalue()


st.set_page_config(page_title="Notes to Audio", page_icon="🎧")
st.title("🎧 Notes to Audio")
st.write(
    "Upload your course notes (.docx). You get one audio lecture that reads "
    "**every word**, with nothing summarised or skipped."
)

file = st.file_uploader("Your notes (.docx)", type=["docx"])
voice_name = st.selectbox("Voice", list(VOICES))
speed = st.slider("Speed", -20, 30, 0, step=5, format="%d%%")

if file:
    sections, all_words, n_tables = read_notes(file)
    if not sections:
        st.error(
            "No headings found. This tool looks for headings that are bold or "
            "underlined (or use Word's Heading styles)."
        )
    else:
        sent = sum(words(s["title"]) + words(" ".join(s["body"])) for s in sections)
        st.success(f"Found {len(sections)} sections, {sent:,} words to read.")
        st.caption(
            f"Words in your file: {all_words:,}. Words that will be read: {sent:,}. "
            "The difference should only be the title page and the references list."
        )
        if n_tables:
            st.warning(
                f"Your file has {n_tables} table(s). Tables are NOT read yet, "
                "so their content will be missing from the audio."
            )
        with st.expander("Check the headings it found"):
            for i, s in enumerate(sections, start=1):
                st.write(f"{i}. {s['title']} ({words(' '.join(s['body']))} words)")

        if st.button("Make audio", type="primary"):
            bar = st.progress(0.0, text="Starting...")

            def progress(i, total, title):
                bar.progress(i / total, text=f"[{i}/{total}] {title}")

            audio = asyncio.run(
                make_audio(sections, VOICES[voice_name], f"{speed:+d}%", progress)
            )
            st.session_state["audio"] = audio

if "audio" in st.session_state:
    st.audio(st.session_state["audio"], format="audio/mp3")
    st.download_button(
        "Download MP3",
        st.session_state["audio"],
        file_name="lecture.mp3",
        mime="audio/mpeg",
    )
    st.caption(f"File size: {len(st.session_state['audio']) / 1_000_000:.1f} MB")
