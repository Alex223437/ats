from __future__ import annotations

import importlib

import pytest

import settings as settings_module

ENV_KEYS = ("SECRET_KEY", "CORS_ORIGINS", "COOKIE_SECURE", "COOKIE_SAMESITE", "COOKIE_PATH")
STRONG_KEY = "k" * 48


@pytest.fixture
def load_settings(monkeypatch):
    """Reload settings.py with the given environment (a local .env is ignored)."""

    def _load(**env: str):
        for key in ENV_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
        return importlib.reload(settings_module)

    yield _load
    monkeypatch.undo()
    importlib.reload(settings_module)


def test_strong_secret_key_is_accepted(load_settings):
    assert load_settings(SECRET_KEY=STRONG_KEY).require_secret_key() == STRONG_KEY


@pytest.mark.parametrize(
    ("key", "message"),
    [
        (None, "not set"),
        ("supersecretkey", "too weak"),  # the key used by the original deployment
        ("short-key", "too weak"),
    ],
)
def test_missing_or_weak_secret_key_is_refused(load_settings, key, message):
    settings = load_settings(**({"SECRET_KEY": key} if key else {}))
    with pytest.raises(RuntimeError, match=message):
        settings.require_secret_key()


def test_cors_defaults_to_the_vite_dev_server(load_settings):
    assert "http://localhost:5173" in load_settings().CORS_ORIGINS


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", []),
        ("https://a.example, https://b.example ,", ["https://a.example", "https://b.example"]),
    ],
)
def test_cors_origins_from_environment(load_settings, value, expected):
    origins = load_settings(CORS_ORIGINS=value).CORS_ORIGINS
    assert origins == expected


def test_cookie_defaults_suit_a_same_site_deployment(load_settings):
    settings = load_settings(SECRET_KEY=STRONG_KEY)
    assert settings.auth_cookie_options() == {
        "httponly": True,
        "secure": True,
        "samesite": "lax",
        "path": "/",
    }
    settings.validate_settings()


def test_cookie_can_be_limited_to_the_application_path(load_settings):
    settings = load_settings(SECRET_KEY=STRONG_KEY, COOKIE_PATH="/ats/")
    settings.validate_settings()
    assert settings.auth_cookie_options()["path"] == "/ats/"


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"COOKIE_SAMESITE": "sometimes"}, "must be one of"),
        ({"COOKIE_SAMESITE": "none", "COOKIE_SECURE": "false"}, "requires COOKIE_SECURE"),
        ({"COOKIE_PATH": "ats"}, "must start with"),
    ],
)
def test_invalid_cookie_settings_are_refused(load_settings, env, message):
    settings = load_settings(SECRET_KEY=STRONG_KEY, **env)
    with pytest.raises(RuntimeError, match=message):
        settings.validate_settings()


def test_cross_site_cookie_is_allowed_when_secure(load_settings):
    settings = load_settings(SECRET_KEY=STRONG_KEY, COOKIE_SAMESITE="None")
    settings.validate_settings()
    assert settings.auth_cookie_options()["samesite"] == "none"
