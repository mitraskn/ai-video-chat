# Tests for the real send_email() function, using a FAKE smtplib.SMTP class,
# so no network connection is made and no real email is sent.
import pytest

from app.services import email as email_service

# conftest.py replaces email_service.send_email with a fake in every test.
# This import runs BEFORE that, so it keeps a reference to the real function.
from app.services.email import send_email as real_send_email


class FakeSMTP:
    """Pretends to be smtplib.SMTP and remembers what it was asked to do."""

    instances = []

    def __init__(self, host, port, timeout):
        self.host, self.port, self.timeout = host, port, timeout
        self.sent = []
        FakeSMTP.instances.append(self)

    # "with smtplib.SMTP(...) as smtp:" needs these two methods
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send_message(self, message):
        self.sent.append(message)


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_HOST", "mail.test")
    monkeypatch.setenv("SMTP_PORT", "1025")
    monkeypatch.setenv("MAIL_FROM", "noreply@app.test")
    return FakeSMTP


def test_send_email_uses_settings(fake_smtp):
    real_send_email("alice@example.com", "Hello", "Body text")

    smtp = fake_smtp.instances[0]
    assert (smtp.host, smtp.port, smtp.timeout) == ("mail.test", 1025, 10)
    message = smtp.sent[0]
    assert message["From"] == "noreply@app.test"
    assert message["To"] == "alice@example.com"
    assert message["Subject"] == "Hello"
    assert message.get_content().strip() == "Body text"


def test_send_email_missing_setting(fake_smtp, monkeypatch):
    monkeypatch.delenv("SMTP_HOST")

    with pytest.raises(RuntimeError, match="SMTP_HOST is not set"):
        real_send_email("alice@example.com", "Hello", "Body text")
