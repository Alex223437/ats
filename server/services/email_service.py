"""Email alerts. Without SMTP_USER and SMTP_PASS the platform runs and sends none."""

import os
import smtplib
import ssl
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()

SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
# 465: TLS from the first byte; any other port (587): plain connection upgraded with
# STARTTLS, for networks where outgoing 465 is blocked.
SMTP_PORT = int(os.getenv("SMTP_PORT", 465))
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER)
SMTP_TIMEOUT_SECONDS = 30


def smtp_connection() -> smtplib.SMTP:
    """Encrypted connection to the SMTP server; the certificate is verified.

    smtplib alone verifies nothing (its default context skips certificate checks), and
    without a timeout a blocked port would hang the caller (a request or the scheduler).
    """
    context = ssl.create_default_context()
    if SMTP_PORT == 465:
        return smtplib.SMTP_SSL(
            SMTP_SERVER, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS, context=context
        )
    smtp = smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS)
    try:
        smtp.starttls(context=context)
    except Exception:
        smtp.close()
        raise
    return smtp


def send_email_notification(to: str, subject: str, body: str):
    """Send an email notification."""
    if not (SMTP_USER and SMTP_PASS):
        print(f"Email alerts are not set up (SMTP_USER, SMTP_PASS), not sent: {subject}")
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to
    msg.set_content(body)

    try:
        with smtp_connection() as smtp:
            smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
            print(f"Email sent to {to}: {subject}")
    except Exception as e:
        print(f"Email error to {to}: {e}")


def send_signal_notification(to_email: str, ticker: str, action: str, price: float):
    subject = f"Trading Signal: {action.upper()} {ticker}"
    body = f"""\
A new trading signal has been generated:

Ticker: {ticker}
Action: {action.upper()}
Price: ${price:.2f}

You can review this signal in your trading dashboard.
"""
    send_email_notification(to_email, subject, body)


def send_order_filled_notification(to_email: str, ticker: str, price: float, quantity: int):
    subject = f"Order Filled: {ticker}"
    body = f"""\
Your order has been filled successfully:

Ticker: {ticker}
Quantity: {quantity}
Price: ${price:.2f}

You can review it in your dashboard.
"""
    send_email_notification(to_email, subject, body)


def send_error_notification(to_email: str, error_message: str):
    subject = "❌ Error during trade execution"
    body = f"""\
An error occurred during trading:

{error_message}

Please check your strategies or broker status.
"""
    send_email_notification(to_email, subject, body)
