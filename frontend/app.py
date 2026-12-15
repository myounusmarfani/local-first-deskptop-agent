import os

import httpx
import streamlit as st


API_URL = os.getenv("ASSISTANT_API_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="Personal Assistant",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    """
    <style>
    [data-testid="stSidebar"] {
        border-right: 1px solid rgba(128, 128, 128, 0.2);
    }
    [data-testid="stMainBlockContainer"] {
        max-width: 900px;
        padding-top: 2rem;
        padding-bottom: 7rem;
    }
    [data-testid="stChatMessage"] {
        border-radius: 14px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.65rem;
    }
    [data-testid="stChatInput"] {
        max-width: 900px;
        margin-left: auto;
        margin-right: auto;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def api_request(method: str, path: str, **kwargs: object) -> object:
    response = httpx.request(method, f"{API_URL}{path}", timeout=120, **kwargs)
    response.raise_for_status()
    return response.json()


def describe_api_error(error: httpx.HTTPError) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        try:
            payload = error.response.json()
        except ValueError:
            payload = None
        detail = payload.get("detail") if isinstance(payload, dict) else None
        if isinstance(detail, str):
            return detail
    return str(error)


try:
    sessions = api_request("GET", "/sessions")
except httpx.HTTPError as error:
    st.error(
        f"Cannot connect to the assistant backend at {API_URL}: "
        f"{describe_api_error(error)}"
    )
    st.stop()

session_items = {item["id"]: item["title"] for item in sessions}
session_ids = list(session_items)

with st.sidebar:
    st.markdown("### ✦ Personal Assistant")
    st.caption("Your conversations")
    if st.button("＋  New chat", use_container_width=True, type="primary"):
        try:
            created = api_request(
                "POST",
                "/sessions",
                json={"title": "New chat"},
            )
            st.session_state["session_id"] = created["id"]
            st.session_state["session_selector"] = created["id"]
            st.rerun()
        except httpx.HTTPError as error:
            st.error(f"Could not create a chat: {describe_api_error(error)}")

    selected_session = st.session_state.get("session_selector")
    if selected_session not in session_items:
        selected_session = st.session_state.get("session_id")
    if selected_session not in session_items:
        selected_session = session_ids[-1] if session_ids else None

    if session_ids:
        st.session_state["session_selector"] = selected_session
        selected_session = st.selectbox(
            "Recent chats",
            options=session_ids,
            format_func=lambda session_id: session_items[session_id],
            key="session_selector",
            label_visibility="collapsed",
        )
        st.session_state["session_id"] = selected_session
    else:
        st.session_state.pop("session_id", None)
        st.caption("Start a new chat to begin.")

st.markdown("## Personal Assistant")
st.caption("A thoughtful space for your questions and ideas.")

session_id = st.session_state.get("session_id")
if not session_id:
    st.markdown("### What can I help you with?")
    st.info("Select **＋ New chat** in the sidebar to start a conversation.")
    st.stop()

try:
    history = api_request("GET", f"/sessions/{session_id}/messages")
except httpx.HTTPError as error:
    st.error(f"Could not load chat history: {describe_api_error(error)}")
    st.stop()

if not history:
    st.markdown("### What can I help you with?")
    st.caption("Your conversation will appear here as you chat.")
else:
    for item in history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])

prompt = st.chat_input("Message the assistant...")
if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    try:
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                result = api_request(
                    "POST",
                    "/chat",
                    json={"session_id": session_id, "message": prompt},
                )
        st.session_state["session_id"] = result["session_id"]
        st.rerun()
    except httpx.HTTPError as error:
        st.error(f"Chat request failed: {describe_api_error(error)}")
