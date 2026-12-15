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
