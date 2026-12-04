import json
import os
import sqlite3
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.app import create_app
from backend.app.extensions import db, rate_limiter
from backend.app.repositories import ComplaintRepository, DepartmentRepository, FeedbackRepository, UserRepository


@pytest.fixture()
def app_client():
    temp_dir = tempfile.TemporaryDirectory()
    test_db = os.path.join(temp_dir.name, "test_feedbackai.db")

    # Pre-seed a legacy feedback table to verify non-destructive migration preserves existing rows
    conn = sqlite3.connect(test_db)
    conn.execute(
        """
        CREATE TABLE feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comments TEXT NOT NULL,
            date_submitted TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        "INSERT INTO feedback (name, email, rating, comments, date_submitted) VALUES (?, ?, ?, ?, ?)",
        ("Legacy Student", "legacy@college.edu", 4, "Legacy record preserved across migration.", "2026-08-11 10:00:00"),
    )
    conn.commit()
    conn.close()

    with patch.dict(
        os.environ,
        {
            "ADMIN_USERNAME": "admin_test",
            "ADMIN_EMAIL": "admin@college.edu",
            "ADMIN_PASSWORD": "AdminPassword123",
            "GEMINI_API_KEY": "",
            "API_ACCESS_KEY": "",
        },
    ):
        app = create_app(
            "testing",
            {
                "DATABASE_NAME": test_db,
                "DATABASE_URL": "",
                "ADMIN_USERNAME": "admin_test",
                "ADMIN_EMAIL": "admin@college.edu",
                "ADMIN_PASSWORD": "AdminPassword123",
            },
        )
        with app.test_client() as client:
            yield app, client

    temp_dir.cleanup()


def _login(client, username, password):
    return client.post(
        "/login",
        data=json.dumps({"username": username, "password": password}),
        content_type="application/json",
    )


def test_legacy_migration_preserves_data(app_client):
    app, client = app_client
    with app.app_context():
        rows, total = FeedbackRepository.list_filtered()
        assert total == 1
        assert rows[0]["name"] == "Legacy Student"
        assert rows[0]["reference_id"].startswith("FB-")


def test_public_pages_and_health(app_client):
    _, client = app_client
    home = client.get("/")
    assert home.status_code == 200
    assert "no-store" in home.headers.get("Cache-Control", "")
    assert client.get("/portal").status_code == 200
    assert client.get("/assistant").status_code == 200
    assert client.get("/track").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/favicon.ico").status_code == 204

    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.get_json()
    assert data["db_connected"] is True


def test_prelogin_email_submission_visible_on_profile_and_chat_history(app_client):
    _, client = app_client

    # Submit non-anonymous feedback before logging in
    sub = client.post(
        "/submit-feedback",
        data=json.dumps({
            "name": "Riya Prelogin",
            "email": "riya.pre@college.edu",
            "rating": 5,
            "comments": "Submitted before signing in.",
        }),
        content_type="application/json",
    )
    assert sub.status_code == 201
    ref_id = sub.get_json()["reference_id"]

    # Register with same email -> profile should show pre-login submission
    reg = client.post(
        "/register",
        data={
            "full_name": "Riya Prelogin",
            "username": "riya_pre",
            "email": "riya.pre@college.edu",
            "password": "StudentPass123",
        },
        follow_redirects=False,
    )
    assert reg.status_code == 302
    profile_page = client.get("/profile")
    assert profile_page.status_code == 200
    assert ref_id.encode() in profile_page.data

    # Chat message persists in DB and can be hydrated via /api/chat/history
    chat_res = client.post(
        "/api/chat",
        data=json.dumps({"message": "How do I submit feedback?"}),
        content_type="application/json",
    )
    sid = chat_res.get_json()["session_id"]
    hist = client.get(f"/api/chat/history?session_id={sid}")
    assert hist.status_code == 200
    assert len(hist.get_json()["messages"]) == 2


def test_student_registration_and_rbac_protection(app_client):
    _, client = app_client

    # Unauthorized admin/staff access blocked
    assert client.get("/admin-dashboard").status_code == 302
    assert client.get("/api/admin/analytics").status_code == 401

    # Register student
    reg = client.post(
        "/register",
        data={
            "full_name": "Riya Sharma",
            "username": "riya_stu",
            "email": "riya@college.edu",
            "password": "StudentPass123",
        },
        follow_redirects=False,
    )
    assert reg.status_code == 302

    # Student cannot access admin routes
    assert client.get("/api/admin/analytics").status_code == 403
    assert client.get("/admin/staff").status_code == 302
    assert client.get("/profile").status_code == 200


def test_feedback_submission_ai_analysis_and_anonymous_privacy(app_client):
    app, client = app_client

    # Submit negative anonymous feedback
    resp = client.post(
        "/submit-feedback",
        data=json.dumps(
            {
                "name": "Hidden Identity",
                "email": "secret@college.edu",
                "is_anonymous": True,
                "rating": 1,
                "category": "canteen-food",
                "comments": "Urgent: Canteen food quality is poor and unhygienic today.",
                "suggestions": "Inspect kitchen immediately.",
            }
        ),
        content_type="application/json",
    )
    assert resp.status_code == 201
    res_data = resp.get_json()
    assert res_data["success"] is True
    assert res_data["reference_id"].startswith("FB-")
    assert res_data["complaint_reference_id"].startswith("CMP-")
    assert res_data["analysis"]["sentiment"] == "negative"
    assert res_data["analysis"]["priority"] in ("high", "critical")

    # Public API must NEVER expose emails or anonymous names
    pub_api = client.get("/api/feedback")
    assert pub_api.status_code == 200
    items = pub_api.get_json()["feedback"]
    anon_item = next(i for i in items if i["reference_id"] == res_data["reference_id"])
    assert anon_item["name"] == "Anonymous"
    assert "email" not in anon_item

    # Track complaint publicly without exposing PII
    track = client.get(f"/api/complaints/{res_data['complaint_reference_id']}")
    assert track.status_code == 200
    assert track.get_json()["complaint"]["status"] == "Submitted"


def test_chatbot_conversational_submission_and_gemini_mock(app_client):
    app, client = app_client

    # Step 1: Natural-language complaint
    r1 = client.post(
        "/api/chat",
        data=json.dumps({"message": "The college canteen food quality is very poor."}),
        content_type="application/json",
    )
    assert r1.status_code == 200
    d1 = r1.get_json()
    sid = d1["session_id"]
    assert "canteen" in d1["reply"].lower() or "food" in d1["reply"].lower()

    # Step 2: Rating
    r2 = client.post(
        "/api/chat",
        data=json.dumps({"session_id": sid, "message": "2 stars"}),
        content_type="application/json",
    )
    assert r2.status_code == 200

    # Step 3: Anonymous choice -> triggers confirmation
    r3 = client.post(
        "/api/chat",
        data=json.dumps({"session_id": sid, "message": "anonymous"}),
        content_type="application/json",
    )
    assert r3.status_code == 200
    assert "confirm" in r3.get_json()["reply"].lower()

    # Step 4: Confirm submission -> saves to DB
    r4 = client.post(
        "/api/chat",
        data=json.dumps({"session_id": sid, "message": "confirm"}),
        content_type="application/json",
    )
    assert r4.status_code == 200
    d4 = r4.get_json()
    assert d4["submitted"] is True
    assert d4["submission"]["reference_id"].startswith("FB-")

    # Verify mocked Gemini provider path
    mock_interaction = SimpleNamespace(
        id="int_gemini_1",
        output_text=json.dumps(
            {
                "reply": "I can help report that hostel issue. Could you rate it 1 to 5?",
                "category_name": "Hostel Facilities",
                "comments": "No water in Hostel A",
                "rating": None,
                "name": "",
                "email": "",
                "is_anonymous": None,
                "ready_for_confirmation": False,
                "action": "continue",
            }
        ),
    )
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = mock_interaction
    mock_genai = MagicMock()
    mock_genai.Client.return_value = mock_client

    with patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"}):
        with patch("backend.app.ai.provider.genai", mock_genai):
            rg = client.post(
                "/api/chat",
                data=json.dumps({"message": "No water in Hostel A"}),
                content_type="application/json",
            )
    assert rg.status_code == 200
    assert rg.get_json()["provider"] == "gemini"


def test_admin_staff_complaint_lifecycle_qr_and_exports(app_client):
    app, client = app_client

    # Create a complaint via feedback
    sub = client.post(
        "/submit-feedback",
        data=json.dumps(
            {
                "name": "Karan Patel",
                "email": "karan@college.edu",
                "rating": 2,
                "category": "laboratories",
                "comments": "Lab 2 computers keep crashing during exams.",
            }
        ),
        content_type="application/json",
    ).get_json()
    cmp_ref = sub["complaint_reference_id"]

    # Login as Admin
    login_res = _login(client, "admin_test", "AdminPassword123")
    assert login_res.status_code == 200

    # Admin creates a staff member in LABS
    with app.app_context():
        labs_dept = DepartmentRepository.get_by_code("LABS")
        cmp_obj = ComplaintRepository.get_by_reference_id(cmp_ref)

    staff_res = client.post(
        "/admin/staff",
        data={
            "action": "create_staff",
            "full_name": "Lab Coordinator",
            "username": "lab_staff",
            "email": "labstaff@college.edu",
            "department_id": str(labs_dept["id"]),
            "password": "StaffPass123",
        },
        follow_redirects=False,
    )
    assert staff_res.status_code == 302

    with app.app_context():
        staff_user = UserRepository.get_by_username("lab_staff")
        assert staff_user is not None

    # Admin assigns complaint to staff
    assign_res = client.post(
        f"/admin/complaints/{cmp_obj['id']}/assign",
        data={"staff_user_id": str(staff_user["id"]), "notes": "Inspect Lab 2 nodes."},
        follow_redirects=False,
    )
    assert assign_res.status_code == 302

    # Admin views dashboard, analytics API, AI insights, QR code, CSV & PDF exports
    assert client.get("/admin-dashboard").status_code == 200
    assert client.get("/admin/feedback").status_code == 200
    assert client.get("/admin/complaints").status_code == 200
    assert client.get("/admin/departments").status_code == 200
    assert client.get("/admin/ai-insights").status_code == 200
    assert client.get("/admin/reports").status_code == 200
    assert client.get("/settings").status_code == 200

    analytics_api = client.get("/api/admin/analytics")
    assert analytics_api.status_code == 200
    assert analytics_api.get_json()["kpis"]["total_feedback"] >= 2

    qr_resp = client.get(f"/qr/{labs_dept['id']}.png")
    assert qr_resp.status_code == 200
    assert qr_resp.mimetype == "image/png"
    assert qr_resp.data[:4] == b"\x89PNG"
    assert client.get("/qr/999999.png").status_code == 404

    csv_resp = client.get("/export-csv")
    assert csv_resp.status_code == 200
    assert b"Reference ID" in csv_resp.data

    pdf_resp = client.get("/export-pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    assert pdf_resp.data[:5] == b"%PDF-"

    # Staff logs in and resolves the complaint
    client.get("/logout")
    assert _login(client, "lab_staff", "StaffPass123").status_code == 200
    assert client.get("/staff/dashboard").status_code == 200

    upd = client.post(
        f"/complaints/{cmp_obj['id']}/status",
        data={"status": "Resolved", "resolution_notes": "Replaced faulty RAM and updated OS image."},
        follow_redirects=False,
    )
    assert upd.status_code == 302

    # Verify history & resolution via public tracker API
    tracked = client.get(f"/api/complaints/{cmp_ref}").get_json()["complaint"]
    assert tracked["status"] == "Resolved"
    assert len(tracked["history"]) >= 3


def test_rate_limiting_and_csrf_enforcement():
    temp_dir = tempfile.TemporaryDirectory()
    test_db = os.path.join(temp_dir.name, "sec_test.db")
    rate_limiter.reset()

    app = create_app(
        "testing",
        {
            "DATABASE_NAME": test_db,
            "DATABASE_URL": "",
            "CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": True,
            "RATE_LIMIT_CHAT_PER_MIN": 2,
        },
    )
    with app.test_client() as client:
        # Missing CSRF token on HTML form POST should fail with redirect/403
        csrf_fail = client.post("/register", data={"username": "abc"})
        assert csrf_fail.status_code in (302, 403)

        # Rate limit after 2 requests
        assert client.post("/api/chat", data=json.dumps({"message": "hi"}), content_type="application/json").status_code == 200
        assert client.post("/api/chat", data=json.dumps({"message": "hello"}), content_type="application/json").status_code == 200
        limited = client.post("/api/chat", data=json.dumps({"message": "again"}), content_type="application/json")
        assert limited.status_code == 429

    rate_limiter.reset()
    temp_dir.cleanup()
