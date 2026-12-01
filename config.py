"""Application configuration loaded from environment variables."""

import os

from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
DATABASE_PATH = os.getenv("NOVA_DATABASE_PATH", "nova.sqlite3").strip()
MAX_MESSAGE_LENGTH = 4_000


def validate_config() -> None:
    """Fail with a clear message when required configuration is missing."""
    if not GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY is missing. Add it to a local .env file; "
            "see .env.example."
        )
    if not GEMINI_MODEL:
        raise ValueError("GEMINI_MODEL cannot be empty.")
