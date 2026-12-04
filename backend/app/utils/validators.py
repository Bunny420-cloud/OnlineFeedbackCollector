import html
import re
import secrets
from datetime import datetime, timezone

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def sanitize_text(value: str | None, max_len: int = 2000) -> str:
    """Trim control chars and limit length while preserving readable text."""
    if not value or not isinstance(value, str):
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value).strip()
    return cleaned[:max_len]


def escape_html_text(value: str | None) -> str:
    return html.escape(sanitize_text(value or ""))


def normalize_source(source_val: str | None, default: str = "web") -> str:
    if not source_val or not isinstance(source_val, str):
        return default
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "-", source_val.strip().lower()).strip("-")
    return (cleaned[:40] or default)


def validate_email(email: str | None) -> bool:
    if not email or not isinstance(email, str):
        return False
    return bool(EMAIL_REGEX.match(email.strip()))


def validate_password_strength(password: str | None) -> tuple[bool, str | None]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, None


def validate_feedback_payload(
    name: str | None,
    email: str | None,
    rating,
    comments: str | None,
    is_anonymous: bool = False,
) -> tuple[bool, str | None]:
    clean_name = sanitize_text(name, 120)
    clean_email = sanitize_text(email, 160)
    clean_comments = sanitize_text(comments, 2000)

    if not is_anonymous:
        if not clean_name or len(clean_name) < 2:
            return False, "Name is required and must be at least 2 characters long."
        if not clean_email or not validate_email(clean_email):
            return False, "Please provide a valid email address."
    else:
        if clean_email and not validate_email(clean_email):
            return False, "Please provide a valid email address or leave email blank for anonymous feedback."

    try:
        rating_val = int(rating)
        if rating_val < 1 or rating_val > 5:
            return False, "Rating must be an integer between 1 and 5."
    except (ValueError, TypeError):
        return False, "Rating must be a valid number between 1 and 5."

    if not clean_comments or len(clean_comments) < 5:
        return False, "Comments must be at least 5 characters long."

    return True, None


def generate_reference_id(prefix: str = "FB") -> str:
    year = datetime.now(timezone.utc).strftime("%Y")
    token = secrets.token_hex(3).upper()
    return f"{prefix}-{year}-{token}"
