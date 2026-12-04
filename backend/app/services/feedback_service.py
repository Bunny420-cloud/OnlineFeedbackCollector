from backend.app.ai import analyze_and_store_feedback
from backend.app.repositories import (
    CategoryRepository,
    ComplaintRepository,
    DepartmentRepository,
    FeedbackRepository,
    NotificationRepository,
    SettingsRepository,
)
from backend.app.utils import (
    generate_reference_id,
    normalize_source,
    sanitize_text,
    validate_feedback_payload,
)


class FeedbackService:
    @staticmethod
    def submit_feedback(payload: dict, user_id=None) -> dict:
        is_anonymous = bool(payload.get("is_anonymous", False))
        name = sanitize_text(payload.get("name"), 120)
        email = sanitize_text(payload.get("email"), 160)
        rating = payload.get("rating")
        comments = sanitize_text(payload.get("comments"), 2000)
        suggestions = sanitize_text(payload.get("suggestions"), 1000)
        source = normalize_source(payload.get("source"), default="web")
        channel = normalize_source(payload.get("submission_channel") or source, default="web")

        is_valid, err = validate_feedback_payload(name, email, rating, comments, is_anonymous=is_anonymous)
        if not is_valid:
            return {"success": False, "error": err, "status_code": 400}

        # Resolve and validate category & department
        category_row = None
        raw_cat_id = payload.get("category_id")
        raw_cat_name = payload.get("category")
        if raw_cat_id:
            try:
                category_row = CategoryRepository.get_by_id(int(raw_cat_id))
            except (ValueError, TypeError):
                category_row = None
            if not category_row:
                return {"success": False, "error": "Invalid feedback category selected.", "status_code": 400}
        elif raw_cat_name:
            category_row = CategoryRepository.get_by_slug_or_name(str(raw_cat_name))

        if not category_row:
            category_row = CategoryRepository.get_by_slug_or_name("other-issues")

        department_row = None
        raw_dept_id = payload.get("department_id")
        if raw_dept_id:
            try:
                department_row = DepartmentRepository.get_by_id(int(raw_dept_id))
            except (ValueError, TypeError):
                department_row = None
            if not department_row:
                return {"success": False, "error": "Invalid department selected.", "status_code": 400}
        elif category_row and category_row.get("default_department_id"):
            department_row = DepartmentRepository.get_by_id(category_row["default_department_id"])

        ref_id = generate_reference_id("FB")
        feedback_id, created_at = FeedbackRepository.create(
            name=name,
            email=email,
            rating=int(rating),
            comments=comments,
            reference_id=ref_id,
            source=source,
            submission_channel=channel,
            user_id=user_id,
            category_id=category_row["id"] if category_row else None,
            department_id=department_row["id"] if department_row else None,
            suggestions=suggestions,
            is_anonymous=is_anonymous,
        )

        # AI sentiment, topic, priority, summary & recommendation analysis
        analysis = analyze_and_store_feedback(
            feedback_id=feedback_id,
            rating=int(rating),
            comments=comments,
            category_name=category_row["name"] if category_row else "",
            department_name=department_row["name"] if department_row else "",
            suggestions=suggestions,
        )

        # Create complaint ticket automatically when rating <= threshold or negative/urgent
        settings = SettingsRepository.get_all()
        try:
            threshold = int(settings.get("complaint_threshold_rating", "3"))
        except ValueError:
            threshold = 3

        complaint_ref = None
        if int(rating) <= threshold or analysis["sentiment"] == "negative" or analysis["is_urgent"]:
            complaint_ref = generate_reference_id("CMP")
            title = f"{category_row['name'] if category_row else 'Campus Issue'} — Rating {rating}/5"
            ComplaintRepository.create(
                reference_id=complaint_ref,
                feedback_id=feedback_id,
                category_id=category_row["id"] if category_row else None,
                department_id=department_row["id"] if department_row else None,
                title=title,
                description=comments,
                priority=analysis["priority"],
                status="Submitted",
                changed_by_user_id=user_id,
            )

            if analysis["priority"] in ("high", "critical") or analysis["is_urgent"]:
                NotificationRepository.create(
                    role_target="admin",
                    title=f"Urgent {analysis['priority'].upper()} Feedback ({complaint_ref})",
                    message=analysis["summary"],
                    level="critical" if analysis["priority"] == "critical" else "warning",
                    related_reference_id=complaint_ref,
                )

        return {
            "success": True,
            "status_code": 201,
            "id": feedback_id,
            "reference_id": ref_id,
            "complaint_reference_id": complaint_ref,
            "source": source,
            "date_submitted": created_at,
            "analysis": analysis,
            "message": "Thank you! Your feedback has been submitted and analyzed successfully.",
        }

    @staticmethod
    def serialize_public(row: dict) -> dict:
        """Public API serialization: never exposes private emails or anonymous identities."""
        is_anon = bool(row.get("is_anonymous"))
        return {
            "id": row["id"],
            "reference_id": row.get("reference_id"),
            "name": "Anonymous" if is_anon else row["name"],
            "rating": row["rating"],
            "comments": row["comments"],
            "category": row.get("category_name") or "Other Issues",
            "department": row.get("department_name") or "General Administration",
            "sentiment": row.get("sentiment"),
            "priority": row.get("ai_priority"),
            "is_anonymous": is_anon,
            "source": row.get("source") or "web",
            "complaint_reference_id": row.get("complaint_reference_id"),
            "complaint_status": row.get("complaint_status"),
            "date_submitted": str(row["date_submitted"]),
        }

    @staticmethod
    def serialize_admin(row: dict) -> dict:
        """Admin/Staff serialization: preserves anonymity for anonymous submissions."""
        is_anon = bool(row.get("is_anonymous"))
        data = FeedbackService.serialize_public(row)
        data["email"] = None if is_anon else row.get("email")
        data["suggestions"] = row.get("suggestions") or ""
        data["ai_summary"] = row.get("ai_summary") or ""
        data["ai_recommendation"] = row.get("ai_recommendation") or ""
        return data
