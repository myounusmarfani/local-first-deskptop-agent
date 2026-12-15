from backend.app.memory.store import MemoryStore


def test_messages_and_model_persist_after_store_reopen(tmp_path) -> None:
    database_path = tmp_path / "assistant.sqlite3"
    store = MemoryStore(database_path)
    session = store.create_session()
    store.add_message(session.id, "user", "Remember this conversation")
    store.add_message(session.id, "assistant", "I will.")
    store.set_model("openai/gpt-4.1-mini")

    reopened_store = MemoryStore(database_path)

    assert [message.content for message in reopened_store.get_messages(session.id)] == [
        "Remember this conversation",
        "I will.",
    ]
    assert reopened_store.get_model("default/model") == "openai/gpt-4.1-mini"
    assert reopened_store.get_sessions()[0].id == session.id


def test_session_order_does_not_change_when_a_message_is_added(tmp_path) -> None:
    store = MemoryStore(tmp_path / "assistant.sqlite3")
    first = store.create_session("First chat")
    second = store.create_session("Second chat")
    original_order = [session.id for session in store.get_sessions()]

    store.add_message(first.id, "user", "Continue this conversation")

    assert [session.id for session in store.get_sessions()] == original_order
    assert original_order == [first.id, second.id]


def test_session_title_comes_from_first_user_message_only(tmp_path) -> None:
    store = MemoryStore(tmp_path / "assistant.sqlite3")
    session = store.create_session()

    store.add_message(session.id, "user", "  Help me plan a project  ")
    store.add_message(session.id, "user", "A follow-up question")

    assert store.get_sessions()[0].title == "Help me plan a project"
