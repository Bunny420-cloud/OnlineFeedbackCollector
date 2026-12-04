from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for

from backend.app.ai import analyze_and_store_feedback
from backend.app.middleware import get_current_user, role_required
from backend.app.models import COMPLAINT_STATUSES, DOMAIN_PRESETS, ROLE_ADMIN, ROLE_STAFF
from backend.app.repositories import (
    CategoryRepository,
    ComplaintRepository,
    DepartmentRepository,
    FeedbackRepository,
    NotificationRepository,
    SettingsRepository,
    UserRepository,
)
from backend.app.services import (
    AnalyticsService,
    AuthService,
    ComplaintService,
    FeedbackService,
    ReportService,
)

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin-dashboard", methods=["GET"])
@role_required(ROLE_ADMIN)
def dashboard():
    analytics = AnalyticsService.get_dashboard_analytics()
    recent_feedback, _ = FeedbackRepository.list_filtered(limit=10, offset=0)
    recent_complaints = ComplaintRepository.list_filtered()[:8]
    notifications = NotificationRepository.list_for_role("admin", limit=8)

    kpis = analytics["kpis"]
    # Backward-compatible stats dict + new SaaS metrics
    stats = {
        **kpis,
    }
    return render_template(
        "admin.html",
        stats=stats,
        analytics=analytics,
        feedback_list=recent_feedback,
        recent_complaints=recent_complaints,
        notifications=notifications,
    )


@admin_bp.route("/admin/feedback", methods=["GET"])
@role_required(ROLE_ADMIN)
def feedback_management():
    page = max(1, int(request.args.get("page", 1) or 1))
    per_page = 15
    search = request.args.get("search", "").strip()
    rating = request.args.get("rating", "").strip() or None
    category_id = request.args.get("category_id", "").strip() or None
    department_id = request.args.get("department_id", "").strip() or None
    sentiment = request.args.get("sentiment", "").strip()
    status = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    rows, total = FeedbackRepository.list_filtered(
        search=search,
        rating=rating,
        category_id=category_id,
        department_id=department_id,
        sentiment=sentiment,
        status=status,
        date_from=date_from,
        date_to=date_to,
        limit=per_page,
        offset=(page - 1) * per_page,
    )
    total_pages = max(1, (total + per_page - 1) // per_page)

    return render_template(
        "admin_feedback.html",
        feedback_list=rows,
        total=total,
        page=page,
        total_pages=total_pages,
        categories=CategoryRepository.list_all(),
        departments=DepartmentRepository.list_all(),
        statuses=COMPLAINT_STATUSES,
        filters={
            "search": search,
            "rating": rating or "",
            "category_id": category_id or "",
            "department_id": department_id or "",
            "sentiment": sentiment,
            "status": status,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@admin_bp.route("/admin/feedback/<int:feedback_id>", methods=["GET"])
@role_required(ROLE_ADMIN, ROLE_STAFF)
def feedback_detail(feedback_id: int):
    user = get_current_user()
    item = FeedbackRepository.get_by_id(feedback_id)
    if not item:
        flash("Feedback record not found.", "warning")
        return redirect(url_for("admin.feedback_management" if user["role_name"] == ROLE_ADMIN else "staff.dashboard"))

    if user["role_name"] == ROLE_STAFF and user.get("department_id") and item.get("department_id") != user["department_id"]:
        flash("You can only view feedback within your assigned department.", "danger")
        return redirect(url_for("staff.dashboard"))

    serialized = FeedbackService.serialize_admin(item)
    return render_template("feedback_detail.html", item=item, serialized=serialized)


@admin_bp.route("/admin/complaints", methods=["GET"])
@role_required(ROLE_ADMIN)
def complaint_management():
    status = request.args.get("status", "").strip()
    priority = request.args.get("priority", "").strip()
    department_id = request.args.get("department_id", "").strip() or None
    search = request.args.get("search", "").strip()

    complaints = ComplaintRepository.list_filtered(
        status=status,
        priority=priority,
        department_id=department_id,
        search=search,
    )
    staff_users = UserRepository.list_users(ROLE_STAFF) + UserRepository.list_users(ROLE_ADMIN)
    departments = DepartmentRepository.list_all()
    return render_template(
        "admin_complaints.html",
        complaints=complaints,
        staff_users=staff_users,
        departments=departments,
        statuses=COMPLAINT_STATUSES,
        filters={"status": status, "priority": priority, "department_id": department_id or "", "search": search},
    )


@admin_bp.route("/admin/complaints/<int:complaint_id>", methods=["GET"])
@role_required(ROLE_ADMIN, ROLE_STAFF)
def complaint_detail(complaint_id: int):
    user = get_current_user()
    complaint = ComplaintRepository.get_by_id(complaint_id)
    if not complaint:
        flash("Complaint ticket not found.", "warning")
        return redirect(url_for("admin.complaint_management" if user["role_name"] == ROLE_ADMIN else "staff.dashboard"))

    if user["role_name"] == ROLE_STAFF:
        is_assigned = complaint.get("assigned_staff_id") == user["id"]
        same_dept = user.get("department_id") and complaint.get("department_id") == user["department_id"]
        if not (is_assigned or same_dept):
            flash("Unauthorized to view this complaint.", "danger")
            return redirect(url_for("staff.dashboard"))

    history = ComplaintRepository.get_history(complaint_id)
    staff_users = UserRepository.list_users(ROLE_STAFF) + UserRepository.list_users(ROLE_ADMIN)
    return render_template(
        "complaint_detail.html",
        complaint=complaint,
        history=history,
        staff_users=staff_users,
        statuses=COMPLAINT_STATUSES,
    )


@admin_bp.route("/admin/complaints/<int:complaint_id>/assign", methods=["POST"])
@role_required(ROLE_ADMIN)
def assign_complaint(complaint_id: int):
    staff_id = request.form.get("staff_user_id", "")
    notes = request.form.get("notes", "")
    if not staff_id.isdigit():
        flash("Please select a valid staff member.", "danger")
        return redirect(request.referrer or url_for("admin.complaint_management"))

    ok, err = ComplaintService.assign_complaint(complaint_id, int(staff_id), get_current_user(), notes=notes)
    flash("Complaint assigned successfully." if ok else err, "success" if ok else "danger")
    return redirect(request.referrer or url_for("admin.complaint_detail", complaint_id=complaint_id))


@admin_bp.route("/complaints/<int:complaint_id>/status", methods=["POST"])
@role_required(ROLE_ADMIN, ROLE_STAFF)
def update_complaint_status(complaint_id: int):
    new_status = request.form.get("status", "").strip()
    notes = request.form.get("resolution_notes", "").strip()
    ok, err = ComplaintService.update_status(complaint_id, new_status, get_current_user(), resolution_notes=notes)
    flash("Complaint status updated." if ok else err, "success" if ok else "danger")
    return redirect(request.referrer or url_for("admin.complaint_detail", complaint_id=complaint_id))


@admin_bp.route("/admin/departments", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def departments():
    if request.method == "POST":
        action = request.form.get("action", "create_department")
        if action == "create_department":
            code = request.form.get("code", "").strip()
            name = request.form.get("name", "").strip()
            desc = request.form.get("description", "").strip()
            email = request.form.get("head_email", "").strip()
            if len(code) < 2 or len(name) < 2:
                flash("Department code and name are required.", "danger")
            elif DepartmentRepository.get_by_code(code):
                flash("A department with that code already exists.", "danger")
            else:
                DepartmentRepository.create(code, name, desc, email)
                flash(f"Department '{name}' created.", "success")
        elif action == "toggle_department":
            dept_id = int(request.form.get("department_id", 0))
            is_active = int(request.form.get("is_active", 1))
            DepartmentRepository.toggle_active(dept_id, is_active)
            flash("Department visibility updated.", "success")
        elif action == "create_category":
            slug = request.form.get("slug", "").strip().lower().replace(" ", "-")
            name = request.form.get("cat_name", "").strip()
            desc = request.form.get("cat_description", "").strip()
            dept_id = request.form.get("default_department_id") or None
            if len(slug) < 2 or len(name) < 2:
                flash("Category slug and name are required.", "danger")
            elif CategoryRepository.get_by_slug_or_name(slug):
                flash("Category already exists.", "danger")
            else:
                CategoryRepository.create(slug, name, desc, int(dept_id) if dept_id else None)
                flash(f"Category '{name}' added.", "success")
        return redirect(url_for("admin.departments"))

    return render_template(
        "admin_departments.html",
        departments=DepartmentRepository.list_all(),
        categories=CategoryRepository.list_all(),
    )


@admin_bp.route("/admin/staff", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def staff_management():
    if request.method == "POST":
        action = request.form.get("action", "create_staff")
        if action == "create_staff":
            _, err = AuthService.register_user(
                username=request.form.get("username", ""),
                email=request.form.get("email", ""),
                full_name=request.form.get("full_name", ""),
                password=request.form.get("password", ""),
                role_name=ROLE_STAFF,
                department_id=request.form.get("department_id") or None,
            )
            flash(err if err else "Department staff account created.", "danger" if err else "success")
        elif action == "toggle_user":
            uid = int(request.form.get("user_id", 0))
            active = int(request.form.get("is_active", 1))
            if uid == get_current_user()["id"]:
                flash("You cannot deactivate your own active account.", "warning")
            else:
                UserRepository.toggle_active(uid, active)
                flash("Staff account status updated.", "success")
        return redirect(url_for("admin.staff_management"))

    return render_template(
        "admin_staff.html",
        staff_list=UserRepository.list_users(ROLE_STAFF),
        departments=DepartmentRepository.list_all(active_only=True),
    )


@admin_bp.route("/admin/ai-insights", methods=["GET"])
@role_required(ROLE_ADMIN)
def ai_insights():
    analytics = AnalyticsService.get_dashboard_analytics()
    unanalyzed_count = len(FeedbackRepository.list_unanalyzed())
    return render_template(
        "admin_ai_insights.html",
        analytics=analytics,
        insights=analytics["insights"],
        unanalyzed_count=unanalyzed_count,
    )


@admin_bp.route("/admin/ai-insights/analyze-pending", methods=["POST"])
@role_required(ROLE_ADMIN)
def analyze_pending():
    pending = FeedbackRepository.list_unanalyzed()
    count = 0
    for row in pending:
        analyze_and_store_feedback(
            feedback_id=row["id"],
            rating=int(row["rating"]),
            comments=row["comments"],
            category_name=row.get("category_name") or "",
            department_name=row.get("department_name") or "",
            suggestions=row.get("suggestions") or "",
        )
        count += 1
    flash(f"Analyzed {count} feedback record(s) and stored AI insights in the database.", "success")
    return redirect(url_for("admin.ai_insights"))


@admin_bp.route("/admin/reports", methods=["GET"])
@role_required(ROLE_ADMIN)
def reports():
    analytics = AnalyticsService.get_dashboard_analytics()
    departments_list = DepartmentRepository.list_all(active_only=True)
    return render_template(
        "admin_reports.html",
        analytics=analytics,
        departments=departments_list,
    )


@admin_bp.route("/settings", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def settings():
    if request.method == "POST":
        org_name = request.form.get("org_name", "").strip() or "SPSU Smart Campus"
        org_mode = request.form.get("org_mode", "college").strip()
        threshold = request.form.get("complaint_threshold_rating", "3").strip()
        if org_mode not in DOMAIN_PRESETS:
            org_mode = "college"
        if not threshold.isdigit() or int(threshold) < 1 or int(threshold) > 5:
            threshold = "3"

        SettingsRepository.set("org_name", org_name)
        SettingsRepository.set("org_mode", org_mode)
        SettingsRepository.set("complaint_threshold_rating", threshold)
        flash("Platform settings saved successfully.", "success")
        return redirect(url_for("admin.settings"))

    current_settings = SettingsRepository.get_all()
    return render_template(
        "settings.html",
        settings=current_settings,
        presets=DOMAIN_PRESETS,
    )


@admin_bp.route("/export-csv", methods=["GET"])
@role_required(ROLE_ADMIN)
def export_csv():
    content, filename = ReportService.generate_csv()
    return Response(
        content,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@admin_bp.route("/export-pdf", methods=["GET"])
@role_required(ROLE_ADMIN)
def export_pdf():
    pdf_bytes, filename = ReportService.generate_pdf()
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@admin_bp.route("/seed-data", methods=["POST", "GET"])
@role_required(ROLE_ADMIN)
def seed_data():
    sample_records = [
        {
            "name": "Aarav Sharma",
            "email": "aarav.sharma@college.edu",
            "rating": 2,
            "category": "canteen-food",
            "comments": "The college canteen food quality has dropped and hygiene near the counter needs urgent improvement.",
            "suggestions": "Inspect kitchen hygiene daily and add fresh meal options.",
            "is_anonymous": False,
        },
        {
            "name": "Priya Nair",
            "email": "priya.nair@college.edu",
            "rating": 5,
            "category": "teaching-faculty",
            "comments": "Data Structures faculty explanations and mentoring sessions are super clear and helpful.",
            "suggestions": "Keep sharing weekly practice sheets.",
            "is_anonymous": False,
        },
        {
            "name": "Anonymous",
            "email": "",
            "rating": 1,
            "category": "hostel-facilities",
            "comments": "Urgent water supply disruption in Block B hostel washrooms since morning.",
            "suggestions": "Send maintenance team immediately.",
            "is_anonymous": True,
        },
        {
            "name": "Rohan Verma",
            "email": "rohan.verma@college.edu",
            "rating": 4,
            "category": "library",
            "comments": "Central library reading room is peaceful and well-organized, though more exam prep books would help.",
            "suggestions": "Order 10 extra copies of core CS reference books.",
            "is_anonymous": False,
        },
        {
            "name": "Sneha Iyer",
            "email": "sneha.iyer@college.edu",
            "rating": 2,
            "category": "laboratories",
            "comments": "Several systems in Computer Lab 3 are slow and missing Python packages.",
            "suggestions": "Upgrade lab RAM and standardize software images.",
            "is_anonymous": False,
        },
    ]

    user = get_current_user()
    for item in sample_records:
        FeedbackService.submit_feedback({**item, "source": "seed", "submission_channel": "seed"}, user_id=user["id"])

    if request.is_json or request.args.get("format") == "json":
        return jsonify({"success": True, "message": f"Seeded {len(sample_records)} analyzed records."}), 200
    flash(f"Successfully seeded and AI-analyzed {len(sample_records)} realistic campus records!", "success")
    return redirect(url_for("admin.dashboard"))
