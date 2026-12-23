from __future__ import annotations

import importlib
import ssl
import sys

import pytest

MODULE = "services.email_service"


class FakeSMTP:
    """Records what the email service does with a connection."""

    instances: list[FakeSMTP] = []

    def __init__(self, host, port, timeout=None, context=None, fail_starttls=False):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.calls: list[tuple] = []
        self.closed = False
        self.fail_starttls = fail_starttls
        FakeSMTP.instances.append(self)

    def starttls(self, context=None):
        self.calls.append(("starttls", context))
        if self.fail_starttls:
            raise OSError("STARTTLS refused")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        self.calls.append(("send", msg["To"], msg["Subject"]))

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


@pytest.fixture
def load_service(monkeypatch):
    """Import the module afresh with the given SMTP environment (a local .env is ignored).

    The module reads its configuration at import time, so it is imported per test and
    dropped afterwards; smtplib is replaced by FakeSMTP for the duration of the test.
    """

    def _load(**env: str):
        for key in ("SMTP_USER", "SMTP_PASS", "SMTP_PORT", "SMTP_SERVER", "SMTP_FROM"):
            monkeypatch.delenv(key, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
        FakeSMTP.instances = []
        sys.modules.pop(MODULE, None)
        module = importlib.import_module(MODULE)
        monkeypatch.setattr(module.smtplib, "SMTP_SSL", FakeSMTP)
        monkeypatch.setattr(module.smtplib, "SMTP", FakeSMTP)
        return module

    yield _load
    sys.modules.pop(MODULE, None)


def assert_verifying(context):
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname


def test_port_465_uses_implicit_tls_with_verification(load_service):
    service = load_service(SMTP_USER="ats@example.com", SMTP_PASS="app password")
    service.send_email_notification("user@example.com", "Hi", "Body")

    (conn,) = FakeSMTP.instances
    assert (conn.host, conn.port, conn.timeout) == ("smtp.gmail.com", 465, 30)
    assert_verifying(conn.context)
    assert conn.calls == [
        ("login", "ats@example.com", "app password"),
        ("send", "user@example.com", "Hi"),
    ]
    assert conn.closed


def test_port_587_upgrades_with_starttls(load_service):
    service = load_service(SMTP_USER="ats@example.com", SMTP_PASS="pw", SMTP_PORT="587")
    service.send_email_notification("user@example.com", "Hi", "Body")

    (conn,) = FakeSMTP.instances
    assert (conn.port, conn.timeout, conn.context) == (587, 30, None)
    (name, context), *rest = conn.calls
    assert name == "starttls"
    assert_verifying(context)
    assert rest == [("login", "ats@example.com", "pw"), ("send", "user@example.com", "Hi")]


def test_failed_starttls_closes_the_connection(load_service, monkeypatch):
    service = load_service(SMTP_USER="ats@example.com", SMTP_PASS="pw", SMTP_PORT="587")
    monkeypatch.setattr(
        service.smtplib, "SMTP", lambda *a, **kw: FakeSMTP(*a, **kw, fail_starttls=True)
    )
    with pytest.raises(OSError, match="STARTTLS"):
        service.smtp_connection()
    assert FakeSMTP.instances[-1].closed


def test_send_errors_are_reported_not_raised(load_service, monkeypatch, capsys):
    service = load_service(SMTP_USER="ats@example.com", SMTP_PASS="pw", SMTP_PORT="587")
    monkeypatch.setattr(
        service.smtplib, "SMTP", lambda *a, **kw: FakeSMTP(*a, **kw, fail_starttls=True)
    )
    service.send_email_notification("user@example.com", "Hi", "Body")
    assert "Email error to user@example.com: STARTTLS refused" in capsys.readouterr().out


def test_without_credentials_the_platform_runs_and_sends_nothing(load_service, capsys):
    service = load_service(SMTP_USER="ats@example.com")
    service.send_signal_notification("user@example.com", "SPY", "buy", 101.0, "RSI")
    assert FakeSMTP.instances == []
    assert "not set up" in capsys.readouterr().out
