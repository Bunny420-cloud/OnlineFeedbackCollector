from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from backend.app.middleware import check_rate_limit, get_current_user, login_required, set_authenticated_session
from backend.app.models import ROLE_ADMIN, ROLE_STAFF, ROLE_STUDENT
from backend.app.repositories import ComplaintRepository, FeedbackRepository, UserRepository
from backend.app.services import AuthService

auth_bp = Blueprint("auth", __name__)


def _redirect_for_role(role_name: str):
    if role_name == ROLE_ADMIN:
        return url_for("admin.dashboard")
    if role_name == ROLE_STAFF:
        return url_for("staff.dashboard")
    return url_for("auth.profile")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    user = get_current_user()
    if user:
        return redirect(_redirect_for_role(user["role_name"]))

    needs_setup = UserRepository.count_admins() == 0

    if request.method == "POST":
        allowed, retry_after = check_rate_limit("login", limit=current_app.config.get("RATE_LIMIT_LOGIN_PER_MIN", 12))
        if not allowed:
            err = f"Too many login attempts. Try again in {retry_after}s."
            if request.is_json:
                return jsonify({"success": False, "error": err}), 429
            flash(err, "danger")
            return render_template("login.html", needs_setup=needs_setup), 429

        if request.is_json:
            data = request.get_json(silent=True) or {}
            username = (data.get("username") or "").strip()
            password = data.get("password") or ""
        else:
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")

        auth_user, err = AuthService.authenticate(username, password)
        if not auth_user:
            if request.is_json:
                return jsonify({"success": False, "error": err}), 401
            flash(err, "danger")
            return render_template("login.html", needs_setup=needs_setup), 401

        set_authenticated_session(auth_user)
        dest = _redirect_for_role(auth_user["role_name"])
        if request.is_json:
            return jsonify({"success": True, "redirect": dest, "role": auth_user["role_name"]}), 200
        flash(f"Welcome back, {auth_user['full_name']}!", "success")
        return redirect(dest)

    return render_template("login.html", needs_setup=needs_setup)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("auth.profile"))

    if request.method == "POST":
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        full_name = request.form.get("full_name", "")
        password = request.form.get("password", "")

        user_id, err = AuthService.register_user(
            username=username,
            email=email,
            full_name=full_name,
            password=password,
            role_name=ROLE_STUDENT,
        )
        if err:
            flash(err, "danger")
            return render_template("register.html"), 400

        new_user = UserRepository.get_by_id(user_id)
        set_authenticated_session(new_user)
        flash("Account created successfully! Welcome to FeedbackAI.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("register.html")


@auth_bp.route("/setup", methods=["GET", "POST"])
def initial_setup():
    """One-time initial admin creation endpoint, disabled permanently once an admin exists."""
    if UserRepository.count_admins() > 0:
        flash("Administrator account is already configured. Please sign in.", "info")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        full_name = request.form.get("full_name", "Platform Administrator")
        password = request.form.get("password", "")

        user_id, err = AuthService.register_user(
            username=username,
            email=email,
            full_name=full_name,
            password=password,
            role_name=ROLE_ADMIN,
        )
        if err:
            flash(err, "danger")
            return render_template("setup.html"), 400

        admin_user = UserRepository.get_by_id(user_id)
        set_authenticated_session(admin_user)
        flash("Administrator account created successfully.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("setup.html")


@auth_bp.route("/logout", methods=["GET"])
def logout():
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    if request.method == "POST":
        action = request.form.get("action", "update_profile")
        if action == "change_password":
            ok, err = AuthService.change_password(
                user["id"],
                request.form.get("current_password", ""),
                request.form.get("new_password", ""),
            )
            flash("Password updated successfully." if ok else err, "success" if ok else "danger")
        else:
            ok, err = AuthService.update_profile(
                user["id"],
                request.form.get("full_name", ""),
                request.form.get("email", ""),
            )
            flash("Profile updated successfully." if ok else err, "success" if ok else "danger")
        return redirect(url_for("auth.profile"))

    my_feedback, _ = FeedbackRepository.list_filtered(
        user_id=user["id"],
        user_email=user.get("email") or "",
        limit=25,
        offset=0,
    )
    my_complaints = [
        ComplaintRepository.get_by_reference_id(f["complaint_reference_id"])
        for f in my_feedback
        if f.get("complaint_reference_id")
    ]
    my_complaints = [c for c in my_complaints if c]
    return render_template("profile.html", user=user, my_feedback=my_feedback, my_complaints=my_complaints)
