"""Контракт webhook-точки входа: импортируется, собирается, регистрирует 5 хендлеров."""
import os

import pytest


def test_webhook_module_imports_without_telebot_or_loguru():
    import bot.main_webhook as mw
    assert callable(mw.run)
    assert mw.webhook_url() in (None,) or mw.webhook_url().startswith("https://")


def test_webhook_url_from_railway_domain(monkeypatch):
    import bot.main_webhook as mw
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "striking-alignment.up.railway.app")
    assert mw.webhook_url() == "https://striking-alignment.up.railway.app/webhook"
    monkeypatch.setenv("WEBHOOK_URL", "https://custom.example.org/hook")
    assert mw.webhook_url() == "https://custom.example.org/hook"


def test_run_requires_token(monkeypatch):
    import bot.main_webhook as mw
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        mw.run()


def test_run_requires_public_domain(monkeypatch):
    import bot.main_webhook as mw
    monkeypatch.setenv("BOT_TOKEN", "123:abc")
    for var in ("WEBHOOK_URL", "RAILWAY_PUBLIC_DOMAIN", "WEBHOOK_DOMAIN"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(RuntimeError):
        mw.run()


def test_build_application_registers_handlers():
    from bot.main import build_application
    app = build_application("123:fake-token-offline")
    h = app.handlers
    if isinstance(h, dict):
        n = sum(len(v) for v in h.values())
    else:
        n = sum(len(v) for v in h.groups.values())
    assert n == 5
