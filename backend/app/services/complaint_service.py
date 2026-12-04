from backend.app.models import COMPLAINT_STATUSES, ROLE_ADMIN, ROLE_STAFF
from backend.app.repositories import ComplaintRepository, NotificationRepository, UserRepository


class ComplaintService:
    @staticmethod
    def assign_complaint(complaint_id: int, staff_user_id: int, actor_user: dict, notes: str = "") -> tuple[bool, str | None]:
        if actor_user.get("role_name") != ROLE_ADMIN:
            return False, "Only administrators can assign complaints."

        complaint = ComplaintRepository.get_by_id(complaint_id)
        if not complaint:
            return False, "Complaint not found."

        staff = UserRepository.get_by_id(int(staff_user_id))
        if not staff or staff.get("role_name") not in (ROLE_STAFF, ROLE_ADMIN) or not staff.get("is_active"):
            return False, "Selected assignee must be an active staff or admin account."

        ok = ComplaintRepository.assign_staff(complaint_id, staff["id"], actor_user["id"], notes=notes)
        if ok:
            NotificationRepository.create(
                role_target="staff",
                user_id=staff["id"],
                title=f"Complaint Assigned: {complaint['reference_id']}",
                message=f"You have been assigned '{complaint['title']}' ({complaint['priority']} priority).",
                level="warning" if complaint["priority"] in ("high", "critical") else "info",
                related_reference_id=complaint["reference_id"],
            )
        return ok, None if ok else "Failed to assign complaint."

    @staticmethod
    def update_status(complaint_id: int, new_status: str, actor_user: dict, resolution_notes: str = "") -> tuple[bool, str | None]:
        if new_status not in COMPLAINT_STATUSES:
            return False, f"Invalid status. Allowed: {', '.join(COMPLAINT_STATUSES)}"

        complaint = ComplaintRepository.get_by_id(complaint_id)
        if not complaint:
            return False, "Complaint not found."

        role = actor_user.get("role_name")
        if role == ROLE_STAFF:
            is_assigned = complaint.get("assigned_staff_id") == actor_user.get("id")
            same_dept = actor_user.get("department_id") and complaint.get("department_id") == actor_user.get("department_id")
            if not (is_assigned or same_dept):
                return False, "You are not authorized to update complaints outside your assignments/department."
        elif role != ROLE_ADMIN:
            return False, "Unauthorized role."

        ok = ComplaintRepository.update_status(complaint_id, new_status, actor_user["id"], resolution_notes=resolution_notes)
        if ok:
            NotificationRepository.create(
                role_target="admin",
                title=f"{complaint['reference_id']} → {new_status}",
                message=f"Updated by {actor_user.get('full_name') or actor_user.get('username')}.",
                level="info",
                related_reference_id=complaint["reference_id"],
            )
        return ok, None if ok else "Failed to update complaint status."
