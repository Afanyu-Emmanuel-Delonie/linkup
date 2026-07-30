import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from flask import current_app

logger = logging.getLogger(__name__)

_OTP_SUBJECTS = {
    "signup": "Verify your LinkUp account",
    "password_reset": "Reset your LinkUp password",
}

_OTP_EYEBROWS = {
    "signup": "Email verification",
    "password_reset": "Password reset",
}

_OTP_HEADLINES = {
    "signup": "Confirm it's you",
    "password_reset": "Reset your password",
}

_OTP_INTROS = {
    "signup": "Enter this code in LinkUp to verify your email and finish creating your account.",
    "password_reset": "Enter this code in LinkUp to choose a new password for your account.",
}

_OTP_TEXT_BODIES = {
    "signup": "Your LinkUp verification code is {otp}. It expires in {minutes} minutes.",
    "password_reset": "Your LinkUp password reset code is {otp}. It expires in {minutes} minutes.",
}

# Table-based layout with inline styles so it renders consistently across
# email clients (Gmail/Outlook strip <style> blocks in the body and ignore
# flex/grid). The <style> block in <head> is a progressive-enhancement layer
# for clients that do support prefers-color-scheme (Apple Mail, iOS/Gmail
# apps, Outlook 2021+); everything still looks correct without it.
_HTML_TEMPLATE = """\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="color-scheme" content="light dark">
    <meta name="supported-color-schemes" content="light dark">
    <style>
      @media (prefers-color-scheme: dark) {
        .lu-bg { background-color:#12201d !important; }
        .lu-card { background-color:#1b2b27 !important; }
        .lu-band { background-color:#123430 !important; border-bottom-color:#1e3d38 !important; }
        .lu-brand { color:#3fd6c5 !important; }
        .lu-heading { color:#f2efea !important; }
        .lu-muted { color:#9ca39f !important; }
        .lu-rule { border-top-color:#283934 !important; }
        .lu-digit { background-color:rgba(63,214,197,0.14) !important; border-color:#3fd6c5 !important; color:#eafffb !important; }
      }
    </style>
  </head>
  <body class="lu-bg" style="margin:0;padding:0;background-color:#faf8f4;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
    <table role="presentation" width="100%%" cellpadding="0" cellspacing="0" class="lu-bg" style="background-color:#faf8f4;">
      <tr>
        <td align="center" style="padding:40px 16px;">
          <table role="presentation" width="440" cellpadding="0" cellspacing="0" class="lu-card" style="max-width:440px;width:100%%;background-color:#ffffff;border-radius:10px;overflow:hidden;">
            <tr>
              <td class="lu-band" style="background-color:#eef7f5;border-bottom:1px solid #e7e3da;padding:20px 32px;">
                <span class="lu-brand" style="color:#136f66;font-size:15px;font-weight:700;letter-spacing:0.4px;text-transform:uppercase;">LinkUp</span>
              </td>
            </tr>
            <tr>
              <td style="padding:36px 32px 32px;">
                <p class="lu-muted" style="margin:0 0 6px;font-size:12px;font-weight:600;letter-spacing:0.6px;text-transform:uppercase;color:#8a8579;">%(eyebrow)s</p>
                <h1 class="lu-heading" style="margin:0 0 14px;font-size:21px;line-height:1.3;color:#1c1b1a;">%(headline)s</h1>
                <p class="lu-muted" style="margin:0 0 28px;font-size:14px;line-height:1.6;color:#6b675f;">%(intro)s</p>
                <table role="presentation" cellpadding="0" cellspacing="0" align="center" style="margin:0 auto 20px;">
                  <tr>%(digit_cells)s</tr>
                </table>
                <p class="lu-muted" style="margin:0;font-size:13px;color:#8a8579;text-align:center;">Expires in %(minutes)s minutes &middot; one-time use</p>
                <hr class="lu-rule" style="border:none;border-top:1px solid #ece7dd;margin:28px 0 20px;">
                <p class="lu-muted" style="margin:0;font-size:12px;line-height:1.6;color:#a19c8f;">Didn't request this? You can ignore this email &mdash; your account is still safe.</p>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>
"""

_DIGIT_CELL = (
    '<td class="lu-digit" style="width:40px;height:48px;text-align:center;vertical-align:middle;'
    'background-color:#eef7f5;border:1px solid #136f66;border-radius:6px;'
    "font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace;"
    'font-size:22px;font-weight:700;color:#1c1b1a;">%s</td>'
)
_DIGIT_SPACER = '<td style="width:8px;line-height:1px;font-size:0;">&nbsp;</td>'


def _digit_cells(otp: str) -> str:
    return _DIGIT_SPACER.join(_DIGIT_CELL % digit for digit in otp)


def _render_otp_email(purpose: str, otp: str, minutes: int) -> tuple[str, str, str]:
    subject = _OTP_SUBJECTS.get(purpose, "Your LinkUp verification code")
    text_body = _OTP_TEXT_BODIES.get(purpose, "Your LinkUp code is {otp}.").format(otp=otp, minutes=minutes)
    html_body = _HTML_TEMPLATE % {
        "eyebrow": _OTP_EYEBROWS.get(purpose, "Verification code"),
        "headline": _OTP_HEADLINES.get(purpose, "Your verification code"),
        "intro": _OTP_INTROS.get(purpose, "Enter this code in LinkUp to continue."),
        "digit_cells": _digit_cells(otp),
        "minutes": minutes,
    }
    return subject, text_body, html_body


def send_otp_email(to_email: str, otp: str, purpose: str) -> None:
    minutes = max(1, current_app.config['OTP_EXPIRE_SECONDS'] // 60)
    subject, text_body, html_body = _render_otp_email(purpose, otp, minutes)

    smtp_host = current_app.config.get('SMTP_HOST')
    if current_app.debug:
        print(f"[DEV OTP] to={to_email} purpose={purpose} otp={otp} (expires in {minutes}m)")
    if not smtp_host:
        # Non-production fallback so the flow is testable without real SMTP creds.
        logger.warning("SMTP_HOST not configured; logging OTP instead of sending. to=%s purpose=%s otp=%s",
                        to_email, purpose, otp)
        return

    message = MIMEMultipart('alternative')
    message['Subject'] = subject
    message['From'] = current_app.config['SMTP_FROM_EMAIL']
    message['To'] = to_email
    message.attach(MIMEText(text_body, 'plain'))
    message.attach(MIMEText(html_body, 'html'))

    with smtplib.SMTP(smtp_host, current_app.config['SMTP_PORT'], timeout=10) as server:
        if current_app.config.get('SMTP_USE_TLS'):
            server.starttls()
        username = current_app.config.get('SMTP_USERNAME')
        password = current_app.config.get('SMTP_PASSWORD')
        if username and password:
            server.login(username, password)
        server.send_message(message)
