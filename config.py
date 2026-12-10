"""App configuration. Secrets come from environment variables (or a local .env file), never from git."""
import os

from dotenv import load_dotenv

load_dotenv()  # reads .env if present; .env is git-ignored


def _normalize_db_url(url: str) -> str:
    """Neon gives 'postgresql://...'; SQLAlchemy needs the psycopg 3 driver named explicitly."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


_db_url = _normalize_db_url(os.environ.get("DATABASE_URL") or "sqlite:///matt_dev.db")


class Config:
    SQLALCHEMY_DATABASE_URI = _db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Neon suspends idle compute on the free tier: test connections before use and recycle them.
    SQLALCHEMY_ENGINE_OPTIONS = (
        {} if _db_url.startswith("sqlite") else {"pool_pre_ping": True, "pool_recycle": 300}
    )
    # Signs the login cookie. Anyone who knows it can forge a session, so set a long random
    # value in .env for any shared or deployed database: python -c "import secrets; print(secrets.token_hex(32))"
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-change-me"
    # Login cookie: not readable by JavaScript, not sent on cross-site requests.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Set COOKIE_SECURE=1 when served over HTTPS so the cookie never travels in plain text.
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
