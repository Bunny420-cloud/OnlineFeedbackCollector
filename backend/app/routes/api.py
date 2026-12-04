from flask import Blueprint, current_app, jsonify, request

from backend.app.ai import ChatbotService, get_gemini_model, is_gemini_configured
from backend.app.extensions import db
from backend.app.middleware import check_rate_limit, get_current_user, is_api_authorized, role_required
from backend.app.models import ROLE_ADMIN, ROLE_STAFF
from backend.app.repositories import ChatRepository, ComplaintRepository, FeedbackRepository
from backend.app.services import AnalyticsService, FeedbackService

api_bp = Blueprint("api", __name__, url_prefix="/api")

_chatbot_service = ChatbotService(submit_callback=FeedbackService.submit_feedback)


@api_bp.route("/health", methods=["GET", "OPTIONS"])
def health():
    if request.method == "OPTIONS":
        return ("", 204)
    try:
        db.fetchone("SELECT 1 AS ok")
        db_ok = True
    except Exception:
        db_ok = False

    gemini_ready = is_gemini_configured()
    return jsonify({
        "success": True,
        "status": "ok" if db_ok else "degraded",
        "database": db.backend,
        "db_connected": db_ok,
        "ai_provider": "gemini" if gemini_ready else "fallback",
        "gemini_model": get_gemini_model() if gemini_ready else None,
        "api_key_required": bool((current_app.config.get("API_ACCESS_KEY") or "").strip()),
    }), 200 if db_ok else 503


@api_bp.route("/feedback", methods=["GET", "POST", "OPTIONS"])
def feedback_collection():
    if request.method == "OPTIONS":
        return ("", 204)

    if request.method == "POST":
        allowed, retry_after = check_rate_limit("api_submit", limit=current_app.config.get("RATE_LIMIT_SUBMIT_PER_MIN", 20))
        if not allowed:
            return jsonify({"success": False, "error": f"Rate limit exceeded. Retry in {retry_after}s."}), 429

        if not is_api_authorized():
            return jsonify({"success": False, "error": "Unauthorized. Provide a valid X-API-Key or Bearer token."}), 401

        payload = request.get_json(silent=True) or {}
        if "source" not in payload:
            payload["source"] = "api"
        if "submission_channel" not in payload:
            payload["submission_channel"] = "api"

        user = get_current_user()
        result = FeedbackService.submit_feedback(payload, user_id=user["id"] if user else None)
        status_code = result.pop("status_code", 201 if result.get("success") else 400)
        return jsonify(result), status_code

    # GET: Public sanitized feedback feed (never exposes private student emails or anonymous identities)
    source = request.args.get("source", "").strip()
    rating = request.args.get("rating", "").strip() or None
    sentiment = request.args.get("sentiment", "").strip()
    rows, total = FeedbackRepository.list_filtered(
        source=source,
        rating=rating,
        sentiment=sentiment,
        limit=100,
        offset=0,
    )
    items = [FeedbackService.serialize_public(r) for r in rows]
    return jsonify({
        "success": True,
        "count": len(items),
        "total": total,
        "feedback": items,
    }), 200


@api_bp.route("/chat", methods=["POST", "OPTIONS"])
def chat():
    if request.method == "OPTIONS":
        return ("", 204)

    allowed, retry_after = check_rate_limit("api_chat", limit=current_app.config.get("RATE_LIMIT_CHAT_PER_MIN", 25))
    if not allowed:
        return jsonify({"success": False, "error": f"Rate limit exceeded. Retry in {retry_after}s."}), 429

    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    session_id = (data.get("session_id") or "").strip() or None

    if not message:
        return jsonify({"success": False, "error": "Please enter a message."}), 400
    if len(message) > 1000:
        return jsonify({"success": False, "error": "Message exceeds 1000 character limit."}), 400

    user = get_current_user()
    res = _chatbot_service.handle_message(
        session_id=session_id,
        message=message,
        user_id=user["id"] if user else None,
    )
    return jsonify(res), 200 if res.get("success") else 400


@api_bp.route("/chat/history", methods=["GET", "OPTIONS"])
def chat_history():
    if request.method == "OPTIONS":
        return ("", 204)

    session_id = (request.args.get("session_id") or "").strip()
    if not session_id:
        return jsonify({"success": True, "messages": []}), 200

    rows = ChatRepository.get_messages(session_id, limit=50)
    return jsonify({
        "success": True,
        "session_id": session_id,
        "messages": [
            {
                "role": "bot" if r["role"] == "assistant" else r["role"],
                "text": r["content"],
                "created_at": str(r["created_at"]),
            }
            for r in rows
            if r["role"] in ("user", "assistant")
        ],
    }), 200


@api_bp.route("/complaints/<string:reference_id>", methods=["GET", "OPTIONS"])
def track_complaint_api(reference_id: str):
    if request.method == "OPTIONS":
        return ("", 204)

    cmp_row = ComplaintRepository.get_by_reference_id(reference_id)
    if not cmp_row:
        return jsonify({"success": False, "error": "Complaint reference ID not found."}), 404

    history = ComplaintRepository.get_history(cmp_row["id"])
    return jsonify({
        "success": True,
        "complaint": {
            "reference_id": cmp_row["reference_id"],
            "title": cmp_row["title"],
            "category": cmp_row.get("category_name") or "Other Issues",
            "department": cmp_row.get("department_name") or "General Administration",
            "priority": cmp_row["priority"],
            "status": cmp_row["status"],
            "resolution_notes": cmp_row.get("resolution_notes") or "",
            "created_at": str(cmp_row["created_at"]),
            "updated_at": str(cmp_row["updated_at"]),
            "history": [
                {
                    "old_status": h["old_status"],
                    "new_status": h["new_status"],
                    "note": h["note"],
                    "changed_at": str(h["changed_at"]),
                }
                for h in history
            ],
        },
    }), 200


@api_bp.route("/admin/analytics", methods=["GET"])
@role_required(ROLE_ADMIN)
def admin_analytics():
    data = AnalyticsService.get_dashboard_analytics()
    return jsonify({"success": True, **data}), 200


@api_bp.route("/staff/analytics", methods=["GET"])
@role_required(ROLE_STAFF, ROLE_ADMIN)
def staff_analytics():
    user = get_current_user()
    data = AnalyticsService.get_dashboard_analytics(department_id=user.get("department_id"))
    return jsonify({"success": True, **data}), 200
