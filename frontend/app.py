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
    response = httpx.request(method, f"{API_URL}{path}", timeout=300, **kwargs)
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


def render_gmail() -> None:
    st.markdown("## Gmail")
    st.caption(
        "Browse recent messages and filter by Gmail label. Email text is sent to "
        "your configured OpenRouter model to generate summaries."
    )
    try:
        status = api_request("GET", "/gmail/status")
    except httpx.HTTPError as error:
        st.error(f"Could not check Google connection: {describe_api_error(error)}")
        return

    if not status["connected"]:
        st.info("Connect your Google account to read Gmail. Access is read-only.")
        if st.button("Connect Google account", type="primary"):
            try:
                with st.spinner("Complete Google authorization in the browser..."):
                    api_request("POST", "/gmail/connect")
                st.rerun()
            except httpx.HTTPError as error:
                st.error(f"Google connection failed: {describe_api_error(error)}")
        return

    try:
        labels = api_request("GET", "/gmail/labels")
    except httpx.HTTPError as error:
        st.error(f"Could not load Gmail labels: {describe_api_error(error)}")
        return

    label_options = [None] + [label["id"] for label in labels]
    label_names = {label["id"]: label["name"] for label in labels}
    selected_label = st.selectbox(
        "Label",
        options=label_options,
        format_func=lambda label_id: (
            "Inbox (all)" if label_id is None else label_names[label_id]
        ),
    )
    if st.button("Load latest emails", type="primary"):
        params: dict[str, int | str] = {"limit": 10}
        if selected_label is not None:
            params["label"] = selected_label
        try:
            with st.spinner("Fetching and summarizing your emails..."):
                st.session_state["gmail_emails"] = api_request(
                    "GET",
                    "/gmail/messages",
                    params=params,
                )
            st.session_state["gmail_filter"] = selected_label
        except httpx.HTTPError as error:
            st.error(f"Could not load emails: {describe_api_error(error)}")

    emails = st.session_state.get("gmail_emails", [])
    for email in emails:
        with st.container(border=True):
            st.markdown(f"### {email['subject']}")
            st.caption(f"{email['sender']} · {email['received_at']}")
            st.markdown(f"**Main theme:** {email['theme']}")
            st.write(email["summary"])
            with st.expander("Key points"):
                for point in email["key_points"]:
                    st.markdown(f"- {point}")

            body_key = f"gmail_body_{email['message_id']}"
            if st.button("Show full email", key=f"gmail_full_{email['message_id']}"):
                try:
                    detail = api_request(
                        "GET",
                        f"/gmail/messages/{email['message_id']}",
                    )
                    st.session_state[body_key] = detail["body"]
                except httpx.HTTPError as error:
                    st.error(f"Could not load full email: {describe_api_error(error)}")
            if body_key in st.session_state:
                with st.expander("Full email", expanded=True):
                    st.text(st.session_state[body_key])

    if status["connected"] and st.sidebar.button("Disconnect Google"):
        try:
            api_request("POST", "/gmail/disconnect")
            st.session_state.pop("gmail_emails", None)
            st.rerun()
        except httpx.HTTPError as error:
            st.sidebar.error(f"Disconnect failed: {describe_api_error(error)}")


with st.sidebar:
    st.markdown("### ✦ Personal Assistant")
    page = st.radio("Workspace", ["Chat", "Gmail"], label_visibility="collapsed")
    if page == "Chat":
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

        try:
            sessions = api_request("GET", "/sessions")
        except httpx.HTTPError as error:
            st.error(
                "Cannot connect to the assistant backend: "
                f"{describe_api_error(error)}"
            )
            st.stop()

        session_items = {item["id"]: item["title"] for item in sessions}
        session_ids = list(session_items)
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

if page == "Gmail":
    render_gmail()
    st.stop()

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
