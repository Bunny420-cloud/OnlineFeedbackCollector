from datetime import datetime, timezone
from backend.app.extensions import db


class FeedbackRepository:
    @staticmethod
    def create(
        *,
        name: str,
        email: str,
        rating: int,
        comments: str,
        reference_id: str,
        source: str = "web",
        submission_channel: str = "web",
        user_id=None,
        category_id=None,
        department_id=None,
        suggestions: str = "",
        is_anonymous: bool = False,
    ) -> tuple[int, str]:
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        stored_name = "Anonymous" if is_anonymous else name.strip()
        stored_email = "anonymous@redacted.local" if is_anonymous else email.strip()
        feedback_id = db.insert(
            """
            INSERT INTO feedback (
                name, email, rating, comments, date_submitted, source,
                user_id, category_id, department_id, suggestions,
                is_anonymous, reference_id, submission_channel
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stored_name,
                stored_email,
                int(rating),
                comments.strip(),
                now_str,
                source,
                user_id,
                category_id,
                department_id,
                (suggestions or "").strip(),
                1 if is_anonymous else 0,
                reference_id,
                submission_channel,
            ),
        )
        return feedback_id, now_str

    @staticmethod
    def get_by_id(feedback_id: int):
        return db.fetchone(
            """
            SELECT f.*,
                   c.name AS category_name, c.slug AS category_slug,
                   d.name AS department_name, d.code AS department_code,
                   a.sentiment, a.sentiment_score, a.topics_json, a.keywords_json,
                   a.priority AS ai_priority, a.is_urgent, a.summary AS ai_summary,
                   a.recommendation AS ai_recommendation, a.provider AS ai_provider,
                   cmp.reference_id AS complaint_reference_id, cmp.status AS complaint_status,
                   cmp.priority AS complaint_priority, cmp.assigned_staff_id
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            LEFT JOIN complaints cmp ON cmp.feedback_id = f.id
            WHERE f.id = ?
            """,
            (feedback_id,),
        )

    @staticmethod
    def get_by_reference_id(reference_id: str):
        return db.fetchone(
            """
            SELECT f.*,
                   c.name AS category_name,
                   d.name AS department_name, d.code AS department_code,
                   a.sentiment, a.priority AS ai_priority, a.summary AS ai_summary,
                   cmp.reference_id AS complaint_reference_id, cmp.status AS complaint_status
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            LEFT JOIN complaints cmp ON cmp.feedback_id = f.id
            WHERE UPPER(f.reference_id) = UPPER(?)
            """,
            (reference_id.strip(),),
        )

    @staticmethod
    def list_filtered(
        *,
        search: str = "",
        rating=None,
        category_id=None,
        department_id=None,
        sentiment: str = "",
        status: str = "",
        source: str = "",
        date_from: str = "",
        date_to: str = "",
        user_id=None,
        user_email: str = "",
        limit: int = 50,
        offset: int = 0,
    ):
        conditions = []
        params = []

        if search:
            like = f"%{search.strip().lower()}%"
            conditions.append(
                "(LOWER(f.name) LIKE ? OR LOWER(f.comments) LIKE ? OR LOWER(COALESCE(f.reference_id, '')) LIKE ?)"
            )
            params.extend([like, like, like])
        if rating:
            conditions.append("f.rating = ?")
            params.append(int(rating))
        if category_id:
            conditions.append("f.category_id = ?")
            params.append(int(category_id))
        if department_id:
            conditions.append("f.department_id = ?")
            params.append(int(department_id))
        if sentiment:
            conditions.append("LOWER(COALESCE(a.sentiment, '')) = ?")
            params.append(sentiment.strip().lower())
        if status:
            conditions.append("COALESCE(cmp.status, '') = ?")
            params.append(status.strip())
        if source:
            conditions.append("LOWER(COALESCE(f.source, 'web')) = ?")
            params.append(source.strip().lower())
        if date_from:
            conditions.append("SUBSTR(CAST(f.date_submitted AS TEXT), 1, 10) >= ?")
            params.append(date_from.strip())
        if date_to:
            conditions.append("SUBSTR(CAST(f.date_submitted AS TEXT), 1, 10) <= ?")
            params.append(date_to.strip())
        if user_id and user_email:
            conditions.append("(f.user_id = ? OR (f.is_anonymous = 0 AND LOWER(f.email) = LOWER(?)))")
            params.extend([int(user_id), user_email.strip()])
        elif user_id:
            conditions.append("f.user_id = ?")
            params.append(int(user_id))

        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        count_row = db.fetchone(
            f"""
            SELECT COUNT(*) AS total
            FROM feedback f
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            LEFT JOIN complaints cmp ON cmp.feedback_id = f.id
            {where_sql}
            """,
            tuple(params),
        )
        total = int(count_row["total"]) if count_row else 0

        rows = db.fetchall(
            f"""
            SELECT f.*,
                   c.name AS category_name, c.slug AS category_slug,
                   d.name AS department_name, d.code AS department_code,
                   a.sentiment, a.sentiment_score, a.topics_json, a.keywords_json,
                   a.priority AS ai_priority, a.is_urgent, a.summary AS ai_summary,
                   a.recommendation AS ai_recommendation, a.provider AS ai_provider,
                   cmp.reference_id AS complaint_reference_id, cmp.status AS complaint_status,
                   cmp.priority AS complaint_priority
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            LEFT JOIN complaints cmp ON cmp.feedback_id = f.id
            {where_sql}
            ORDER BY f.id DESC
            LIMIT ? OFFSET ?
            """,
            tuple(params) + (int(limit), int(offset)),
        )
        return rows, total

    @staticmethod
    def list_all_for_export():
        return db.fetchall(
            """
            SELECT f.*,
                   c.name AS category_name,
                   d.name AS department_name,
                   a.sentiment, a.priority AS ai_priority, a.summary AS ai_summary,
                   cmp.reference_id AS complaint_reference_id, cmp.status AS complaint_status
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            LEFT JOIN complaints cmp ON cmp.feedback_id = f.id
            ORDER BY f.id ASC
            """
        )

    @staticmethod
    def list_unanalyzed():
        return db.fetchall(
            """
            SELECT f.*, c.name AS category_name, d.name AS department_name
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            WHERE a.id IS NULL
            ORDER BY f.id ASC
            """
        )
