import os
import shutil
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def resolve_sqlite_path(db_name: str = "database.db") -> str:
    """Resolve writable SQLite database path, copying to /tmp on read-only hosts."""
    if os.path.isabs(db_name):
        return db_name
    local_db = os.path.join(BASE_DIR, db_name)
    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV") or not os.access(BASE_DIR, os.W_OK):
        tmp_db = os.path.join("/tmp", os.path.basename(db_name))
        if not os.path.exists(tmp_db) and os.path.exists(local_db):
            try:
                shutil.copyfile(local_db, tmp_db)
            except Exception:
                return ":memory:"
        return tmp_db
    return local_db


def normalize_database_url(raw_url: str) -> str:
    """Normalize Render/Heroku style postgres:// URLs to postgresql://."""
    if raw_url.startswith("postgres://"):
        return "postgresql://" + raw_url[len("postgres://"):]
    return raw_url


class BaseConfig:
    APP_NAME = "FeedbackAI"
    APP_TITLE = "AI-Powered Smart Feedback and Customer Experience Management System"
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-in-production-feedbackai-key")

    DATABASE_URL = normalize_database_url(os.environ.get("DATABASE_URL", "").strip())
    DATABASE_NAME = os.environ.get("DATABASE_NAME", "database.db").strip() or "database.db"

    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"

    API_ACCESS_KEY = os.environ.get("API_ACCESS_KEY", "").strip()
    ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "*").strip() or "*"

    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "").strip()
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@feedbackai.edu").strip()
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"

    CSRF_ENABLED = True
    RATELIMIT_ENABLED = os.environ.get("RATELIMIT_ENABLED", "true").lower() == "true"
    RATE_LIMIT_CHAT_PER_MIN = int(os.environ.get("RATE_LIMIT_CHAT_PER_MIN", "25"))
    RATE_LIMIT_SUBMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_SUBMIT_PER_MIN", "20"))
    RATE_LIMIT_LOGIN_PER_MIN = int(os.environ.get("RATE_LIMIT_LOGIN_PER_MIN", "12"))

    ORG_NAME = os.environ.get("ORG_NAME", "SPSU Smart Campus").strip()
    ORG_MODE = os.environ.get("ORG_MODE", "college").strip()

    TESTING = False
    DEBUG = False


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "true").lower() == "true"


class TestingConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    CSRF_ENABLED = False
    RATELIMIT_ENABLED = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config(env_name: str | None = None):
    name = (env_name or os.environ.get("FLASK_ENV") or "development").lower()
    return CONFIG_MAP.get(name, DevelopmentConfig)
