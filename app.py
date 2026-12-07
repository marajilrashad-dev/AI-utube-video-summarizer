import os
import re

import streamlit as st
from groq import Groq
from youtube_transcript_api import (
    NoTranscriptFound,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
)

MODEL = "openai/gpt-oss-120b"  # if Groq retires it, check console.groq.com/docs/models
MAX_CHARS = 15000  # keeps the transcript small enough for the free Groq limits

st.set_page_config(page_title="YouTube Video Summarizer", page_icon="🎬")
st.title("🎬 YouTube Video Summarizer")

# ---------- Sidebar: Configuration ----------
st.sidebar.header("Configuration")
api_key = st.sidebar.text_input("Enter your Groq API key", type="password")
st.sidebar.caption("Get a free key at console.groq.com")

# ---------- Memory for the app ----------
if "transcript" not in st.session_state:
    st.session_state.transcript = ""
if "summary" not in st.session_state:
    st.session_state.summary = ""
if "chat" not in st.session_state:
    st.session_state.chat = []


# ---------- Helper functions ----------
def get_video_id(url):
    """Pull the 11-character video ID out of a YouTube link."""
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return match.group(1) if match else None


def get_proxy_url():
    """Optional proxy (set PROXY_URL in Streamlit secrets) to avoid YouTube IP blocks."""
    try:
        return st.secrets["PROXY_URL"]
    except Exception:
        return os.environ.get("PROXY_URL")


def get_transcript(video_id):
    """Fetch the video's text. Works with old and new versions of the library."""
    try:
        proxy_url = get_proxy_url()
        if proxy_url:
            from youtube_transcript_api.proxies import GenericProxyConfig

            api = YouTubeTranscriptApi(
                proxy_config=GenericProxyConfig(http_url=proxy_url, https_url=proxy_url)
            )
        else:
            api = YouTubeTranscriptApi()
        data = api.fetch(video_id)
        return " ".join(item.text for item in data)
    except AttributeError:
        data = YouTubeTranscriptApi.get_transcript(video_id)
        return " ".join(item["text"] for item in data)


def ask_groq(client, messages):
    """Send messages to Groq and return the answer text."""
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.3,
    )
    return response.choices[0].message.content


# ---------- Input ----------
video_url = st.text_input("Paste a YouTube link")

if st.button("Summarize"):
    if not api_key:
        st.error("Please enter your Groq API key in the sidebar.")
    elif not video_url.strip():
        st.error("Please paste a YouTube link.")
    else:
        try:
            with st.spinner("Working on it..."):
                video_id = get_video_id(video_url)
                if not video_id:
                    st.error("That does not look like a valid YouTube link.")
                    st.stop()

                transcript = get_transcript(video_id)[:MAX_CHARS]
                client = Groq(api_key=api_key)

                prompt = (
                    "Summarize the video transcript below in exactly this format:\n\n"
                    "## Overview\n(2-3 sentences)\n\n"
                    "## Key Points\n(5-7 bullet points)\n\n"
                    "## Conclusion\n(2-3 sentences)\n\n"
                    f"Transcript:\n{transcript}"
                )
                summary = ask_groq(client, [{"role": "user", "content": prompt}])

            st.session_state.transcript = transcript
            st.session_state.summary = summary
            st.session_state.chat = []
        except (TranscriptsDisabled, NoTranscriptFound):
            st.error(
                "This video has no subtitles (captions), so I cannot read it. "
                "Please try a video that shows the CC button in the YouTube player."
            )
        except Exception as e:
            st.error(f"Something went wrong: {e}")

# ---------- Show the summary ----------
if st.session_state.summary:
    st.markdown(st.session_state.summary)
    st.divider()
    st.subheader("Ask follow-up questions")

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    question = st.chat_input("Ask something about the video")
    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.write(question)

        messages = [
            {
                "role": "system",
                "content": (
                    "Answer questions using only this video transcript. "
                    "If the answer is not in it, say so.\n\n"
                    f"Transcript:\n{st.session_state.transcript}"
                ),
            }
        ] + st.session_state.chat

        try:
            with st.spinner("Thinking..."):
                answer = ask_groq(Groq(api_key=api_key), messages)
        except Exception as e:
            answer = f"Something went wrong: {e}"

        st.session_state.chat.append({"role": "assistant", "content": answer})
        with st.chat_message("assistant"):
            st.write(answer)
