import os

import httpx
import streamlit as st


API_URL = os.getenv("ASSISTANT_API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Personal Assistant", page_icon="💬")
st.title("Personal Assistant")


def api_request(method: str, path: str, **kwargs: object) -> object:
    response = httpx.request(method, f"{API_URL}{path}", timeout=10, **kwargs)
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
    settings = api_request("GET", "/settings/model")
    sessions = api_request("GET", "/sessions")
except httpx.HTTPError as error:
    st.error(
        f"Cannot connect to the assistant backend at {API_URL}: "
        f"{describe_api_error(error)}"
    )
    st.stop()

with st.sidebar:
    st.subheader("Session")
    session_items = {item["id"]: item["title"] for item in sessions}
    if st.button("New chat", use_container_width=True):
        created = api_request("POST", "/sessions", json={"title": "New chat"})
        st.session_state.session_id = created["id"]
        st.rerun()

    selected_session = st.selectbox(
        "Current chat",
        options=list(session_items),
        format_func=lambda session_id: session_items[session_id],
        index=(
            list(session_items).index(st.session_state.session_id)
            if st.session_state.get("session_id") in session_items
            else 0
        ) if session_items else None,
        disabled=not session_items,
    )
    if selected_session:
        st.session_state.session_id = selected_session

    st.subheader("Model settings")
    with st.form("model_settings"):
        model_name = st.text_input("OpenRouter model", value=settings["model"])
        api_key = st.text_input(
            "OpenRouter API key (optional)",
            type="password",
            help="Used for this backend process only; it is not saved to session memory.",
        )
        save_settings = st.form_submit_button("Apply settings")
    if save_settings:
        payload = {"model": model_name}
        if api_key:
            payload["api_key"] = api_key
        try:
            api_request("PUT", "/settings/model", json=payload)
            st.success("Settings applied. Existing sessions are unchanged.")
            st.rerun()
        except httpx.HTTPError as error:
            st.error(f"Could not update settings: {describe_api_error(error)}")

if not st.session_state.get("session_id"):
    st.info("Create a chat to get started.")
    st.stop()

try:
    history = api_request(
        "GET",
        f"/sessions/{st.session_state.session_id}/messages",
    )
except httpx.HTTPError as error:
    st.error(f"Could not load chat history: {describe_api_error(error)}")
    st.stop()

for item in history:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])

prompt = st.chat_input("Send a message")
if prompt:
    try:
        result = api_request(
            "POST",
            "/chat",
            json={
                "session_id": st.session_state.session_id,
                "message": prompt,
            },
        )
        st.session_state.session_id = result["session_id"]
        st.rerun()
    except httpx.HTTPError as error:
        st.error(f"Chat request failed: {describe_api_error(error)}")
