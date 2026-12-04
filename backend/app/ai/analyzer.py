import json
import re
from collections import Counter

from backend.app.ai.provider import call_gemini_text, get_gemini_model, is_gemini_configured, parse_json_from_llm
from backend.app.repositories import AnalysisRepository

TOPIC_LEXICON = {
    "food quality": ["food", "canteen", "meal", "lunch", "breakfast", "taste", "stale", "hygiene", "mess", "snack"],
    "cleanliness": ["clean", "dirty", "hygiene", "washroom", "toilet", "sanitation", "dust", "garbage", "pest"],
    "teaching": ["teach", "faculty", "professor", "lecturer", "class", "syllabus", "explain", "mentor", "notes"],
    "infrastructure": ["wifi", "wi-fi", "internet", "network", "building", "ac", "fan", "water", "power", "electricity", "elevator"],
    "classrooms": ["classroom", "bench", "projector", "board", "seat", "ac", "ventilation", "mic"],
    "laboratories": ["lab", "laboratory", "computer", "equipment", "instrument", "software", "pc", "system"],
    "library": ["library", "book", "books", "journal", "quiet", "reading room", "wifi"],
    "hostel": ["hostel", "room", "warden", "water", "mess", "laundry", "curfew", "bed"],
    "transportation": ["bus", "transport", "driver", "route", "late", "shuttle", "parking"],
    "placements": ["placement", "internship", "training", "interview", "resume", "company", "recruiter"],
    "events": ["event", "fest", "workshop", "hackathon", "seminar", "club", "cultural"],
}

NEGATIVE_WORDS = {
    "poor", "bad", "worst", "terrible", "horrible", "awful", "slow", "broken", "dirty",
    "unhygienic", "late", "delay", "rude", "issue", "problem", "complaint", "pathetic",
    "unacceptable", "stale", "crowded", "noisy", "fail", "failed", "missing", "outage", "down",
}

POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "awesome", "clean", "helpful", "fast",
    "responsive", "supportive", "loved", "love", "best", "smooth", "crisp", "neat",
    "fantastic", "outstanding", "useful", "improved", "well", "wonderful",
}

URGENT_WORDS = {
    "urgent", "emergency", "critical", "unsafe", "hazard", "sick", "poisoning", "fire",
    "shock", "leak", "harassment", "broken", "no water", "no electricity", "power outage",
    "immediately", "asap", "danger", "injury",
}

ANALYZER_SYSTEM_PROMPT = (
    "You are a precision feedback intelligence engine for a Smart College Feedback Management System. "
    "Analyze the provided user feedback and return ONLY valid JSON with these exact keys:\n"
    "- sentiment: 'positive' | 'neutral' | 'negative'\n"
    "- sentiment_score: float from -1.0 to 1.0\n"
    "- topics: array of 1 to 4 concise topic strings (e.g. 'food quality', 'cleanliness', 'teaching')\n"
    "- keywords: array of 2 to 6 key phrases from the feedback\n"
    "- priority: 'low' | 'medium' | 'high' | 'critical'\n"
    "- is_urgent: boolean\n"
    "- summary: 1-2 sentence factual summary of the feedback\n"
    "- recommendation: 1 concise actionable recommendation for administration/staff\n"
    "Do not invent facts not present in the feedback."
)


def _heuristic_analyze(rating: int, comments: str, category_name: str = "", suggestions: str = "") -> dict:
    full_text = f"{comments} {suggestions}".strip()
    lower = full_text.lower()
    tokens = set(re.findall(r"[a-zA-Z0-9-]+", lower))

    pos_hits = len(tokens & POSITIVE_WORDS)
    neg_hits = len(tokens & NEGATIVE_WORDS)
    is_urgent = any(term in lower for term in URGENT_WORDS)

    if rating >= 4 and neg_hits <= pos_hits:
        sentiment = "positive"
        score = min(1.0, 0.45 + 0.15 * (rating - 3) + 0.08 * pos_hits - 0.05 * neg_hits)
    elif rating <= 2 or neg_hits > pos_hits + 1:
        sentiment = "negative"
        score = max(-1.0, -0.45 - 0.15 * (3 - min(rating, 3)) - 0.08 * neg_hits + 0.05 * pos_hits)
    elif rating == 3 and neg_hits > pos_hits:
        sentiment = "negative"
        score = -0.25
    else:
        sentiment = "neutral"
        score = 0.05 if pos_hits >= neg_hits else -0.05

    topics = []
    for topic, cues in TOPIC_LEXICON.items():
        if any(cue in lower for cue in cues):
            topics.append(topic)
    if not topics and category_name:
        topics = [category_name.lower()]
    elif not topics:
        topics = ["general feedback"]

    words = [w for w in re.findall(r"[a-zA-Z]{4,}", lower) if w not in {"this", "that", "with", "from", "have", "they", "were", "about", "very"}]
    keywords = [w for w, _ in Counter(words).most_common(5)]

    if is_urgent or (rating == 1 and neg_hits >= 2):
        priority = "critical"
    elif rating == 1 or (rating == 2 and neg_hits >= 1):
        priority = "high"
    elif rating <= 3 or sentiment == "negative":
        priority = "medium"
    else:
        priority = "low"

    cat_label = category_name or "campus services"
    snippet = comments.strip()[:140]
    if len(comments.strip()) > 140:
        snippet += "..."

    if sentiment == "negative":
        summary = f"Negative ({rating}/5) feedback on {cat_label}: \"{snippet}\""
        recommendation = f"Assign to {cat_label} staff for root-cause inspection and follow-up ({priority} priority)."
    elif sentiment == "positive":
        summary = f"Positive ({rating}/5) feedback praising {cat_label}: \"{snippet}\""
        recommendation = f"Acknowledge positive performance in {cat_label} and sustain current standards."
    else:
        summary = f"Neutral ({rating}/5) observation regarding {cat_label}: \"{snippet}\""
        recommendation = f"Review {cat_label} notes for incremental service improvements."

    return {
        "sentiment": sentiment,
        "sentiment_score": round(float(score), 2),
        "topics": topics[:4],
        "keywords": keywords[:6],
        "priority": priority,
        "is_urgent": bool(is_urgent),
        "summary": summary,
        "recommendation": recommendation,
        "provider": "heuristic",
        "model_name": "",
    }


def analyze_feedback_text(
    *,
    rating: int,
    comments: str,
    category_name: str = "",
    department_name: str = "",
    suggestions: str = "",
) -> dict:
    """
    Runs AI sentiment, topic, priority, summary & recommendation analysis.
    Uses Gemini API when GEMINI_API_KEY is configured, otherwise deterministic heuristic fallback.
    """
    fallback = _heuristic_analyze(rating, comments, category_name, suggestions)

    if not is_gemini_configured():
        return fallback

    prompt = (
        f"Category: {category_name or 'General'}\n"
        f"Department: {department_name or 'General'}\n"
        f"Rating: {rating}/5\n"
        f"Comments: {comments}\n"
        f"Suggestions: {suggestions or 'None'}"
    )
    try:
        raw, _ = call_gemini_text(prompt=prompt, system_instruction=ANALYZER_SYSTEM_PROMPT)
        parsed = parse_json_from_llm(raw)
        if not parsed:
            return fallback

        sentiment = str(parsed.get("sentiment", fallback["sentiment"])).lower()
        if sentiment not in ("positive", "neutral", "negative"):
            sentiment = fallback["sentiment"]

        priority = str(parsed.get("priority", fallback["priority"])).lower()
        if priority not in ("low", "medium", "high", "critical"):
            priority = fallback["priority"]

        topics = parsed.get("topics")
        if not isinstance(topics, list) or not topics:
            topics = fallback["topics"]

        keywords = parsed.get("keywords")
        if not isinstance(keywords, list):
            keywords = fallback["keywords"]

        return {
            "sentiment": sentiment,
            "sentiment_score": round(float(parsed.get("sentiment_score", fallback["sentiment_score"])), 2),
            "topics": [str(t)[:60] for t in topics[:4]],
            "keywords": [str(k)[:40] for k in keywords[:6]],
            "priority": priority,
            "is_urgent": bool(parsed.get("is_urgent", fallback["is_urgent"])),
            "summary": str(parsed.get("summary") or fallback["summary"])[:500],
            "recommendation": str(parsed.get("recommendation") or fallback["recommendation"])[:500],
            "provider": "gemini",
            "model_name": get_gemini_model(),
        }
    except Exception:
        return fallback


def analyze_and_store_feedback(
    *,
    feedback_id: int,
    rating: int,
    comments: str,
    category_name: str = "",
    department_name: str = "",
    suggestions: str = "",
) -> dict:
    result = analyze_feedback_text(
        rating=rating,
        comments=comments,
        category_name=category_name,
        department_name=department_name,
        suggestions=suggestions,
    )
    AnalysisRepository.upsert(feedback_id=feedback_id, **result)
    return result


def build_executive_insights(records: list[dict], dept_stats: list[dict]) -> dict:
    """
    Aggregates real DB feedback + AI analysis into executive summaries,
    recurring topic trends, negative alerts, and actionable recommendations.
    """
    if not records:
        return {
            "executive_summary": "No feedback records have been analyzed yet. Submit feedback or run AI analysis to generate insights.",
            "top_topics": [],
            "negative_alerts": [],
            "recommendations": [],
            "provider": "none",
        }

    topic_counter = Counter()
    negative_items = []
    critical_items = []
    pos = neg = neu = 0

    for rec in records:
        sent = (rec.get("sentiment") or "neutral").lower()
        if sent == "positive":
            pos += 1
        elif sent == "negative":
            neg += 1
            negative_items.append(rec)
        else:
            neu += 1

        if (rec.get("priority") or "").lower() in ("high", "critical") or rec.get("is_urgent"):
            critical_items.append(rec)

        try:
            topics = json.loads(rec.get("topics_json") or "[]")
            for t in topics:
                topic_counter[str(t).lower()] += 1
        except Exception:
            pass

    top_topics = [{"topic": k, "count": v} for k, v in topic_counter.most_common(8)]
    total = len(records)
    avg_rating = round(sum(r.get("rating", 0) for r in records) / total, 2)

    negative_alerts = [
        {
            "feedback_id": r.get("feedback_id") or r.get("id"),
            "category": r.get("category_name") or "General",
            "department": r.get("department_name") or "General",
            "priority": r.get("priority") or "medium",
            "rating": r.get("rating"),
            "summary": r.get("summary") or r.get("comments", "")[:140],
        }
        for r in critical_items[:6]
    ]

    # Build real data-backed baseline recommendations
    recommendations = []
    lowest_depts = sorted([d for d in dept_stats if d["count"] > 0], key=lambda x: x["avg_rating"])
    for dept in lowest_depts[:3]:
        if dept["avg_rating"] < 4.0:
            recommendations.append(
                f"Prioritize {dept['name']} (avg {dept['avg_rating']}/5 across {dept['count']} submissions) — review open complaints and assign department leads."
            )
    if top_topics:
        recommendations.append(
            f"Address top recurring topic '{top_topics[0]['topic']}' ({top_topics[0]['count']} mentions) with targeted quality audits."
        )
    if not recommendations:
        recommendations.append("Continue monitoring incoming submissions and maintain fast complaint resolution SLAs.")

    baseline_summary = (
        f"Across {total} analyzed submissions, the average rating is {avg_rating}/5.0 "
        f"({pos} positive, {neu} neutral, {neg} negative). "
        f"There are {len(critical_items)} high/critical priority items flagged for immediate review."
    )

    if is_gemini_configured():
        sample_lines = [
            f"- [{r.get('category_name') or 'General'} | {r.get('rating')}/5 | {r.get('sentiment')}] {r.get('summary') or r.get('comments', '')[:120]}"
            for r in records[:15]
        ]
        prompt = (
            f"Metrics: total={total}, avg_rating={avg_rating}, positive={pos}, neutral={neu}, negative={neg}, critical={len(critical_items)}.\n"
            f"Top topics: {top_topics[:5]}\n"
            f"Recent analyzed feedback:\n" + "\n".join(sample_lines) + "\n\n"
            "Return JSON with keys: 'executive_summary' (2-3 sentences based strictly on the metrics) "
            "and 'recommendations' (array of 3 concise actionable steps)."
        )
        try:
            raw, _ = call_gemini_text(
                prompt=prompt,
                system_instruction="You summarize real college feedback analytics accurately without inventing numbers or claims.",
            )
            parsed = parse_json_from_llm(raw)
            if parsed and parsed.get("executive_summary"):
                recs = parsed.get("recommendations")
                return {
                    "executive_summary": str(parsed["executive_summary"]),
                    "top_topics": top_topics,
                    "negative_alerts": negative_alerts,
                    "recommendations": [str(x) for x in recs[:5]] if isinstance(recs, list) and recs else recommendations,
                    "provider": "gemini",
                }
        except Exception:
            pass

    return {
        "executive_summary": baseline_summary,
        "top_topics": top_topics,
        "negative_alerts": negative_alerts,
        "recommendations": recommendations,
        "provider": "heuristic",
    }
