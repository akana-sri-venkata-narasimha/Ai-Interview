"""Settings, read from environment variables or the .env file."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
INSTANCE = BASE / "instance"
INSTANCE.mkdir(exist_ok=True)


def _secret():
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = INSTANCE / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


def _list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


class Config:
    SECRET_KEY = _secret()
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or f"sqlite:///{INSTANCE / 'interviewai.db'}"
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 20}} if not os.getenv("DATABASE_URL") else {}
    UPLOAD_DIR = str(INSTANCE / "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    WTF_CSRF_TIME_LIMIT = None

    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    SEED_DEMO = os.getenv("SEED_DEMO", "1") == "1"

    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-flash-latest"
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "")

    STUN_URLS = _list("STUN_URLS", "stun:stun.l.google.com:19302")
    TURN_URLS = _list("TURN_URLS")
    TURN_USERNAME = os.getenv("TURN_USERNAME", "")
    TURN_PASSWORD = os.getenv("TURN_PASSWORD", "")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    AI_PROVIDER = "none"
    SEED_DEMO = True
