import os
from datetime import timedelta
from dotenv import load_dotenv

# Load environment variables from a root .env file during local development.
load_dotenv()


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def validate_production_env() -> None:
    _required_env("SECRET_KEY")
    _required_env("DATABASE_URL")
    _required_env("SMTP_HOST")
    _required_env("SMTP_USERNAME")
    _required_env("SMTP_PASSWORD")
    _required_env("MESSAGE_ENCRYPTION_KEY")


class Config:
    """Base application security and driver parameters."""
    SECRET_KEY = os.getenv("SECRET_KEY", "")

    # Database configuration
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "")

    # Symmetric key used to encrypt message content at rest (Fernet: 32 url-safe
    # base64-encoded bytes). Generate one with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Kept separate from SECRET_KEY so rotating one doesn't invalidate the other.
    MESSAGE_ENCRYPTION_KEY = os.getenv("MESSAGE_ENCRYPTION_KEY", "")

    # Token lifespan rules
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=2)

    # OTP rules (email verification / password reset)
    OTP_EXPIRE_SECONDS = int(os.getenv("OTP_EXPIRE_SECONDS", 600))
    OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", 5))
    OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", 60))

    # Outbound email (SMTP)
    SMTP_HOST = os.getenv("SMTP_HOST")
    SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "no-reply@linkup.app")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    # In production, we force strict SSL policies
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


# Map environment tags to config classes.
config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}
