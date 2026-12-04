import json
import re
import uuid

from backend.app.ai.analyzer import analyze_feedback_text
from backend.app.ai.provider import call_gemini_text, is_gemini_configured, parse_json_from_llm
from backend.app.repositories import (
    CategoryRepository,
    ChatRepository,
    ComplaintRepository,
    DepartmentRepository,
)
from backend.app.utils import sanitize_text, validate_email

CATEGORY_CUES = {
    "canteen-food": (["canteen", "food", "meal", "lunch", "breakfast", "snack", "mess food", "tea", "coffee", "cafeteria"],
                     "Is this feedback about food quality, hygiene, pricing, or service speed?"),
    "hostel-facilities": (["hostel", "dorm", "room", "warden", "laundry", "curfew", "hostel mess"],
                          "Is this regarding room maintenance, cleanliness, water/power, or hostel facilities?"),
    "teaching-faculty": (["teacher", "professor", "faculty", "lecture", "teaching", "syllabus", "mentor", "classes"],
                         "Could you share which course or aspect of teaching you'd like to highlight?"),
    "classrooms": (["classroom", "bench", "projector", "smartboard", "ac", "fan", "seating", "hall"],
                   "Which classroom or equipment issue (seating, projector, ventilation) did you notice?"),
    "laboratories": (["lab", "laboratory", "equipment", "computer lab", "instrument", "software", "hardware"],
                     "Which laboratory is this about, and is it related to equipment, software, or lab support?"),
    "library": (["library", "book", "books", "journal", "study hall", "reading room"],
                "Is this about book availability, digital resources, or the reading room environment?"),
    "transportation": (["bus", "transport", "shuttle", "driver", "route", "commute", "parking"],
                       "Could you mention the bus route or whether it relates to timing, vehicle condition, or safety?"),
    "placements-training": (["placement", "internship", "training", "aptitude", "interview", "career", "recruiter"],
                            "Is your feedback about placement drives, pre-placement training, or career support?"),
    "college-events": (["event", "fest", "workshop", "hackathon", "seminar", "cultural", "club"],
                       "Which campus event or activity is your feedback about?"),
    "college-infrastructure": (["wifi", "wi-fi", "internet", "washroom", "restroom", "building", "campus", "infrastructure", "elevator", "water"],
                               "Which campus area or facility (such as Wi-Fi, washrooms, or utilities) does this concern?"),
}


def _detect_category_from_text(text: str, categories: list[dict]) -> dict | None:
    lower = text.lower()
    for cat in categories:
        slug = (cat.get("slug") or "").lower()
        name = (cat.get("name") or "").lower()
        if name in lower or slug in lower:
            return cat
        cues, _ = CATEGORY_CUES.get(slug, ([], ""))
        if any(cue in lower for cue in cues):
            return cat
    return None


def _extract_rating(text: str) -> int | None:
    m = re.search(r"\b([1-5])\s*(?:/\s*5|stars?|star|out of 5)?\b", text.lower())
    if m and (
        "star" in text.lower()
        or "/5" in text.lower()
        or "rating" in text.lower()
        or text.strip() in {"1", "2", "3", "4", "5"}
    ):
        return int(m.group(1))
    return None


def _build_system_prompt(categories: list[dict], state: dict) -> str:
    cat_names = ", ".join(c["name"] for c in categories)
    return (
        "You are FeedbackAI Assistant, a helpful, empathetic, intelligent AI assistant for a Smart College Feedback Management System.\n"
        f"Available feedback categories: {cat_names}.\n"
        f"Current collected conversation state JSON: {json.dumps(state)}\n\n"
        "Strict Rules:\n"
        "1. Understand natural-language complaints/feedback, detect category, sentiment (positive/neutral/negative), and urgency.\n"
        "2. Ask relevant clarifying follow-up questions before collecting rating/identity.\n"
        "3. Support both identified feedback (name + email) and anonymous feedback (is_anonymous=true).\n"
        "4. Show a clear confirmation summary (category, description, rating, identity/anonymous) and ask the user to confirm ('yes'/'confirm') BEFORE setting action='submit'.\n"
        "5. NEVER invent facts, fake statistics, or claim a complaint is resolved unless confirmed in database lookup.\n"
        "6. Also answer general questions about how to submit feedback, anonymous feedback, categories, and complaint tracking.\n\n"
        "Return ONLY valid JSON with keys:\n"
        "{\n"
        '  "reply": "Your natural conversational reply to the user",\n'
        '  "category_name": "Matched category name or empty string",\n'
        '  "comments": "Accumulated feedback description or empty string",\n'
        '  "rating": integer 1-5 or null,\n'
        '  "name": "User name or empty string",\n'
        '  "email": "User email or empty string",\n'
        '  "is_anonymous": boolean or null,\n'
        '  "ready_for_confirmation": boolean,\n'
        '  "action": "continue" | "submit" | "cancel"\n'
        "}"
    )


class ChatbotService:
    def __init__(self, submit_callback):
        """
        submit_callback: callable(payload_dict, user_id=None) -> dict with reference_id, complaint_reference_id, etc.
        """
        self.submit_callback = submit_callback

    def handle_message(self, *, session_id: str | None, message: str, user_id=None) -> dict:
        sid = sanitize_text(session_id, 64) or str(uuid.uuid4())
        clean_msg = sanitize_text(message, 1000)
        if not clean_msg:
            return {"success": False, "error": "Message cannot be empty."}

        session_row = ChatRepository.get_or_create_session(sid, user_id=user_id)
        try:
            state = json.loads(session_row.get("collected_state_json") or "{}")
        except json.JSONDecodeError:
            state = {}

        categories = CategoryRepository.list_all(active_only=True)
        departments = DepartmentRepository.list_all(active_only=True)

        # Quick sentiment/urgency check for logging
        quick_analysis = analyze_feedback_text(rating=state.get("rating") or 3, comments=clean_msg)
        matched_cat = _detect_category_from_text(clean_msg, categories)
        cat_name = matched_cat["name"] if matched_cat else (state.get("category_name") or "")

        ChatRepository.add_message(
            session_id=sid,
            role="user",
            content=clean_msg,
            detected_category=cat_name,
            detected_sentiment=quick_analysis["sentiment"],
            is_urgent=quick_analysis["is_urgent"],
        )

        # Check if user is asking to look up an existing complaint/feedback reference ID
        ref_match = re.search(r"\b((?:CMP|FB)-\d{4}-[A-Z0-9]{4,10})\b", clean_msg.upper())
        if ref_match and any(w in clean_msg.lower() for w in ["track", "status", "check", "where", "ref"]):
            ref_id = ref_match.group(1)
            cmp_row = ComplaintRepository.get_by_reference_id(ref_id)
            if cmp_row:
                reply = (
                    f"Reference {cmp_row['reference_id']} is currently in status '{cmp_row['status']}' "
                    f"(Priority: {cmp_row['priority'].capitalize()}, Department: {cmp_row.get('department_name') or 'General'}). "
                    f"Last updated: {cmp_row['updated_at']}."
                )
            else:
                reply = f"I could not find a complaint ticket matching reference ID '{ref_id}'. Please double-check the ID or use the Track Complaint page."
            ChatRepository.add_message(session_id=sid, role="assistant", content=reply)
            return {
                "success": True,
                "session_id": sid,
                "reply": reply,
                "provider": "database-lookup",
                "state": state,
                "submitted": False,
            }

        provider_used = "fallback"
        new_interaction_id = None
        action = "continue"
        reply_text = ""

        if is_gemini_configured():
            try:
                raw, new_interaction_id = call_gemini_text(
                    prompt=clean_msg,
                    system_instruction=_build_system_prompt(categories, state),
                    previous_interaction_id=session_row.get("previous_interaction_id"),
                )
                parsed = parse_json_from_llm(raw)
                if parsed and parsed.get("reply"):
                    provider_used = "gemini"
                    reply_text = str(parsed["reply"])
                    for field in ("category_name", "comments", "name", "email"):
                        if parsed.get(field):
                            state[field] = str(parsed[field]).strip()
                    if parsed.get("rating") in (1, 2, 3, 4, 5):
                        state["rating"] = int(parsed["rating"])
                    if parsed.get("is_anonymous") is not None:
                        state["is_anonymous"] = bool(parsed["is_anonymous"])
                    if parsed.get("ready_for_confirmation") is not None:
                        state["ready_for_confirmation"] = bool(parsed["ready_for_confirmation"])
                    action = str(parsed.get("action") or "continue").lower()
            except Exception:
                provider_used = "fallback"

        if provider_used == "fallback":
            reply_text, state, action = self._fallback_converse(clean_msg, state, categories)

        submitted_result = None
        if action == "cancel":
            state = {}
            reply_text = "No problem—I have cleared this feedback draft. Feel free to start again anytime or ask a question!"
        elif action == "submit":
            valid, submission_reply, submitted_result = self._try_submit_from_state(state, categories, departments, user_id)
            if valid:
                reply_text = submission_reply
                state = {}
                ChatRepository.update_session(sid, state=state, status="submitted")
            else:
                reply_text = submission_reply

        if action != "submit" or not submitted_result:
            ChatRepository.update_session(
                sid,
                previous_interaction_id=new_interaction_id or session_row.get("previous_interaction_id"),
                state=state,
                status="active",
            )

        ChatRepository.add_message(
            session_id=sid,
            role="assistant",
            content=reply_text,
            detected_category=state.get("category_name", ""),
        )

        return {
            "success": True,
            "session_id": sid,
            "reply": reply_text,
            "provider": provider_used,
            "state": state,
            "submitted": bool(submitted_result),
            "submission": submitted_result,
        }

    def _try_submit_from_state(self, state: dict, categories: list[dict], departments: list[dict], user_id=None):
        comments = sanitize_text(state.get("comments"), 2000)
        rating = state.get("rating")
        is_anon = bool(state.get("is_anonymous", False))
        name = sanitize_text(state.get("name"), 120)
        email = sanitize_text(state.get("email"), 160)

        if not comments or len(comments) < 5:
            return False, "Before I submit, please share a short description (at least 5 characters) of your experience.", None
        if rating not in (1, 2, 3, 4, 5):
            return False, "Please provide a rating from 1 to 5 stars before I can submit.", None
        if not is_anon and (not name or not validate_email(email)):
            return False, "Please share your name and a valid email address, or reply 'anonymous' to submit anonymously.", None

        cat = _detect_category_from_text(state.get("category_name") or comments, categories)
        if not cat:
            cat = next((c for c in categories if c["slug"] == "other-issues"), categories[0] if categories else None)

        dept_id = cat.get("default_department_id") if cat else (departments[0]["id"] if departments else None)

        result = self.submit_callback(
            {
                "name": name if not is_anon else "Anonymous",
                "email": email if not is_anon else "",
                "rating": int(rating),
                "comments": comments,
                "category_id": cat["id"] if cat else None,
                "department_id": dept_id,
                "is_anonymous": is_anon,
                "source": "chatbot",
                "submission_channel": "chatbot",
            },
            user_id=user_id,
        )
        ref = result.get("reference_id")
        cmp_ref = result.get("complaint_reference_id")
        msg = f"Thank you! Your feedback has been submitted and saved (Reference ID: {ref})."
        if cmp_ref:
            msg += f" A complaint ticket ({cmp_ref}) was also created so you can track resolution progress on the Track Complaint page."
        return True, msg, result

    def _fallback_converse(self, msg: str, state: dict, categories: list[dict]) -> tuple[str, dict, str]:
        lower = msg.lower().strip()

        if lower in {"cancel", "reset", "start over", "stop"}:
            return "", {}, "cancel"

        # Handle confirmation step if draft is ready
        if state.get("ready_for_confirmation"):
            if any(w in lower for w in ["yes", "confirm", "submit", "ok", "sure", "go ahead", "proceed"]):
                return "", state, "submit"
            if any(w in lower for w in ["no", "change", "edit"]):
                state["ready_for_confirmation"] = False
                return "Sure—what would you like to change (category, comments, rating, or anonymous option)?", state, "continue"

        # General Q&A triggers when no active feedback draft exists
        if not state.get("comments") and any(
            phrase in lower for phrase in ["how do i", "how to", "how does anonymous", "categories", "track", "what is feedbackai", "help"]
        ) and not _detect_category_from_text(lower, categories):
            if "anonymous" in lower:
                return (
                    "Anonymous feedback hides your name and email completely—your record is stored as 'Anonymous' "
                    "and private details are never exposed to staff or public APIs. Want to submit anonymous feedback now?",
                    state,
                    "continue",
                )
            if "categories" in lower:
                names = ", ".join(c["name"] for c in categories)
                return f"We support these categories: {names}. Which one would you like to share feedback about?", state, "continue"
            if "track" in lower:
                return (
                    "When negative or urgent feedback is submitted, a Complaint Reference ID (e.g., CMP-2026-XXXXXX) is generated. "
                    "You can check its status anytime on the Track Complaint page or paste the reference ID here!",
                    state,
                    "continue",
                )
            return (
                "Welcome to FeedbackAI Assistant! Tell me what college experience or issue you'd like to share "
                "(for example, canteen food, classrooms, labs, hostel, or teaching), and I'll guide you step by step.",
                state,
                "continue",
            )

        # Greeting
        if lower in {"hi", "hello", "hey", "hi there", "good morning", "good evening"} and not state:
            return (
                "Hello! I'm FeedbackAI Assistant. Which college experience or facility would you like to share feedback about today?",
                state,
                "continue",
            )

        # Detect category if present
        matched_cat = _detect_category_from_text(lower, categories)
        if matched_cat and not state.get("category_name"):
            state["category_name"] = matched_cat["name"]
            state["category_slug"] = matched_cat["slug"]

        # Capture rating if user sent one
        extracted_rating = _extract_rating(lower)
        if extracted_rating:
            state["rating"] = extracted_rating

        # Capture email/name or anonymous preference
        email_match = re.search(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", msg)
        if "anonymous" in lower or "anon" == lower:
            state["is_anonymous"] = True
        elif email_match:
            found_email = email_match.group(1)
            state["email"] = found_email
            state["is_anonymous"] = False
            without_email = msg.replace(found_email, "").replace(",", " ").strip()
            if len(without_email) >= 2 and not state.get("name"):
                state["name"] = without_email[:80]
        elif state.get("rating") and state.get("is_anonymous") is None and not state.get("name") and len(msg.split()) <= 4 and not _extract_rating(lower):
            state["name"] = msg.strip()[:80]

        # Capture feedback description
        if not state.get("comments"):
            if len(msg) >= 12 and not extracted_rating:
                state["comments"] = msg
                analysis = analyze_feedback_text(rating=state.get("rating") or 3, comments=msg, category_name=state.get("category_name", ""))
                followup = ""
                if state.get("category_slug") in CATEGORY_CUES:
                    followup = " " + CATEGORY_CUES[state["category_slug"]][1]
                prefix = "I'm sorry to hear that—I can help report this issue." if analysis["sentiment"] == "negative" else "Thanks for sharing!"
                return (
                    f"{prefix} Category detected: {state.get('category_name') or 'Other Issues'}.{followup} "
                    "Please also tell me your rating from 1 to 5 stars (e.g. '2 stars').",
                    state,
                    "continue",
                )
            if state.get("category_name"):
                return (
                    f"Got it—we'll log this under {state['category_name']}. Please describe your experience or issue in a few words.",
                    state,
                    "continue",
                )
            return (
                "Which college facility or experience would you like to share feedback about (e.g., Canteen and Food, Library, Hostel Facilities, Teaching and Faculty)?",
                state,
                "continue",
            )

        # If we have comments, check if user added extra follow-up detail before rating
        if not state.get("rating"):
            if not extracted_rating and len(msg) >= 8 and msg != state["comments"] and "anonymous" not in lower:
                state["comments"] = f"{state['comments']} ({msg})"
            return "What rating would you give this experience from 1 (Poor) to 5 (Excellent)?", state, "continue"

        # Check identity / anonymous preference
        if state.get("is_anonymous") is None:
            return (
                "Would you like to submit this anonymously (reply 'anonymous'), or include your name and email (e.g., 'Riya Sharma, riya@college.edu')?",
                state,
                "continue",
            )

        if not state.get("is_anonymous") and (not state.get("name") or not validate_email(state.get("email"))):
            return "Please provide both your full name and a valid email address (or reply 'anonymous').", state, "continue"

        # Everything collected -> ask for final confirmation
        state["ready_for_confirmation"] = True
        identity = "Anonymous" if state.get("is_anonymous") else f"{state.get('name')} ({state.get('email')})"
        summary = (
            f"Please confirm your submission:\n"
            f"• Category: {state.get('category_name') or 'Other Issues'}\n"
            f"• Rating: {state['rating']}/5 Stars\n"
            f"• Feedback: {state['comments']}\n"
            f"• Submitted as: {identity}\n\n"
            "Reply 'confirm' to submit or 'cancel' to discard."
        )
        return summary, state, "continue"
