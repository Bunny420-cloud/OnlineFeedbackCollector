import hmac
import secrets
from functools import wraps
from flask import current_app, flash, g, jsonify, redirect, request, session, url_for

from backend.app.extensions import rate_limiter
from backend.app.repositories import UserRepository


def get_client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or request.remote_addr or "127.0.0.1"


def get_current_user():
    if hasattr(g, "current_user"):
        return g.current_user
    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None
    user = UserRepository.get_by_id(int(user_id))
    if not user or not user.get("is_active"):
        session.clear()
        g.current_user = None
        return None
    g.current_user = user
    return user


def set_authenticated_session(user: dict):
    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["user_role"] = user["role_name"]
    session["admin_logged_in"] = user["role_name"] == "admin"
    session["admin_user"] = user["username"] if user["role_name"] == "admin" else None
    generate_csrf_token()


def generate_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_request():
    if not current_app.config.get("CSRF_ENABLED", True):
        return None
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    # Stateless external API routes use API key / JSON; browser AJAX on internal routes sends X-CSRF-Token
    if request.path.startswith("/api/"):
        return None
    if request.path in ("/submit-feedback", "/login") and request.is_json:
        # Allow JSON AJAX clients while still validating X-CSRF-Token when session exists and header provided
        header_token = request.headers.get("X-CSRF-Token", "")
        if header_token:
            expected = session.get("_csrf_token", "")
            if not expected or not hmac.compare_digest(header_token, expected):
                return jsonify({"success": False, "error": "Invalid CSRF token."}), 403
        return None

    expected = session.get("_csrf_token", "")
    provided = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token", "")
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        if request.is_json:
            return jsonify({"success": False, "error": "CSRF validation failed. Please refresh the page."}), 403
        flash("Security token expired or invalid. Please submit the form again.", "danger")
        return redirect(request.referrer or url_for("public.index"))
    return None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"success": False, "error": "Authentication required."}), 401
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)

    return wrapper


def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"success": False, "error": "Authentication required."}), 401
                flash("Please sign in to access this page.", "warning")
                return redirect(url_for("auth.login"))
            if user.get("role_name") not in roles:
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"success": False, "error": "Forbidden: insufficient role permissions."}), 403
                flash("You do not have permission to access that section.", "danger")
                return redirect(url_for("public.index"))
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def check_rate_limit(scope: str, limit: int, window_seconds: int = 60):
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return True, 0
    return rate_limiter.is_allowed(scope, get_client_ip(), limit, window_seconds=window_seconds)


def is_api_authorized() -> bool:
    configured = (current_app.config.get("API_ACCESS_KEY") or "").strip()
    if not configured:
        return True
    provided = request.headers.get("X-API-Key", "").strip()
    if not provided:
        auth_header = request.headers.get("Authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()
    return bool(provided) and hmac.compare_digest(provided, configured)


def apply_security_and_cors_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    if not request.path.startswith("/static/") and not request.path.startswith("/qr/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    if request.path.startswith("/api/"):
        allowed_raw = (current_app.config.get("ALLOWED_ORIGINS") or "*").strip()
        if not allowed_raw or allowed_raw == "*":
            cors_origin = "*"
        else:
            origin = request.headers.get("Origin", "")
            allowed = [x.strip() for x in allowed_raw.split(",") if x.strip()]
            cors_origin = origin if origin in allowed else (allowed[0] if allowed else "*")
        response.headers["Access-Control-Allow-Origin"] = cors_origin
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-API-Key, X-CSRF-Token"
        response.headers["Access-Control-Max-Age"] = "3600"
    return response
