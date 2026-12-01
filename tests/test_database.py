import sqlite3

import pytest

from database import db_manager


def test_conversations_store_messages_and_sources(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    first = db_manager.create_conversation(database)
    second = db_manager.create_conversation(database)
    sources = [
        {"title": "Example docs", "url": "https://example.org/docs", "snippet": "Guide"}
    ]

    db_manager.add_message(first, "user", "Explain EC2", db_path=database)
    db_manager.add_message(
        first, "assistant", "EC2 provides virtual servers.", sources=sources, db_path=database
    )
    db_manager.add_message(second, "user", "A different chat", db_path=database)

    messages = db_manager.get_messages(first, database)
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert messages[1]["sources"] == sources
    assert db_manager.get_conversation(first, database)["title"] == "Explain EC2"
    assert len(db_manager.get_messages(second, database)) == 1
    assert db_manager.list_conversations(database)[0]["id"] in {first, second}


def test_clear_conversation_removes_messages_and_resets_title(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    conversation_id = db_manager.create_conversation(database)
    db_manager.add_message(conversation_id, "user", "A question", db_path=database)

    db_manager.clear_conversation(conversation_id, database)

    assert db_manager.get_messages(conversation_id, database) == []
    assert db_manager.get_conversation(conversation_id, database)["title"] == "New chat"


def test_rename_conversation_preserves_messages(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    conversation_id = db_manager.create_conversation(database)
    db_manager.add_message(conversation_id, "user", "A question", db_path=database)

    assert db_manager.rename_conversation(conversation_id, "  Project   planning  ", database)

    assert db_manager.get_conversation(conversation_id, database)["title"] == "Project planning"
    assert db_manager.get_messages(conversation_id, database)[0]["content"] == "A question"
    with pytest.raises(ValueError, match="cannot be empty"):
        db_manager.rename_conversation(conversation_id, "  ", database)


def test_delete_conversation_cascades_only_its_messages(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    deleted_id = db_manager.create_conversation(database)
    kept_id = db_manager.create_conversation(database)
    db_manager.add_message(deleted_id, "user", "Remove with this chat", db_path=database)
    db_manager.add_message(kept_id, "user", "Keep this chat", db_path=database)

    assert db_manager.delete_conversation(deleted_id, database)

    assert db_manager.get_conversation(deleted_id, database) is None
    assert db_manager.get_messages(deleted_id, database) == []
    assert db_manager.get_messages(kept_id, database)[0]["content"] == "Keep this chat"
    assert not db_manager.delete_conversation(deleted_id, database)


def test_regenerate_replaces_only_latest_assistant_reply(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    conversation_id = db_manager.create_conversation(database)
    db_manager.add_message(conversation_id, "user", "Explain NOVA", db_path=database)
    db_manager.add_message(conversation_id, "assistant", "First answer", db_path=database)
    db_manager.add_message(conversation_id, "user", "Summarize it", db_path=database)
    db_manager.add_message(conversation_id, "assistant", "Old summary", db_path=database)

    assert db_manager.replace_latest_assistant_message(
        conversation_id, "New summary", db_path=database
    )

    messages = db_manager.get_messages(conversation_id, database)
    assert [message["content"] for message in messages] == [
        "Explain NOVA",
        "First answer",
        "Summarize it",
        "New summary",
    ]


def test_add_message_rejects_invalid_role_and_missing_conversation(tmp_path):
    database = tmp_path / "nova-test.sqlite3"
    db_manager.init_db(database)
    conversation_id = db_manager.create_conversation(database)

    with pytest.raises(ValueError, match="role"):
        db_manager.add_message(conversation_id, "system", "Not allowed", db_path=database)
    with pytest.raises(sqlite3.IntegrityError):
        db_manager.add_message("missing", "user", "No conversation", db_path=database)
