# FeedbackAI — AI-Powered Smart Feedback and Customer Experience Management System

FeedbackAI is a full-stack, AI-powered feedback collection, complaint management, and experience analytics platform evolved from **Online Feedback Collector**. Designed primarily as a **Smart College Feedback Management System** (and configurable for hospitals, restaurants, and enterprise businesses), it turns student and user voices into structured AI insights and trackable department resolutions.

---

## 1. Problem Statement
Traditional feedback forms collect unstructured comments into isolated tables without automated triage, sentiment understanding, priority routing, or transparent status tracking. Urgent campus issues (such as hostel water outages, canteen hygiene concerns, or lab failures) get buried among general remarks, while administrators lack real-time department comparisons and actionable summaries.

## 2. Project Objectives
- Preserve and seamlessly migrate existing feedback data without data loss.
- Provide multi-channel feedback intake: Web Portal, QR Codes per department, Conversational AI Chatbot (**FeedbackAI Assistant**), and cross-platform REST APIs.
- Analyze every submission using AI for **sentiment**, **recurring topics**, **priority (`low`–`critical`)**, **summaries**, and **recommendations**.
- Automate complaint ticket creation (`CMP-YYYY-XXXXXX`), department routing, staff assignment, and lifecycle tracking (`Submitted` → `Under Review` → `Assigned` → `In Progress` → `Resolved` / `Rejected`).
- Enforce role-based access control (**Student**, **Department Staff**, **Administrator**), genuine anonymity, CSRF protection, and rate limiting.

---

## 3. Key Features
- **Student Feedback Portal (`/portal` & `/`)**: Interactive 5-star widget, 11 college categories, department selector, anonymous mode toggle, suggestions field, and instant reference ID confirmation.
- **FeedbackAI Assistant (`/assistant` & floating widget)**: Conversational AI powered by Google Gemini (`google-genai` SDK) with intelligent category/sentiment detection, clarifying follow-ups, confirmation preview, DB persistence, and complaint lookup.
- **AI Analytics Engine**: Stores sentiment, topics, keywords, priority, urgency flags, summaries, and recommendations in `ai_analysis`, feeding the **AI Insights** page (`/admin/ai-insights`).
- **QR Code System (`/qr/<department_id>.png`)**: Generates downloadable PNG QR codes per department that preselect the facility on `/portal?dept=<id>&channel=qr`.
- **Complaint Lifecycle & Staff Portal**: End-to-end complaint tracking (`/track`), admin assignment (`/admin/complaints`), staff resolution workspace (`/staff/dashboard`), and timestamped audit history.
- **Executive Dashboard & Reports**: 8 live KPI cards, 6 Chart.js visualizations, filtered/paginated tables, **CSV** (`/export-csv`) and **PDF** (`/export-pdf`) exports.
- **Cross-Platform REST API**: CORS-enabled `/api/feedback`, `/api/chat`, `/api/complaints/<ref>`, and `/api/health` with optional `X-API-Key` protection.

---

## 4. System Architecture Diagram

```mermaid
flowchart LR
    U["Student / Public User"] -->|"Web / QR / Portal"| UI["Jinja2 SaaS Frontend + Chart.js"]
    U -->|"Natural Language Chat"| BOT["FeedbackAI Assistant Widget"]
    EXT["External Web / Mobile Apps"] -->|"REST JSON + CORS + X-API-Key"| API["Flask Blueprints & Security Middleware"]
    UI --> API
    BOT -->|"POST /api/chat"| API
    API --> SVC["Services Layer (Auth, Feedback, Complaints, Analytics, QR, Reports)"]
    SVC --> AI["AI Engine (Google Gemini Interactions API + Heuristic Fallback)"]
    SVC --> REPO["Repository Data-Access Layer"]
    REPO --> DB[("SQLite / PostgreSQL Relational DB")]
```

---

## 5. Database ER Diagram

```mermaid
erDiagram
    roles ||--o{ users : assigns
    departments ||--o{ users : houses
    departments ||--o{ feedback_categories : defaults_to
    departments ||--o{ feedback : receives
    feedback_categories ||--o{ feedback : classifies
    users ||--o{ feedback : submits
    feedback ||--|| ai_analysis : analyzed_by
    feedback ||--o| complaints : escalates_to
    complaints ||--o{ complaint_assignments : assigned_via
    complaints ||--o{ complaint_status_history : logs
    chat_sessions ||--o{ chat_messages : contains
    users ||--o{ notifications : notified_by
```

### Core Entities
- `roles`, `users`, `departments`, `feedback_categories`, `app_settings`
- `feedback` (preserves all legacy records + `reference_id`, `category_id`, `department_id`, `is_anonymous`, `suggestions`, `submission_channel`, `source`)
- `ai_analysis` (`sentiment`, `sentiment_score`, `topics_json`, `keywords_json`, `priority`, `is_urgent`, `summary`, `recommendation`, `provider`)
- `complaints`, `complaint_assignments`, `complaint_status_history`, `notifications`
- `chat_sessions`, `chat_messages`

---

## 6. Technology Stack
- **Backend**: Python 3.12, Flask 3.0, Werkzeug, Gunicorn
- **Database**: SQLite (local/dev) & PostgreSQL (`psycopg2-binary`, production) with idempotent migrations (`backend/migrations/runner.py`)
- **AI**: Google Gemini API (`google-genai` SDK, `gemini-4-hydrogen`) + deterministic fallback
- **Frontend**: HTML5, CSS3 SaaS Dark Design System, Bootstrap 5.3, FontAwesome 6.5, Chart.js 4.4, Vanilla ES6+ JS
- **Utilities**: `qrcode` + `Pillow` (QR PNG generation), `reportlab` (PDF generation), `pytest` (automated tests)

---

## 7. API Documentation

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public (CORS) | DB connectivity, AI provider (`gemini`/`fallback`), API key status |
| `GET` | `/api/feedback` | Public (CORS) | Sanitized feedback list (`?source=`, `?rating=`, `?sentiment=`; no student emails exposed) |
| `POST` | `/api/feedback` | Public / Optional `X-API-Key` | Submit feedback from external apps; triggers AI analysis & complaint routing |
| `POST` | `/api/chat` | Public (CORS) | Multi-turn conversational FeedbackAI Assistant |
| `GET` | `/api/complaints/<ref>` | Public (CORS) | Lookup complaint status & timeline by reference ID |
| `GET` | `/api/admin/analytics` | Admin | KPI metrics, 6 chart datasets, and AI insights |
| `GET` | `/api/staff/analytics` | Staff / Admin | Department-scoped analytics |
| `GET` | `/qr/<department_id>.png` | Public | Generates PNG QR code (`?download=1` to download) |
| `GET` | `/export-csv` | Admin | Downloads full CSV export |
| `GET` | `/export-pdf` | Admin | Downloads executive PDF report |

---

## 8. Installation & Local Setup

1. **Create & activate a virtual environment**:
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set values:
   - `SECRET_KEY`: Long random secret string.
   - `GEMINI_API_KEY`: Your Google AI Studio Gemini API key (optional; graceful fallback runs if omitted).
   - `GEMINI_MODEL`: `gemini-4-hydrogen` (default).
   - `ADMIN_USERNAME` / `ADMIN_PASSWORD`: Optional initial admin bootstrap (or visit `/setup` once on first launch).
4. **Run the application**:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

---

## 9. Running Automated Tests

```bash
pytest -v backend/tests/test_feedbackai.py
```
Or run via the legacy entrypoint:
```bash
python test_app.py
```
Tests run against an isolated temporary SQLite database and cover legacy migration preservation, RBAC, student registration, anonymous privacy, conversational chatbot submission, mocked Gemini integration, complaint lifecycle, QR PNG generation, CSV/PDF exports, CSRF, and rate limiting.

---

## 10. Deployment on Render (with PostgreSQL)

1. Push the repository to GitHub (ensure `.env` and `*.db` are ignored via `.gitignore`).
2. On Render, create a **Blueprint** using [`render.yaml`](render.yaml) (provisions both the Python Web Service and managed PostgreSQL database `feedbackai-db`).
3. In Render **Environment Variables**, configure:
   - `GEMINI_API_KEY`
   - `ADMIN_USERNAME` and `ADMIN_PASSWORD` (strong production password; or complete `/setup` immediately after first deploy)
   - `SECRET_KEY` (auto-generated by `render.yaml`)
   - `DATABASE_URL` (auto-linked from `feedbackai-db`)
4. Render builds with `pip install -r requirements.txt`, starts with `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`, and monitors `/api/health`.

---

## 11. Screenshots
- *[Placeholder: Landing Page & Student Portal]*
- *[Placeholder: FeedbackAI Assistant Conversational Flow]*
- *[Placeholder: Admin Analytics Dashboard (6 Charts & AI Summary)]*
- *[Placeholder: Complaint Lifecycle & Department QR Generator]*

---

## 12. Future Enhancements
- Email/SMS webhook alerts (SendGrid/Twilio) on critical complaint escalation.
- Multi-language student feedback & chatbot translation.
- Scheduled weekly digest PDF reports emailed automatically to department heads.
