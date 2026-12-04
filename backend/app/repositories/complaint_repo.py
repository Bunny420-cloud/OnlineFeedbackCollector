from datetime import datetime, timezone
from backend.app.extensions import db


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class ComplaintRepository:
    @staticmethod
    def create(
        *,
        reference_id: str,
        feedback_id: int,
        category_id,
        department_id,
        title: str,
        description: str,
        priority: str = "medium",
        status: str = "Submitted",
        changed_by_user_id=None,
    ) -> int:
        now = _now()
        complaint_id = db.insert(
            """
            INSERT INTO complaints (
                reference_id, feedback_id, category_id, department_id,
                title, description, priority, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reference_id,
                feedback_id,
                category_id,
                department_id,
                title[:200],
                description,
                priority,
                status,
                now,
                now,
            ),
        )
        db.insert(
            """
            INSERT INTO complaint_status_history (
                complaint_id, old_status, new_status, changed_by_user_id, note, changed_at
            )
            VALUES (?, '', ?, ?, ?, ?)
            """,
            (complaint_id, status, changed_by_user_id, "Complaint ticket created automatically.", now),
        )
        return complaint_id

    @staticmethod
    def get_by_id(complaint_id: int):
        return db.fetchone(
            """
            SELECT cmp.*,
                   f.name AS submitter_name, f.email AS submitter_email, f.rating,
                   f.is_anonymous, f.date_submitted, f.reference_id AS feedback_reference_id,
                   c.name AS category_name,
                   d.name AS department_name, d.code AS department_code,
                   u.full_name AS assigned_staff_name, u.username AS assigned_staff_username,
                   a.sentiment, a.summary AS ai_summary, a.recommendation AS ai_recommendation
            FROM complaints cmp
            JOIN feedback f ON f.id = cmp.feedback_id
            LEFT JOIN feedback_categories c ON cmp.category_id = c.id
            LEFT JOIN departments d ON cmp.department_id = d.id
            LEFT JOIN users u ON cmp.assigned_staff_id = u.id
            LEFT JOIN ai_analysis a ON a.feedback_id = cmp.feedback_id
            WHERE cmp.id = ?
            """,
            (complaint_id,),
        )

    @staticmethod
    def get_by_reference_id(reference_id: str):
        return db.fetchone(
            """
            SELECT cmp.*,
                   f.name AS submitter_name, f.rating, f.is_anonymous, f.date_submitted,
                   c.name AS category_name,
                   d.name AS department_name, d.code AS department_code,
                   u.full_name AS assigned_staff_name
            FROM complaints cmp
            JOIN feedback f ON f.id = cmp.feedback_id
            LEFT JOIN feedback_categories c ON cmp.category_id = c.id
            LEFT JOIN departments d ON cmp.department_id = d.id
            LEFT JOIN users u ON cmp.assigned_staff_id = u.id
            WHERE UPPER(cmp.reference_id) = UPPER(?) OR UPPER(f.reference_id) = UPPER(?)
            """,
            (reference_id.strip(), reference_id.strip()),
        )

    @staticmethod
    def list_filtered(
        *,
        status: str = "",
        priority: str = "",
        department_id=None,
        assigned_staff_id=None,
        search: str = "",
    ):
        conditions = []
        params = []
        if status:
            conditions.append("cmp.status = ?")
            params.append(status.strip())
        if priority:
            conditions.append("cmp.priority = ?")
            params.append(priority.strip().lower())
        if department_id:
            conditions.append("cmp.department_id = ?")
            params.append(int(department_id))
        if assigned_staff_id:
            conditions.append("cmp.assigned_staff_id = ?")
            params.append(int(assigned_staff_id))
        if search:
            like = f"%{search.strip().lower()}%"
            conditions.append(
                "(LOWER(cmp.reference_id) LIKE ? OR LOWER(cmp.title) LIKE ? OR LOWER(cmp.description) LIKE ?)"
            )
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        return db.fetchall(
            f"""
            SELECT cmp.*,
                   f.rating, f.is_anonymous, f.name AS submitter_name,
                   c.name AS category_name,
                   d.name AS department_name, d.code AS department_code,
                   u.full_name AS assigned_staff_name
            FROM complaints cmp
            JOIN feedback f ON f.id = cmp.feedback_id
            LEFT JOIN feedback_categories c ON cmp.category_id = c.id
            LEFT JOIN departments d ON cmp.department_id = d.id
            LEFT JOIN users u ON cmp.assigned_staff_id = u.id
            {where_sql}
            ORDER BY cmp.id DESC
            """,
            tuple(params),
        )

    @staticmethod
    def assign_staff(complaint_id: int, staff_user_id: int, assigned_by_user_id: int, notes: str = ""):
        now = _now()
        current = db.fetchone("SELECT status FROM complaints WHERE id = ?", (complaint_id,))
        if not current:
            return False
        old_status = current["status"]
        new_status = "Assigned" if old_status in ("Submitted", "Under Review") else old_status

        db.execute(
            "UPDATE complaints SET assigned_staff_id = ?, status = ?, updated_at = ? WHERE id = ?",
            (staff_user_id, new_status, now, complaint_id),
        )
        db.insert(
            """
            INSERT INTO complaint_assignments (complaint_id, assigned_to_user_id, assigned_by_user_id, notes, assigned_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (complaint_id, staff_user_id, assigned_by_user_id, notes.strip(), now),
        )
        if old_status != new_status:
            db.insert(
                """
                INSERT INTO complaint_status_history (complaint_id, old_status, new_status, changed_by_user_id, note, changed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (complaint_id, old_status, new_status, assigned_by_user_id, notes.strip() or "Assigned to department staff.", now),
            )
        return True

    @staticmethod
    def update_status(complaint_id: int, new_status: str, changed_by_user_id: int, resolution_notes: str = ""):
        now = _now()
        current = db.fetchone("SELECT status, resolution_notes FROM complaints WHERE id = ?", (complaint_id,))
        if not current:
            return False
        old_status = current["status"]
        merged_notes = resolution_notes.strip() if resolution_notes.strip() else (current.get("resolution_notes") or "")

        db.execute(
            "UPDATE complaints SET status = ?, resolution_notes = ?, updated_at = ? WHERE id = ?",
            (new_status, merged_notes, now, complaint_id),
        )
        db.insert(
            """
            INSERT INTO complaint_status_history (complaint_id, old_status, new_status, changed_by_user_id, note, changed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (complaint_id, old_status, new_status, changed_by_user_id, resolution_notes.strip() or f"Status updated to {new_status}.", now),
        )
        return True

    @staticmethod
    def get_history(complaint_id: int):
        return db.fetchall(
            """
            SELECT h.*, u.full_name AS changed_by_name, u.username AS changed_by_username
            FROM complaint_status_history h
            LEFT JOIN users u ON h.changed_by_user_id = u.id
            WHERE h.complaint_id = ?
            ORDER BY h.id ASC
            """,
            (complaint_id,),
        )


class NotificationRepository:
    @staticmethod
    def create(*, role_target: str, title: str, message: str, level: str = "info", related_reference_id: str = "", user_id=None):
        return db.insert(
            """
            INSERT INTO notifications (user_id, role_target, title, message, level, related_reference_id, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (user_id, role_target, title[:180], message, level, related_reference_id, _now()),
        )

    @staticmethod
    def list_for_role(role_target: str, user_id=None, limit: int = 15):
        if user_id:
            return db.fetchall(
                """
                SELECT * FROM notifications
                WHERE (role_target = ? OR user_id = ?)
                ORDER BY id DESC LIMIT ?
                """,
                (role_target, user_id, limit),
            )
        return db.fetchall(
            "SELECT * FROM notifications WHERE role_target = ? ORDER BY id DESC LIMIT ?",
            (role_target, limit),
        )

    @staticmethod
    def mark_all_read(role_target: str):
        db.execute("UPDATE notifications SET is_read = 1 WHERE role_target = ?", (role_target,))
