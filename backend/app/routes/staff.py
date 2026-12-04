from flask import Blueprint, render_template

from backend.app.middleware import get_current_user, role_required
from backend.app.models import COMPLAINT_STATUSES, ROLE_ADMIN, ROLE_STAFF
from backend.app.repositories import ComplaintRepository
from backend.app.services import AnalyticsService

staff_bp = Blueprint("staff", __name__)


@staff_bp.route("/staff/dashboard", methods=["GET"])
@role_required(ROLE_STAFF, ROLE_ADMIN)
def dashboard():
    user = get_current_user()
    assigned_complaints = ComplaintRepository.list_filtered(assigned_staff_id=user["id"])
    dept_complaints = (
        ComplaintRepository.list_filtered(department_id=user["department_id"])
        if user.get("department_id")
        else ComplaintRepository.list_filtered()
    )
    dept_analytics = AnalyticsService.get_dashboard_analytics(department_id=user.get("department_id"))
    return render_template(
        "staff_dashboard.html",
        user=user,
        assigned_complaints=assigned_complaints,
        dept_complaints=dept_complaints,
        analytics=dept_analytics,
        statuses=COMPLAINT_STATUSES,
    )
