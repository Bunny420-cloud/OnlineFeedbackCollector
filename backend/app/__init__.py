import logging
import os
from flask import Flask, jsonify, render_template, request
from jinja2 import ChoiceLoader, FileSystemLoader

from backend.app.config import BASE_DIR, get_config
from backend.app.extensions import db
from backend.app.middleware import (
    apply_security_and_cors_headers,
    generate_csrf_token,
    get_current_user,
    validate_csrf_request,
)
from backend.app.repositories import NotificationRepository, SettingsRepository
from backend.app.routes import admin_bp, api_bp, auth_bp, public_bp, qr_bp, staff_bp
from backend.migrations.runner import run_migrations


def create_app(config_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    templates_dir = os.path.join(BASE_DIR, "templates")
    static_dir = os.path.join(BASE_DIR, "static")

    app = Flask(
        __name__,
        template_folder=templates_dir,
        static_folder=static_dir,
    )
    app.config.from_object(get_config(config_name))
    if config_overrides:
        app.config.update(config_overrides)

    app.jinja_loader = ChoiceLoader([
        FileSystemLoader(templates_dir),
        FileSystemLoader(BASE_DIR),
    ])

    logging.basicConfig(
        level=logging.INFO if not app.debug else logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    db.init_app(app)
    with app.app_context():
        run_migrations(app)

    app.before_request(validate_csrf_request)
    app.after_request(apply_security_and_cors_headers)

    @app.context_processor
    def inject_template_globals():
        user = get_current_user()
        try:
            org_settings = SettingsRepository.get_all()
        except Exception:
            org_settings = {"org_name": app.config.get("ORG_NAME", "SPSU Smart Campus"), "org_mode": "college"}

        unread_count = 0
        if user and user.get("role_name") in ("admin", "staff"):
            try:
                notes = NotificationRepository.list_for_role(user["role_name"], user_id=user["id"], limit=20)
                unread_count = sum(1 for n in notes if not n.get("is_read"))
            except Exception:
                unread_count = 0

        return {
            "current_user": user,
            "csrf_token": generate_csrf_token,
            "org_settings": org_settings,
            "unread_notifications_count": unread_count,
        }

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(qr_bp)
    app.register_blueprint(api_bp)

    @app.errorhandler(403)
    def forbidden(e):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Forbidden"}), 403
        return render_template("layout.html", error_title="403 - Access Denied", error_message="You do not have permission to view this resource."), 403

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Endpoint not found"}), 404
        return render_template("layout.html", error_title="404 - Page Not Found", error_message="The page you requested does not exist."), 404

    @app.errorhandler(500)
    def server_error(e):
        app.logger.exception("Unhandled server error: %s", e)
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "Internal server error"}), 500
        return render_template("layout.html", error_title="500 - Server Error", error_message="An unexpected internal error occurred."), 500

    return app
