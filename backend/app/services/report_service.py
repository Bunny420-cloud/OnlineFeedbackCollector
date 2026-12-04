import csv
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.app.repositories import FeedbackRepository
from backend.app.services.analytics_service import AnalyticsService


class ReportService:
    @staticmethod
    def generate_csv() -> tuple[str, str]:
        rows = FeedbackRepository.list_all_for_export()
        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
        writer.writerow([
            "ID",
            "Reference ID",
            "Name",
            "Email",
            "Rating",
            "Category",
            "Department",
            "Sentiment",
            "Priority",
            "Complaint Ref",
            "Complaint Status",
            "Comments",
            "Date Submitted",
            "Source",
        ])

        for r in rows:
            is_anon = bool(r.get("is_anonymous"))
            writer.writerow([
                r["id"],
                r.get("reference_id") or "",
                "Anonymous" if is_anon else r["name"],
                "Redacted" if is_anon else r["email"],
                r["rating"],
                r.get("category_name") or "Other Issues",
                r.get("department_name") or "General Administration",
                r.get("sentiment") or "",
                r.get("ai_priority") or "",
                r.get("complaint_reference_id") or "",
                r.get("complaint_status") or "",
                r["comments"],
                r["date_submitted"],
                r.get("source") or "web",
            ])

        content = output.getvalue()
        output.close()
        filename = f"feedbackai_export_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
        return content, filename

    @staticmethod
    def generate_pdf() -> tuple[bytes, str]:
        analytics = AnalyticsService.get_dashboard_analytics()
        kpis = analytics["kpis"]
        dept_stats = analytics["charts"]["department_comparison"]
        insights = analytics["insights"]
        rows = FeedbackRepository.list_all_for_export()[-25:][::-1]

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=36, bottomMargin=36, leftMargin=36, rightMargin=36)
        styles = getSampleStyleSheet()
        elements = []

        elements.append(Paragraph("FeedbackAI — Executive Analytics & Feedback Report", styles["Title"]))
        elements.append(
            Paragraph(f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"])
        )
        elements.append(Spacer(1, 14))

        # KPI Summary Table
        kpi_data = [
            ["Total Submissions", str(kpis["total_feedback"]), "Average Rating", f"{kpis['avg_rating']} / 5.0"],
            ["Positive Feedback", f"{kpis['positive_pct']}%", "Negative Feedback", f"{kpis['negative_pct']}%"],
            ["Pending Complaints", str(kpis["pending_complaints"]), "Resolved Complaints", str(kpis["resolved_complaints"])],
            ["Critical Complaints", str(kpis["critical_complaints"]), "5-Star Reviews", str(kpis["five_star_reviews"])],
        ]
        kpi_table = Table(kpi_data, colWidths=[130, 110, 130, 110])
        kpi_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.append(kpi_table)
        elements.append(Spacer(1, 16))

        # AI Executive Summary
        elements.append(Paragraph("AI Executive Summary", styles["Heading2"]))
        elements.append(Paragraph(insights.get("executive_summary", ""), styles["Normal"]))
        elements.append(Spacer(1, 10))

        if insights.get("recommendations"):
            elements.append(Paragraph("Actionable Recommendations", styles["Heading3"]))
            for rec in insights["recommendations"]:
                elements.append(Paragraph(f"• {rec}", styles["Normal"]))
            elements.append(Spacer(1, 12))

        # Department Performance Table
        if dept_stats:
            elements.append(Paragraph("Department Breakdown", styles["Heading2"]))
            dept_data = [["Department", "Submissions", "Avg Rating", "Negative Count"]]
            for d in dept_stats[:12]:
                dept_data.append([d["name"], str(d["count"]), f"{d['avg_rating']}/5", str(d["negative_count"])])
            dt = Table(dept_data, colWidths=[220, 90, 90, 100])
            dt.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ])
            )
            elements.append(dt)
            elements.append(Spacer(1, 16))

        # Recent Feedback Records
        elements.append(Paragraph("Recent Feedback Records (Latest 25)", styles["Heading2"]))
        fb_data = [["Ref ID", "Submitter", "Category", "Rating", "Sentiment", "Status"]]
        for r in rows:
            is_anon = bool(r.get("is_anonymous"))
            fb_data.append([
                r.get("reference_id") or f"#{r['id']}",
                "Anonymous" if is_anon else r["name"][:18],
                (r.get("category_name") or "Other")[:20],
                f"{r['rating']}/5",
                (r.get("sentiment") or "-").capitalize(),
                r.get("complaint_status") or "Logged",
            ])
        ft = Table(fb_data, colWidths=[95, 95, 115, 55, 70, 80])
        ft.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 4),
            ])
        )
        elements.append(ft)

        doc.build(elements)
        pdf_bytes = buffer.getvalue()
        buffer.close()
        filename = f"feedbackai_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.pdf"
        return pdf_bytes, filename
