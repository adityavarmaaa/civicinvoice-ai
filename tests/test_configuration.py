from dataclasses import replace

import pytest

from config.settings import Settings


def test_loopback_only(cfg):
    with pytest.raises(ValueError, match="loopback"):
        replace(cfg, ollama_url="https://example.com")
    with pytest.raises(ValueError, match="loopback"):
        replace(cfg, ollama_url="http://localhost@example.com")


def test_environment_overrides(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "7")
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    cfg = Settings()
    assert cfg.max_mb == 7 and cfg.demo_public
    monkeypatch.setenv("MAX_PAGES", "0")
    with pytest.raises(ValueError, match="positive"):
        Settings()
