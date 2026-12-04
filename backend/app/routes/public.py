from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from backend.app.middleware import check_rate_limit, get_current_user
from backend.app.repositories import CategoryRepository, ComplaintRepository, DepartmentRepository, FeedbackRepository
from backend.app.services import AnalyticsService, FeedbackService

public_bp = Blueprint("public", __name__)


@public_bp.route("/favicon.ico", methods=["GET"])
def favicon():
    return ("", 204)


@public_bp.route("/", methods=["GET"])
def index():
    categories = CategoryRepository.list_all(active_only=True)
    departments = DepartmentRepository.list_all(active_only=True)
    analytics = AnalyticsService.get_dashboard_analytics()
    return render_template(
        "index.html",
        categories=categories,
        departments=departments,
        kpis=analytics["kpis"],
        selected_dept_id=None,
        selected_cat_id=None,
        channel="web",
    )


@public_bp.route("/portal", methods=["GET"])
def portal():
    categories = CategoryRepository.list_all(active_only=True)
    departments = DepartmentRepository.list_all(active_only=True)
    raw_dept = request.args.get("dept", "").strip()
    raw_cat = request.args.get("category", "").strip()
    channel = request.args.get("channel", "web").strip() or "web"

    selected_dept_id = None
    if raw_dept.isdigit():
        dept = DepartmentRepository.get_by_id(int(raw_dept))
        if dept and dept.get("is_active"):
            selected_dept_id = dept["id"]
        else:
            flash("The scanned department code is invalid or inactive. Please select manually.", "warning")

    selected_cat_id = None
    if raw_cat.isdigit():
        cat = CategoryRepository.get_by_id(int(raw_cat))
        if cat and cat.get("is_active"):
            selected_cat_id = cat["id"]

    return render_template(
        "portal.html",
        categories=categories,
        departments=departments,
        selected_dept_id=selected_dept_id,
        selected_cat_id=selected_cat_id,
        channel=channel,
    )


@public_bp.route("/assistant", methods=["GET"])
def assistant():
    categories = CategoryRepository.list_all(active_only=True)
    return render_template("assistant.html", categories=categories)


@public_bp.route("/track", methods=["GET"])
def track_complaint():
    ref_query = request.args.get("ref", "").strip()
    complaint = None
    feedback_item = None
    history = []
    searched = bool(ref_query)

    if ref_query:
        complaint = ComplaintRepository.get_by_reference_id(ref_query)
        if complaint:
            history = ComplaintRepository.get_history(complaint["id"])
        else:
            feedback_item = FeedbackRepository.get_by_reference_id(ref_query)

    return render_template(
        "track.html",
        ref_query=ref_query,
        searched=searched,
        complaint=complaint,
        feedback_item=feedback_item,
        history=history,
    )


@public_bp.route("/submit-feedback", methods=["POST"])
def submit_feedback():
    allowed, retry_after = check_rate_limit("submit_feedback", limit=20)
    if not allowed:
        msg = f"Too many submissions. Please wait {retry_after} seconds."
        if request.is_json:
            return jsonify({"success": False, "error": msg}), 429
        flash(msg, "danger")
        return redirect(url_for("public.portal"))

    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = {
            "name": request.form.get("name", ""),
            "email": request.form.get("email", ""),
            "rating": request.form.get("rating", ""),
            "comments": request.form.get("comments", ""),
            "suggestions": request.form.get("suggestions", ""),
            "category_id": request.form.get("category_id") or None,
            "department_id": request.form.get("department_id") or None,
            "is_anonymous": request.form.get("is_anonymous") in ("1", "true", "on", "yes"),
            "source": request.form.get("source") or "web",
            "submission_channel": request.form.get("submission_channel") or "web",
        }

    user = get_current_user()
    result = FeedbackService.submit_feedback(payload, user_id=user["id"] if user else None)
    status_code = result.pop("status_code", 200 if result.get("success") else 400)

    if request.is_json:
        return jsonify(result), status_code

    if result.get("success"):
        msg = f"{result['message']} Reference ID: {result['reference_id']}"
        if result.get("complaint_reference_id"):
            msg += f" | Complaint Ticket: {result['complaint_reference_id']}"
        flash(msg, "success")
    else:
        flash(result.get("error", "Submission failed."), "danger")
    return redirect(request.referrer or url_for("public.portal"))
