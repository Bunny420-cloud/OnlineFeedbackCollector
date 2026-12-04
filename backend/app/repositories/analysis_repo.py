import json
from datetime import datetime, timezone
from backend.app.extensions import db


class AnalysisRepository:
    @staticmethod
    def upsert(
        *,
        feedback_id: int,
        sentiment: str,
        sentiment_score: float,
        topics: list[str],
        keywords: list[str],
        priority: str,
        is_urgent: bool,
        summary: str,
        recommendation: str,
        provider: str,
        model_name: str = "",
    ):
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        existing = db.fetchone("SELECT id FROM ai_analysis WHERE feedback_id = ?", (feedback_id,))
        topics_json = json.dumps(topics)
        keywords_json = json.dumps(keywords)

        if existing:
            db.execute(
                """
                UPDATE ai_analysis
                SET sentiment = ?, sentiment_score = ?, topics_json = ?, keywords_json = ?,
                    priority = ?, is_urgent = ?, summary = ?, recommendation = ?,
                    provider = ?, model_name = ?, analyzed_at = ?
                WHERE feedback_id = ?
                """,
                (
                    sentiment,
                    float(sentiment_score),
                    topics_json,
                    keywords_json,
                    priority,
                    1 if is_urgent else 0,
                    summary,
                    recommendation,
                    provider,
                    model_name,
                    now_str,
                    feedback_id,
                ),
            )
            return existing["id"]

        return db.insert(
            """
            INSERT INTO ai_analysis (
                feedback_id, sentiment, sentiment_score, topics_json, keywords_json,
                priority, is_urgent, summary, recommendation, provider, model_name, analyzed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                feedback_id,
                sentiment,
                float(sentiment_score),
                topics_json,
                keywords_json,
                priority,
                1 if is_urgent else 0,
                summary,
                recommendation,
                provider,
                model_name,
                now_str,
            ),
        )

    @staticmethod
    def get_all_with_feedback():
        return db.fetchall(
            """
            SELECT a.*, f.rating, f.comments, f.date_submitted, f.is_anonymous,
                   c.name AS category_name, d.name AS department_name, d.code AS department_code
            FROM ai_analysis a
            JOIN feedback f ON f.id = a.feedback_id
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            ORDER BY f.id DESC
            """
        )
