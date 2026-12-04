import json
from datetime import datetime, timezone
from backend.app.extensions import db


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class ChatRepository:
    @staticmethod
    def get_or_create_session(session_id: str, user_id=None):
        row = db.fetchone("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))
        if row:
            return row
        now = _now()
        db.execute(
            """
            INSERT INTO chat_sessions (id, user_id, previous_interaction_id, collected_state_json, status, created_at, updated_at)
            VALUES (?, ?, NULL, '{}', 'active', ?, ?)
            """,
            (session_id, user_id, now, now),
        )
        return db.fetchone("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))

    @staticmethod
    def update_session(session_id: str, *, previous_interaction_id=None, state: dict | None = None, status: str | None = None):
        updates = ["updated_at = ?"]
        params = [_now()]
        if previous_interaction_id is not None:
            updates.append("previous_interaction_id = ?")
            params.append(previous_interaction_id)
        if state is not None:
            updates.append("collected_state_json = ?")
            params.append(json.dumps(state))
        if status is not None:
            updates.append("status = ?")
            params.append(status)
        params.append(session_id)
        db.execute(f"UPDATE chat_sessions SET {', '.join(updates)} WHERE id = ?", tuple(params))

    @staticmethod
    def add_message(
        *,
        session_id: str,
        role: str,
        content: str,
        detected_category: str = "",
        detected_sentiment: str = "",
        is_urgent: bool = False,
    ):
        return db.insert(
            """
            INSERT INTO chat_messages (
                session_id, role, content, detected_category, detected_sentiment, is_urgent, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, role, content, detected_category, detected_sentiment, 1 if is_urgent else 0, _now()),
        )

    @staticmethod
    def get_messages(session_id: str, limit: int = 30):
        return db.fetchall(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC LIMIT ?",
            (session_id, limit),
        )
