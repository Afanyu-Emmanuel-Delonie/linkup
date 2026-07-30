import logging
import smtplib
from email.mime.text import MIMEText

from flask import current_app

logger = logging.getLogger(__name__)

_OTP_SUBJECTS = {
    "signup": "Verify your LinkUp account",
    "password_reset": "Reset your LinkUp password",
}

_OTP_BODIES = {
    "signup": "Your LinkUp verification code is {otp}. It expires in {minutes} minutes.",
    "password_reset": "Your LinkUp password reset code is {otp}. It expires in {minutes} minutes.",
}


def send_otp_email(to_email: str, otp: str, purpose: str) -> None:
    minutes = max(1, current_app.config['OTP_EXPIRE_SECONDS'] // 60)
    subject = _OTP_SUBJECTS.get(purpose, "Your LinkUp verification code")
    body = _OTP_BODIES.get(purpose, "Your LinkUp code is {otp}.").format(otp=otp, minutes=minutes)

    smtp_host = current_app.config.get('SMTP_HOST')
    if not smtp_host:
        # Non-production fallback so the flow is testable without real SMTP creds.
        logger.warning("SMTP_HOST not configured; logging OTP instead of sending. to=%s purpose=%s otp=%s",
                        to_email, purpose, otp)
        return

    message = MIMEText(body)
    message['Subject'] = subject
    message['From'] = current_app.config['SMTP_FROM_EMAIL']
    message['To'] = to_email

    with smtplib.SMTP(smtp_host, current_app.config['SMTP_PORT'], timeout=10) as server:
        if current_app.config.get('SMTP_USE_TLS'):
            server.starttls()
        username = current_app.config.get('SMTP_USERNAME')
        password = current_app.config.get('SMTP_PASSWORD')
        if username and password:
            server.login(username, password)
        server.send_message(message)
