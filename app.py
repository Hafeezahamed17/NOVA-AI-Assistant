"""Streamlit entry point for NOVA's Gemini chat workspace."""

import logging
from datetime import datetime, timezone

import streamlit as st

from agent.brain import NovaError, answer_question
from config import (
    DATABASE_PATH,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    MAX_MESSAGE_LENGTH,
    validate_config,
)
from database import db_manager


st.set_page_config(page_title="NOVA | Personal AI", page_icon="✦", layout="wide")
logger = logging.getLogger("nova.app")
logger.setLevel(logging.INFO)
db_manager.init_db(DATABASE_PATH)

PALETTES = {
    "Light": {
        "bg": "#f6f7fa",
        "panel": "#ffffff",
        "subtle": "#eef0f5",
        "ink": "#202334",
        "muted": "#697184",
        "line": "#e1e4ec",
        "accent": "#6458cf",
        "accent_ink": "#ffffff",
    },
    "Dark": {
        "bg": "#111319",
        "panel": "#191b23",
        "subtle": "#22252f",
        "ink": "#f2f3f7",
        "muted": "#a3a8b7",
        "line": "#303441",
        "accent": "#9d91ff",
        "accent_ink": "#171522",
    },
}


def apply_theme(theme: str) -> None:
    """Apply NOVA's small light/dark design system around native Streamlit widgets."""
    palette = PALETTES[theme]
    st.markdown(
        f"""
        <style>
        :root {{
          color-scheme: {'dark' if theme == 'Dark' else 'light'};
          --nova-bg: {palette['bg']};
          --nova-panel: {palette['panel']};
          --nova-subtle: {palette['subtle']};
          --nova-ink: {palette['ink']};
          --nova-muted: {palette['muted']};
          --nova-line: {palette['line']};
          --nova-accent: {palette['accent']};
          --nova-accent-ink: {palette['accent_ink']};
        }}
        .stApp {{ background: var(--nova-bg); color: var(--nova-ink); }}
        [data-testid="stHeader"] {{ background: var(--nova-bg); }}
        [data-testid="stSidebar"] {{ background: var(--nova-panel); border-right: 1px solid var(--nova-line); }}
        [data-testid="stMainBlockContainer"] {{ max-width: 1120px; padding: 2rem 2rem 7rem; }}
        h1, h2, h3, h4, p, label {{ color: var(--nova-ink); }}
        [data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] {{ color: var(--nova-muted); }}
        [data-testid="stChatMessage"] {{
          background: var(--nova-panel); border: 1px solid var(--nova-line);
          border-radius: 18px; padding: 1rem 1.2rem; margin: .75rem 0;
        }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
          background: var(--nova-panel); border-color: var(--nova-line); border-radius: 16px;
        }}
        [data-testid="stChatInput"] textarea {{ color: var(--nova-ink); caret-color: var(--nova-accent); }}
        [data-testid="stChatInput"] textarea {{ background: var(--nova-panel); border-color: var(--nova-line); }}
        [data-testid="stChatInput"] textarea:focus {{ border-color: var(--nova-accent); }}
        input, textarea {{ color: var(--nova-ink); background: var(--nova-panel); border-color: var(--nova-line); }}
        .stButton > button, [data-testid="stFormSubmitButton"] button {{
          border-radius: 12px; min-height: 2.65rem; color: var(--nova-ink);
          background: var(--nova-subtle); border-color: var(--nova-line);
          transition: border-color .15s ease, background .15s ease;
        }}
        .stButton > button:hover {{ border-color: var(--nova-accent); }}
        .stButton > button[kind="primary"] {{ background: var(--nova-accent); color: var(--nova-accent-ink); border-color: var(--nova-accent); }}
        .nova-brand {{ font-size: 1.2rem; font-weight: 750; letter-spacing: -.03em; color: var(--nova-ink); }}
        .nova-mark {{ color: var(--nova-accent); font-size: 1.35rem; margin-right: .35rem; }}
        .nova-eyebrow {{ color: var(--nova-accent); font-size: .73rem; font-weight: 750; letter-spacing: .14em; text-transform: uppercase; }}
        .nova-muted {{ color: var(--nova-muted); }}
        .nova-welcome {{ padding: clamp(1rem, 5vw, 3.25rem) 0 1.5rem; max-width: 780px; }}
        .nova-welcome h1 {{ font-size: clamp(2.2rem, 5vw, 3.25rem); letter-spacing: -.055em; margin: .55rem 0; }}
        .nova-welcome p {{ font-size: 1.05rem; line-height: 1.7; color: var(--nova-muted); }}
        .nova-section-title {{ font-size: .8rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--nova-muted); }}
        @media (max-width: 700px) {{
          [data-testid="stMainBlockContainer"] {{ padding: 1.2rem 1rem 6rem; }}
          [data-testid="stChatMessage"] {{ padding: .85rem; border-radius: 14px; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_sources(sources: list[dict[str, str]]) -> None:
    """Render unique source links without exposing raw tool objects."""
    unique_sources = {item["url"]: item for item in sources if item.get("url")}
    if not unique_sources:
        return
    with st.expander(f"Sources · {len(unique_sources)}"):
        for source in unique_sources.values():
            title = source.get("title") or source["url"]
            st.markdown(f"[{title}]({source['url']})")
            if source.get("snippet"):
                st.caption(source["snippet"])


def _conversation_group(conversation: dict[str, str]) -> str:
    try:
        updated = datetime.fromisoformat(conversation["updated_at"])
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc).date() - updated.date()).days
    except (KeyError, ValueError):
        return "Earlier"
    if age <= 0:
        return "Today"
    if age == 1:
        return "Yesterday"
    if age < 7:
        return "Previous 7 days"
    return "Earlier"


def _ensure_active_conversation() -> tuple[list[dict[str, str]], str]:
    conversations = db_manager.list_conversations(DATABASE_PATH)
    ids = {item["id"] for item in conversations}
    current_id = st.session_state.get("conversation_id")
    if current_id not in ids:
        current_id = conversations[0]["id"] if conversations else None
        if current_id is None:
            current_id = db_manager.create_conversation(DATABASE_PATH)
        st.session_state.conversation_id = current_id
    return conversations, current_id


if "nova_theme" not in st.session_state:
    st.session_state.nova_theme = "Light"
apply_theme(st.session_state.nova_theme)
conversations, current_id = _ensure_active_conversation()
st.session_state.setdefault("nova_errors", {})

with st.sidebar:
    st.markdown('<div class="nova-brand"><span class="nova-mark">✦</span>NOVA</div>', unsafe_allow_html=True)
    st.caption("PERSONAL AI WORKSPACE")

    if st.button("＋   New chat", type="primary", use_container_width=True, key="nova_new_chat"):
        active = db_manager.get_conversation(current_id, DATABASE_PATH)
        if active and active["title"] == "New chat" and not db_manager.get_messages(current_id, DATABASE_PATH):
            st.session_state.conversation_id = current_id
        else:
            st.session_state.conversation_id = db_manager.create_conversation(DATABASE_PATH)
        st.rerun()

    history_query = st.text_input(
        "Search conversations",
        placeholder="Find a conversation…",
        label_visibility="collapsed",
        key="nova_history_search",
    ).strip().casefold()
    st.markdown('<div class="nova-section-title">Your conversations</div>', unsafe_allow_html=True)

    filtered = [
        item for item in conversations
        if (not history_query or history_query in item["title"].casefold())
        and (item["title"] != "New chat" or item["id"] == current_id)
    ]
    groups: dict[str, list[dict[str, str]]] = {key: [] for key in ("Today", "Yesterday", "Previous 7 days", "Earlier")}
    for item in filtered:
        groups[_conversation_group(item)].append(item)
    for group_name, items in groups.items():
        if not items:
            continue
        st.caption(group_name)
        for item in items:
            item_id = item["id"]
            name = item["title"].strip() or "New chat"
            row = st.columns([0.84, 0.16], vertical_alignment="center")
            with row[0]:
                if st.button(
                    name if len(name) <= 30 else name[:27] + "…",
                    key=f"select_{item_id}",
                    type="primary" if item_id == current_id else "secondary",
                    use_container_width=True,
                    help=name,
                ):
                    st.session_state.conversation_id = item_id
                    st.rerun()
            with row[1]:
                with st.popover("···", help="Conversation actions"):
                    with st.form(f"rename_form_{item_id}"):
                        rename_key = f"rename_{item_id}_{len(name)}_{name[:8]}"
                        new_name = st.text_input("Rename conversation", value=name, key=rename_key, max_chars=80)
                        if st.form_submit_button("Save name", use_container_width=True):
                            try:
                                db_manager.rename_conversation(item_id, new_name, DATABASE_PATH)
                            except ValueError as exc:
                                st.error(str(exc))
                            else:
                                st.rerun()
                    confirmed = st.checkbox("Confirm deletion", key=f"delete_confirm_{item_id}")
                    if st.button("Delete conversation", key=f"delete_{item_id}", disabled=not confirmed, use_container_width=True):
                        db_manager.delete_conversation(item_id, DATABASE_PATH)
                        st.session_state.nova_errors.pop(item_id, None)
                        remaining = db_manager.list_conversations(DATABASE_PATH)
                        if item_id == current_id:
                            st.session_state.conversation_id = remaining[0]["id"] if remaining else db_manager.create_conversation(DATABASE_PATH)
                        st.rerun()

    with st.expander("Settings", expanded=False):
        st.radio("Appearance", ["Light", "Dark"], key="nova_theme", horizontal=True)
        st.caption("Gemini connection")
        st.write("Key configured" if GEMINI_API_KEY else "Key not configured")
        st.caption(f"Model · `{GEMINI_MODEL}`")
        clear_confirm = st.checkbox(
            "Confirm clearing this conversation",
            key=f"clear_confirm_{current_id}",
        )
        if st.button("Clear conversation", key="clear_current", disabled=not clear_confirm, use_container_width=True):
            db_manager.clear_conversation(current_id, DATABASE_PATH)
            st.session_state.nova_errors.pop(current_id, None)
            st.rerun()
    with st.expander("About NOVA", expanded=False):
        st.write("A personal AI assistant for learning, research, calculations, and ideas.")
        st.caption("NOVA uses Gemini, a safe calculator, web search, and local SQLite conversation storage.")

conversation = db_manager.get_conversation(current_id, DATABASE_PATH)
conversation_title = conversation["title"] if conversation else "New chat"
messages = db_manager.get_messages(current_id, DATABASE_PATH)

header_left, header_right = st.columns([0.75, 0.25], vertical_alignment="center")
with header_left:
    st.markdown('<div class="nova-eyebrow">Personal AI workspace</div>', unsafe_allow_html=True)
    st.markdown(f"### {conversation_title if messages else 'A little space to think'}")
with header_right:
    st.caption(f"✦  Gemini · {GEMINI_MODEL}")

restored = st.session_state.pop("nova_restore_composer", None)
if restored is not None:
    st.session_state["nova_chat_input"] = restored
chat_question = st.chat_input(
    "Message NOVA…",
    key="nova_chat_input",
    max_chars=MAX_MESSAGE_LENGTH,
)
regenerate_clicked = False
suggested_prompt = None

if not messages:
    st.markdown(
        '<div class="nova-welcome"><div class="nova-eyebrow">Your assistant, ready when you are</div>'
        '<h1>Hello, I’m NOVA.</h1><p>Your personal AI assistant. What would you like to explore today?</p></div>',
        unsafe_allow_html=True,
    )
    prompts = [
        ("Learn something", "Explain a complex topic simply.", "Explain quantum computing using a simple everyday analogy."),
        ("Research", "Find and summarize information.", "Research the latest developments in renewable energy."),
        ("Calculate", "Solve calculations and numerical problems.", "What is 25 × 16?"),
        ("Explore ideas", "Brainstorm business and project ideas.", "Brainstorm three useful AI project ideas for students."),
    ]
    prompt_columns = st.columns(2, gap="medium")
    for index, (title, description, prompt) in enumerate(prompts):
        with prompt_columns[index % 2]:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(description)
                if st.button("Try this prompt  ↗", key=f"suggest_{index}", use_container_width=True):
                    suggested_prompt = prompt
else:
    for index, message in enumerate(messages):
        role = message["role"]
        with st.chat_message(role, avatar=role):
            st.markdown(message["content"])
            if role == "assistant":
                if message.get("sources"):
                    show_sources(message["sources"])
                if index == len(messages) - 1 and not chat_question:
                    previous_user = next(
                        (entry for entry in reversed(messages[:index]) if entry["role"] == "user"),
                        None,
                    )
                    if previous_user and st.button(
                        "Regenerate response", key=f"regenerate_action_{current_id}"
                    ):
                        regenerate_clicked = True
        error = st.session_state.nova_errors.get(current_id)
        if role == "user" and index == len(messages) - 1 and error and error.get("question") == message["content"]:
            with st.chat_message("assistant", avatar="assistant"):
                st.error(error["message"])
                if st.button("Restore message in composer", key=f"restore_error_{current_id}"):
                    st.session_state.nova_restore_composer = message["content"]
                    st.rerun()

question = suggested_prompt or (chat_question.strip() if chat_question else None)
regenerate = regenerate_clicked

if regenerate:
    latest_user_index = next(
        (i for i in range(len(messages) - 1, -1, -1) if messages[i]["role"] == "user"),
        None,
    )
    if latest_user_index is not None and messages[-1]["role"] == "assistant":
        question = messages[latest_user_index]["content"]
        history = messages[:latest_user_index]
        is_regeneration = True
    else:
        is_regeneration = False
else:
    is_regeneration = False

if question:
    if len(question) > MAX_MESSAGE_LENGTH:
        st.error(f"Messages are limited to {MAX_MESSAGE_LENGTH:,} characters.")
    else:
        existing_error = st.session_state.nova_errors.get(current_id)
        retry_existing = bool(
            not is_regeneration
            and existing_error
            and existing_error.get("question") == question
            and messages
            and messages[-1]["role"] == "user"
            and messages[-1]["content"] == question
        )
        if not is_regeneration and not retry_existing:
            db_manager.add_message(current_id, "user", question, db_path=DATABASE_PATH)
            with st.chat_message("user", avatar="user"):
                st.markdown(question)
        st.session_state.nova_errors.pop(current_id, None)
        if not is_regeneration and not retry_existing:
            history = messages
        elif retry_existing:
            history = messages

        with st.chat_message("assistant", avatar="assistant"):
            tool_labels = {"calculate": "Calculating…", "search_web": "Searching the web…"}
            try:
                validate_config()
                with st.status("NOVA is thinking…", expanded=False) as activity:
                    def on_tool_start(name: str) -> None:
                        label = tool_labels.get(name, "Using a NOVA tool…")
                        activity.update(label=label, state="running", expanded=True)
                        activity.write(label)

                    answer, tools_used, sources = answer_question(
                        question, history[-10:], on_tool_start=on_tool_start
                    )
                    activity.update(label="NOVA finished", state="complete", expanded=False)
                st.markdown(answer)
                completed_labels = {
                    "calculate": "✓ Calculator used",
                    "search_web": "✓ Web search used",
                }
                for name in dict.fromkeys(tools_used):
                    if name in completed_labels:
                        st.caption(completed_labels[name])
                if sources:
                    show_sources(sources)
                if not regenerate_clicked and st.button(
                    "Regenerate response", key=f"regenerate_action_{current_id}"
                ):
                    regenerate_clicked = True
                if is_regeneration:
                    db_manager.replace_latest_assistant_message(
                        current_id, answer, sources=sources, db_path=DATABASE_PATH
                    )
                else:
                    db_manager.add_message(
                        current_id, "assistant", answer, sources=sources, db_path=DATABASE_PATH
                    )
            except (NovaError, ValueError) as exc:
                logger.warning("NOVA request failed (%s).", type(exc).__name__)
                st.session_state.nova_errors[current_id] = {
                    "question": question,
                    "message": str(exc),
                }
                st.error(str(exc))
                if st.button("Restore message in composer", key=f"restore_error_{current_id}"):
                    st.session_state.nova_restore_composer = question
                    st.rerun()
            except Exception as exc:
                logger.error("Unexpected NOVA request failure (%s).", type(exc).__name__)
                message = "NOVA encountered an unexpected issue. Please try again."
                st.session_state.nova_errors[current_id] = {
                    "question": question,
                    "message": message,
                }
                st.error(message)
