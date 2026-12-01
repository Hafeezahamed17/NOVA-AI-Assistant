import pytest

import config


def test_default_model_is_gemini_35_flash_lite():
    assert config.DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_validate_config_requires_api_key(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")

    with pytest.raises(ValueError, match="GEMINI_API_KEY is missing"):
        config.validate_config()


def test_validate_config_accepts_configured_key_and_model(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "test-model")

    config.validate_config()
