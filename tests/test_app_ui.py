"""Streamlit-level regressions, skipped when Streamlit is not installed."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from agent import brain
from database import db_manager
import config


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def nova_app(monkeypatch, tmp_path):
    database = tmp_path / "nova-ui.sqlite3"
    db_manager.init_db(database)
    monkeypatch.setattr(config, "DATABASE_PATH", str(database))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    app = AppTest.from_file(str(APP_PATH)).run()
    return app, database


def test_welcome_prompts_and_chat_input_render(nova_app):
    app, _ = nova_app

    assert len(app.exception) == 0
    assert len(app.chat_input) == 1
    assert sum(button.label == "Try this prompt  ↗" for button in app.button) == 4


def test_prompt_suggestion_submits_and_persists(nova_app):
    app, database = nova_app
    next(button for button in app.button if button.label == "Try this prompt  ↗").click().run()

    conversation_id = app.session_state["conversation_id"]
    messages = db_manager.get_messages(conversation_id, database)
    assert len(messages) == 1
    assert messages[0]["role"] == "user"
    assert "quantum computing" in messages[0]["content"]
    assert len(app.exception) == 0


def test_error_restore_and_retry_do_not_duplicate_user_message(nova_app):
    app, database = nova_app
    app.chat_input[0].set_value("Retry this question").run()
    conversation_id = app.session_state["conversation_id"]
    assert len(db_manager.get_messages(conversation_id, database)) == 1
    assert app.error

    next(button for button in app.button if button.label == "Restore message in composer").click().run()
    assert len(app.exception) == 0
    app.chat_input[0].set_value("Retry this question").run()
    assert len(db_manager.get_messages(conversation_id, database)) == 1


def test_new_chat_preserves_prior_conversation(nova_app):
    app, database = nova_app
    app.chat_input[0].set_value("Keep this message").run()
    original_id = app.session_state["conversation_id"]

    next(button for button in app.button if button.key == "nova_new_chat").click().run()

    assert app.session_state["conversation_id"] != original_id
    assert db_manager.get_messages(original_id, database)[0]["content"] == "Keep this message"
    assert len(app.exception) == 0


def test_regenerate_replaces_reply_without_adding_another_user_message(
    nova_app, monkeypatch
):
    app, database = nova_app
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    responses = iter(["First mock answer", "Second mock answer"])

    def mock_answer(question, history, on_tool_start=None):
        return next(responses), [], []

    monkeypatch.setattr(brain, "answer_question", mock_answer)
    app.chat_input[0].set_value("Test regeneration").run()
    conversation_id = app.session_state["conversation_id"]
    assert [message["role"] for message in db_manager.get_messages(conversation_id, database)] == [
        "user",
        "assistant",
    ]

    next(button for button in app.button if button.label == "Regenerate response").click().run()
    messages = db_manager.get_messages(conversation_id, database)
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert messages[-1]["content"] == "Second mock answer"
    assert len(app.exception) == 0
