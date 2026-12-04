from datetime import datetime, timezone
from werkzeug.security import generate_password_hash

from backend.app.extensions import db
from backend.app.models import (
    DEFAULT_CATEGORIES,
    DEFAULT_DEPARTMENTS,
    ROLE_ADMIN,
    ROLE_STAFF,
    ROLE_STUDENT,
)
from backend.app.utils import generate_reference_id


def _now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _table_columns(table_name: str) -> set[str]:
    if db.backend == "postgresql":
        rows = db.fetchall(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?",
            (table_name,),
        )
        return {r["column_name"] for r in rows}
    rows = db.fetchall(f"PRAGMA table_info({table_name})")
    return {r["name"] for r in rows}


def _ensure_migrations_table():
    if db.backend == "postgresql":
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(64) PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    else:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def _is_applied(version: str) -> bool:
    row = db.fetchone("SELECT version FROM schema_migrations WHERE version = ?", (version,))
    return row is not None


def _mark_applied(version: str):
    db.execute(
        "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
        (version, _now_str()),
    )


def _create_sqlite_schema():
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            head_email TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role_id INTEGER NOT NULL,
            department_id INTEGER NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (role_id) REFERENCES roles(id),
            FOREIGN KEY (department_id) REFERENCES departments(id)
        );

        CREATE TABLE IF NOT EXISTS feedback_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            default_department_id INTEGER NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (default_department_id) REFERENCES departments(id)
        );

        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK(rating >= 1 AND rating <= 5),
            comments TEXT NOT NULL,
            date_submitted TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            source TEXT DEFAULT 'web',
            user_id INTEGER NULL,
            category_id INTEGER NULL,
            department_id INTEGER NULL,
            suggestions TEXT DEFAULT '',
            is_anonymous INTEGER NOT NULL DEFAULT 0,
            reference_id TEXT NULL,
            submission_channel TEXT DEFAULT 'web',
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (category_id) REFERENCES feedback_categories(id),
            FOREIGN KEY (department_id) REFERENCES departments(id)
        );

        CREATE TABLE IF NOT EXISTS ai_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feedback_id INTEGER NOT NULL UNIQUE,
            sentiment TEXT NOT NULL DEFAULT 'neutral',
            sentiment_score REAL NOT NULL DEFAULT 0.0,
            topics_json TEXT NOT NULL DEFAULT '[]',
            keywords_json TEXT NOT NULL DEFAULT '[]',
            priority TEXT NOT NULL DEFAULT 'low',
            is_urgent INTEGER NOT NULL DEFAULT 0,
            summary TEXT NOT NULL DEFAULT '',
            recommendation TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT 'heuristic',
            model_name TEXT DEFAULT '',
            analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (feedback_id) REFERENCES feedback(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS chat_sessions (
            id TEXT PRIMARY KEY,
            user_id INTEGER NULL,
            previous_interaction_id TEXT NULL,
            collected_state_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            detected_category TEXT DEFAULT '',
            detected_sentiment TEXT DEFAULT '',
            is_urgent INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT NOT NULL UNIQUE,
            feedback_id INTEGER NOT NULL UNIQUE,
            category_id INTEGER NULL,
            department_id INTEGER NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'medium',
            status TEXT NOT NULL DEFAULT 'Submitted',
            assigned_staff_id INTEGER NULL,
            resolution_notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (feedback_id) REFERENCES feedback(id) ON DELETE CASCADE,
            FOREIGN KEY (category_id) REFERENCES feedback_categories(id),
            FOREIGN KEY (department_id) REFERENCES departments(id),
            FOREIGN KEY (assigned_staff_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS complaint_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id INTEGER NOT NULL,
            assigned_to_user_id INTEGER NOT NULL,
            assigned_by_user_id INTEGER NULL,
            notes TEXT DEFAULT '',
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
            FOREIGN KEY (assigned_to_user_id) REFERENCES users(id),
            FOREIGN KEY (assigned_by_user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS complaint_status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id INTEGER NOT NULL,
            old_status TEXT DEFAULT '',
            new_status TEXT NOT NULL,
            changed_by_user_id INTEGER NULL,
            note TEXT DEFAULT '',
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
            FOREIGN KEY (changed_by_user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NULL,
            role_target TEXT NOT NULL DEFAULT 'admin',
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            level TEXT NOT NULL DEFAULT 'info',
            related_reference_id TEXT DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # Non-destructive ALTER TABLE for existing database.db feedback table
    existing_cols = _table_columns("feedback")
    alter_statements = [
        ("source", "ALTER TABLE feedback ADD COLUMN source TEXT DEFAULT 'web'"),
        ("user_id", "ALTER TABLE feedback ADD COLUMN user_id INTEGER NULL"),
        ("category_id", "ALTER TABLE feedback ADD COLUMN category_id INTEGER NULL"),
        ("department_id", "ALTER TABLE feedback ADD COLUMN department_id INTEGER NULL"),
        ("suggestions", "ALTER TABLE feedback ADD COLUMN suggestions TEXT DEFAULT ''"),
        ("is_anonymous", "ALTER TABLE feedback ADD COLUMN is_anonymous INTEGER NOT NULL DEFAULT 0"),
        ("reference_id", "ALTER TABLE feedback ADD COLUMN reference_id TEXT NULL"),
        ("submission_channel", "ALTER TABLE feedback ADD COLUMN submission_channel TEXT DEFAULT 'web'"),
    ]
    for col, stmt in alter_statements:
        if col not in existing_cols:
            db.execute(stmt)

    # Indexes
    db.executescript(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_reference_id ON feedback(reference_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_category_id ON feedback(category_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_department_id ON feedback(department_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_date_submitted ON feedback(date_submitted);
        CREATE INDEX IF NOT EXISTS idx_ai_analysis_sentiment ON ai_analysis(sentiment);
        CREATE INDEX IF NOT EXISTS idx_ai_analysis_priority ON ai_analysis(priority);
        CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
        CREATE INDEX IF NOT EXISTS idx_complaints_dept ON complaints(department_id);
        CREATE INDEX IF NOT EXISTS idx_complaints_staff ON complaints(assigned_staff_id);
        CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);
        CREATE INDEX IF NOT EXISTS idx_notifications_role ON notifications(role_target, is_read);
        """
    )


def _create_postgres_schema():
    ddl = """
    CREATE TABLE IF NOT EXISTS roles (
        id SERIAL PRIMARY KEY,
        name VARCHAR(40) NOT NULL UNIQUE,
        description TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS departments (
        id SERIAL PRIMARY KEY,
        code VARCHAR(24) NOT NULL UNIQUE,
        name VARCHAR(120) NOT NULL UNIQUE,
        description TEXT DEFAULT '',
        head_email VARCHAR(160) DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        username VARCHAR(80) NOT NULL UNIQUE,
        email VARCHAR(160) NOT NULL UNIQUE,
        full_name VARCHAR(120) NOT NULL,
        password_hash TEXT NOT NULL,
        role_id INTEGER NOT NULL REFERENCES roles(id),
        department_id INTEGER NULL REFERENCES departments(id),
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS feedback_categories (
        id SERIAL PRIMARY KEY,
        slug VARCHAR(80) NOT NULL UNIQUE,
        name VARCHAR(120) NOT NULL UNIQUE,
        description TEXT DEFAULT '',
        default_department_id INTEGER NULL REFERENCES departments(id),
        is_active INTEGER NOT NULL DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS feedback (
        id SERIAL PRIMARY KEY,
        name VARCHAR(120) NOT NULL,
        email VARCHAR(160) NOT NULL,
        rating INTEGER NOT NULL CHECK(rating >= 1 AND rating <= 5),
        comments TEXT NOT NULL,
        date_submitted TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        source VARCHAR(40) DEFAULT 'web',
        user_id INTEGER NULL REFERENCES users(id),
        category_id INTEGER NULL REFERENCES feedback_categories(id),
        department_id INTEGER NULL REFERENCES departments(id),
        suggestions TEXT DEFAULT '',
        is_anonymous INTEGER NOT NULL DEFAULT 0,
        reference_id VARCHAR(40) UNIQUE,
        submission_channel VARCHAR(40) DEFAULT 'web'
    );

    CREATE TABLE IF NOT EXISTS ai_analysis (
        id SERIAL PRIMARY KEY,
        feedback_id INTEGER NOT NULL UNIQUE REFERENCES feedback(id) ON DELETE CASCADE,
        sentiment VARCHAR(20) NOT NULL DEFAULT 'neutral',
        sentiment_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
        topics_json TEXT NOT NULL DEFAULT '[]',
        keywords_json TEXT NOT NULL DEFAULT '[]',
        priority VARCHAR(20) NOT NULL DEFAULT 'low',
        is_urgent INTEGER NOT NULL DEFAULT 0,
        summary TEXT NOT NULL DEFAULT '',
        recommendation TEXT NOT NULL DEFAULT '',
        provider VARCHAR(40) NOT NULL DEFAULT 'heuristic',
        model_name VARCHAR(80) DEFAULT '',
        analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS chat_sessions (
        id VARCHAR(64) PRIMARY KEY,
        user_id INTEGER NULL REFERENCES users(id),
        previous_interaction_id TEXT NULL,
        collected_state_json TEXT NOT NULL DEFAULT '{}',
        status VARCHAR(24) NOT NULL DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS chat_messages (
        id SERIAL PRIMARY KEY,
        session_id VARCHAR(64) NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
        role VARCHAR(24) NOT NULL,
        content TEXT NOT NULL,
        detected_category VARCHAR(120) DEFAULT '',
        detected_sentiment VARCHAR(20) DEFAULT '',
        is_urgent INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS complaints (
        id SERIAL PRIMARY KEY,
        reference_id VARCHAR(40) NOT NULL UNIQUE,
        feedback_id INTEGER NOT NULL UNIQUE REFERENCES feedback(id) ON DELETE CASCADE,
        category_id INTEGER NULL REFERENCES feedback_categories(id),
        department_id INTEGER NULL REFERENCES departments(id),
        title VARCHAR(200) NOT NULL,
        description TEXT NOT NULL,
        priority VARCHAR(20) NOT NULL DEFAULT 'medium',
        status VARCHAR(32) NOT NULL DEFAULT 'Submitted',
        assigned_staff_id INTEGER NULL REFERENCES users(id),
        resolution_notes TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS complaint_assignments (
        id SERIAL PRIMARY KEY,
        complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        assigned_to_user_id INTEGER NOT NULL REFERENCES users(id),
        assigned_by_user_id INTEGER NULL REFERENCES users(id),
        notes TEXT DEFAULT '',
        assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS complaint_status_history (
        id SERIAL PRIMARY KEY,
        complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
        old_status VARCHAR(32) DEFAULT '',
        new_status VARCHAR(32) NOT NULL,
        changed_by_user_id INTEGER NULL REFERENCES users(id),
        note TEXT DEFAULT '',
        changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NULL REFERENCES users(id),
        role_target VARCHAR(32) NOT NULL DEFAULT 'admin',
        title VARCHAR(180) NOT NULL,
        message TEXT NOT NULL,
        level VARCHAR(20) NOT NULL DEFAULT 'info',
        related_reference_id VARCHAR(40) DEFAULT '',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS app_settings (
        setting_key VARCHAR(80) PRIMARY KEY,
        setting_value TEXT NOT NULL DEFAULT '',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE INDEX IF NOT EXISTS idx_feedback_category_id ON feedback(category_id);
    CREATE INDEX IF NOT EXISTS idx_feedback_department_id ON feedback(department_id);
    CREATE INDEX IF NOT EXISTS idx_feedback_date_submitted ON feedback(date_submitted);
    CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
    CREATE INDEX IF NOT EXISTS idx_complaints_dept ON complaints(department_id);
    """
    db.execute(ddl)


def _seed_reference_data(app):
    roles_seed = [
        (ROLE_STUDENT, "Student / Public User who submits feedback and tracks complaints."),
        (ROLE_STAFF, "Department Staff member assigned to review and resolve complaints."),
        (ROLE_ADMIN, "System Administrator with full platform access."),
    ]
    for name, desc in roles_seed:
        exists = db.fetchone("SELECT id FROM roles WHERE name = ?", (name,))
        if not exists:
            db.execute("INSERT INTO roles (name, description) VALUES (?, ?)", (name, desc))

    dept_id_by_code = {}
    for code, name, desc, email in DEFAULT_DEPARTMENTS:
        row = db.fetchone("SELECT id FROM departments WHERE code = ?", (code,))
        if not row:
            new_id = db.insert(
                "INSERT INTO departments (code, name, description, head_email, created_at) VALUES (?, ?, ?, ?, ?)",
                (code, name, desc, email, _now_str()),
            )
            dept_id_by_code[code] = new_id
        else:
            dept_id_by_code[code] = row["id"]

    for slug, name, desc, dept_code in DEFAULT_CATEGORIES:
        row = db.fetchone("SELECT id FROM feedback_categories WHERE slug = ?", (slug,))
        if not row:
            db.execute(
                """
                INSERT INTO feedback_categories (slug, name, description, default_department_id)
                VALUES (?, ?, ?, ?)
                """,
                (slug, name, desc, dept_id_by_code.get(dept_code)),
            )

    default_settings = {
        "org_name": app.config.get("ORG_NAME", "SPSU Smart Campus"),
        "org_mode": app.config.get("ORG_MODE", "college"),
        "ai_auto_analyze": "true",
        "complaint_threshold_rating": "3",
    }
    for k, v in default_settings.items():
        row = db.fetchone("SELECT setting_key FROM app_settings WHERE setting_key = ?", (k,))
        if not row:
            db.execute(
                "INSERT INTO app_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
                (k, v, _now_str()),
            )


def _backfill_existing_feedback():
    other_cat = db.fetchone("SELECT id, default_department_id FROM feedback_categories WHERE slug = ?", ("other-issues",))
    cat_id = other_cat["id"] if other_cat else None
    dept_id = other_cat["default_department_id"] if other_cat else None

    rows = db.fetchall("SELECT id, reference_id, category_id, department_id, submission_channel FROM feedback")
    for row in rows:
        updates = []
        params = []
        if not row.get("reference_id"):
            updates.append("reference_id = ?")
            params.append(generate_reference_id("FB"))
        if row.get("category_id") is None and cat_id is not None:
            updates.append("category_id = ?")
            params.append(cat_id)
        if row.get("department_id") is None and dept_id is not None:
            updates.append("department_id = ?")
            params.append(dept_id)
        if not row.get("submission_channel"):
            updates.append("submission_channel = ?")
            params.append("web")

        if updates:
            params.append(row["id"])
            db.execute(f"UPDATE feedback SET {', '.join(updates)} WHERE id = ?", tuple(params))


def bootstrap_admin_from_env(app):
    """
    Creates initial admin account ONLY when ADMIN_USERNAME and ADMIN_PASSWORD are
    explicitly provided via environment variables (no hardcoded default credentials).
    """
    admin_user = (app.config.get("ADMIN_USERNAME") or "").strip()
    admin_pass = (app.config.get("ADMIN_PASSWORD") or "").strip()
    admin_email = (app.config.get("ADMIN_EMAIL") or "admin@feedbackai.edu").strip()

    if not admin_user or not admin_pass:
        return

    role_row = db.fetchone("SELECT id FROM roles WHERE name = ?", (ROLE_ADMIN,))
    if not role_row:
        return

    existing = db.fetchone("SELECT id FROM users WHERE username = ?", (admin_user,))
    if not existing:
        db.execute(
            """
            INSERT INTO users (username, email, full_name, password_hash, role_id, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (admin_user, admin_email, "Platform Administrator", generate_password_hash(admin_pass), role_row["id"], _now_str()),
        )


def run_migrations(app):
    """Run idempotent schema migrations preserving all existing feedback records."""
    _ensure_migrations_table()

    if not _is_applied("001_feedbackai_core_schema"):
        if db.backend == "postgresql":
            _create_postgres_schema()
        else:
            _create_sqlite_schema()
        _seed_reference_data(app)
        _backfill_existing_feedback()
        _mark_applied("001_feedbackai_core_schema")
    else:
        # Ensure reference tables & backfills stay consistent
        _seed_reference_data(app)
        _backfill_existing_feedback()

    bootstrap_admin_from_env(app)
