from collections import defaultdict
from datetime import datetime

from backend.app.ai import build_executive_insights
from backend.app.extensions import db
from backend.app.repositories import AnalysisRepository


class AnalyticsService:
    @staticmethod
    def get_dashboard_analytics(department_id=None) -> dict:
        where_fb = "WHERE f.department_id = ?" if department_id else ""
        params_fb = (int(department_id),) if department_id else ()

        feedback_rows = db.fetchall(
            f"""
            SELECT f.id, f.rating, f.comments, f.date_submitted, f.category_id, f.department_id,
                   c.name AS category_name, d.name AS department_name, d.code AS department_code,
                   a.sentiment, a.priority AS ai_priority, a.is_urgent, a.topics_json, a.summary
            FROM feedback f
            LEFT JOIN feedback_categories c ON f.category_id = c.id
            LEFT JOIN departments d ON f.department_id = d.id
            LEFT JOIN ai_analysis a ON a.feedback_id = f.id
            {where_fb}
            ORDER BY f.id DESC
            """,
            params_fb,
        )

        where_cmp = "WHERE cmp.department_id = ?" if department_id else ""
        complaint_rows = db.fetchall(
            f"""
            SELECT cmp.*, c.name AS category_name, d.name AS department_name
            FROM complaints cmp
            LEFT JOIN feedback_categories c ON cmp.category_id = c.id
            LEFT JOIN departments d ON cmp.department_id = d.id
            {where_cmp}
            """,
            params_fb,
        )

        total_feedback = len(feedback_rows)
        avg_rating = round(sum(r["rating"] for r in feedback_rows) / total_feedback, 2) if total_feedback else 0.0

        rating_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}
        dept_map = defaultdict(lambda: {"count": 0, "rating_sum": 0, "negative": 0})
        monthly_map = defaultdict(int)
        weekly_map = defaultdict(int)

        for r in feedback_rows:
            rating = int(r["rating"])
            if rating in rating_counts:
                rating_counts[rating] += 1

            sent = (r.get("sentiment") or ("positive" if rating >= 4 else "negative" if rating <= 2 else "neutral")).lower()
            if sent not in sentiment_counts:
                sent = "neutral"
            sentiment_counts[sent] += 1

            dname = r.get("department_name") or "General Administration"
            dept_map[dname]["count"] += 1
            dept_map[dname]["rating_sum"] += rating
            if sent == "negative":
                dept_map[dname]["negative"] += 1

            raw_dt = str(r.get("date_submitted") or "")[:10]
            if len(raw_dt) == 10:
                monthly_map[raw_dt[:7]] += 1
                try:
                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d")
                    iso_year, iso_week, _ = dt_obj.isocalendar()
                    weekly_map[f"{iso_year}-W{iso_week:02d}"] += 1
                except ValueError:
                    pass

        positive_pct = round((sentiment_counts["positive"] / total_feedback) * 100, 1) if total_feedback else 0.0
        negative_pct = round((sentiment_counts["negative"] / total_feedback) * 100, 1) if total_feedback else 0.0
        neutral_pct = round((sentiment_counts["neutral"] / total_feedback) * 100, 1) if total_feedback else 0.0

        pending_complaints = sum(1 for c in complaint_rows if c["status"] not in ("Resolved", "Rejected"))
        resolved_complaints = sum(1 for c in complaint_rows if c["status"] == "Resolved")
        critical_complaints = sum(1 for c in complaint_rows if c["priority"] == "critical" and c["status"] not in ("Resolved", "Rejected"))

        complaint_status_counts = {}
        category_complaint_counts = defaultdict(int)
        for c in complaint_rows:
            st = c["status"]
            complaint_status_counts[st] = complaint_status_counts.get(st, 0) + 1
            cname = c.get("category_name") or "Other Issues"
            category_complaint_counts[cname] += 1

        dept_stats = [
            {
                "name": name,
                "count": info["count"],
                "avg_rating": round(info["rating_sum"] / info["count"], 2) if info["count"] else 0.0,
                "negative_count": info["negative"],
            }
            for name, info in sorted(dept_map.items(), key=lambda x: x[1]["count"], reverse=True)
        ]

        analyzed_records = AnalysisRepository.get_all_with_feedback()
        if department_id:
            analyzed_records = [r for r in analyzed_records if r.get("department_id") == int(department_id)]
        insights = build_executive_insights(analyzed_records, dept_stats)

        return {
            "kpis": {
                "total_feedback": total_feedback,
                "avg_rating": avg_rating,
                "positive_pct": positive_pct,
                "negative_pct": negative_pct,
                "neutral_pct": neutral_pct,
                "five_star_reviews": rating_counts[5],
                "one_star_reviews": rating_counts[1],
                "pending_complaints": pending_complaints,
                "resolved_complaints": resolved_complaints,
                "critical_complaints": critical_complaints,
                "total_complaints": len(complaint_rows),
            },
            "charts": {
                "rating_distribution": rating_counts,
                "sentiment_distribution": sentiment_counts,
                "department_comparison": dept_stats,
                "category_complaints": [
                    {"category": k, "count": v}
                    for k, v in sorted(category_complaint_counts.items(), key=lambda x: x[1], reverse=True)
                ],
                "weekly_trends": [{"period": k, "count": weekly_map[k]} for k in sorted(weekly_map.keys())[-12:]],
                "monthly_trends": [{"period": k, "count": monthly_map[k]} for k in sorted(monthly_map.keys())[-12:]],
                "complaint_status_stats": complaint_status_counts,
            },
            "insights": insights,
        }
