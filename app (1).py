# ---------- Cell 1: Imports and settings ----------
import re

import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

MODEL = "openai/gpt-oss-20b"
MAX_CHARS = 12000  # keeps requests small enough for the free plan


# ---------- Cell 2: Get the transcript from a YouTube link ----------
def get_video_id(link):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})", link)
    return match.group(1) if match else None


def get_transcript(video_id):
    transcripts = list(YouTubeTranscriptApi().list(video_id))
    # Use English captions if present, otherwise the first language available
    chosen = next((t for t in transcripts if t.language_code.startswith("en")), transcripts[0])
    return " ".join(line.text for line in chosen.fetch())


def shorten(text):
    if len(text) <= MAX_CHARS:
        return text
    # Keep the beginning and the end, so the conclusion is not lost
    return text[:8000] + "\n...(middle part skipped)...\n" + text[-4000:]


# ---------- Cell 3: Talk to Groq ----------
def ask_groq(api_key, messages):
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        reasoning_effort="low",
        max_completion_tokens=1500,
    )
    return response.choices[0].message.content


# ---------- Cell 4: Page and API key box ----------
st.set_page_config(page_title="YouTube Video Summarizer")
st.title("YouTube Video Summarizer")

st.sidebar.header("Configuration")
api_key = st.sidebar.text_input("Enter your Groq API key", type="password").strip()
st.sidebar.markdown("[Get a free key](https://console.groq.com/keys)")

# Streamlit reruns the script on every click, so we save data here
if "transcript" not in st.session_state:
    st.session_state.transcript = ""
    st.session_state.summary = ""
    st.session_state.chat = []


# ---------- Cell 5: Input and summary ----------
link = st.text_input("YouTube link")
pasted = st.text_area("Or paste the transcript here")

if st.button("Summarize"):
    # Clear the previous video
    st.session_state.transcript = ""
    st.session_state.summary = ""
    st.session_state.chat = []

    if not api_key:
        st.error("Please enter your Groq API key in the sidebar.")
    elif not pasted.strip() and not get_video_id(link):
        st.error("Please enter a valid YouTube link or paste a transcript.")
    else:
        text = pasted.strip()
        if not text:
            try:
                with st.spinner("Getting transcript..."):
                    text = get_transcript(get_video_id(link))
            except Exception:
                st.error("Could not get the transcript. Please paste it in the box above.")

        if text:
            if len(text) > MAX_CHARS:
                st.warning("Long video: only the beginning and end are used.")
            text = shorten(text)
            prompt = (
                "Summarize this video transcript in simple English. "
                "Use exactly these headings: Overview, Key Points, Conclusion.\n\n" + text
            )
            try:
                with st.spinner("Writing summary..."):
                    st.session_state.summary = ask_groq(api_key, [{"role": "user", "content": prompt}])
                st.session_state.transcript = text
            except Exception as error:
                st.error(f"Groq error: {error}")


# ---------- Cell 6: Show summary and follow-up questions ----------
if st.session_state.summary:
    st.markdown(st.session_state.summary)
    st.divider()
    st.subheader("Ask about the video")

    for message in st.session_state.chat:
        st.chat_message(message["role"]).markdown(message["content"])

    question = st.chat_input("Type your question")
    if question:
        st.chat_message("user").markdown(question)
        system = (
            "Answer using only this video transcript. If the answer is not in it, "
            "say so. Reply in the user's language.\n\n" + st.session_state.transcript
        )
        new_message = {"role": "user", "content": question}
        messages = [{"role": "system", "content": system}] + st.session_state.chat[-4:] + [new_message]
        try:
            with st.spinner("Thinking..."):
                answer = ask_groq(api_key, messages)
            st.chat_message("assistant").markdown(answer)
            st.session_state.chat += [new_message, {"role": "assistant", "content": answer}]
        except Exception as error:
            st.error(f"Groq error: {error} (On the free plan, wait a minute and try again.)")
