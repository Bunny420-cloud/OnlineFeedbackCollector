from datetime import datetime, timezone
from backend.app.extensions import db


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class UserRepository:
    @staticmethod
    def get_by_id(user_id: int):
        return db.fetchone(
            """
            SELECT u.*, r.name AS role_name, d.name AS department_name, d.code AS department_code
            FROM users u
            JOIN roles r ON u.role_id = r.id
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE u.id = ?
            """,
            (user_id,),
        )

    @staticmethod
    def get_by_username(username: str):
        return db.fetchone(
            """
            SELECT u.*, r.name AS role_name, d.name AS department_name, d.code AS department_code
            FROM users u
            JOIN roles r ON u.role_id = r.id
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE LOWER(u.username) = LOWER(?)
            """,
            (username,),
        )

    @staticmethod
    def get_by_email(email: str):
        return db.fetchone(
            """
            SELECT u.*, r.name AS role_name, d.name AS department_name
            FROM users u
            JOIN roles r ON u.role_id = r.id
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE LOWER(u.email) = LOWER(?)
            """,
            (email,),
        )

    @staticmethod
    def get_role_by_name(role_name: str):
        return db.fetchone("SELECT * FROM roles WHERE name = ?", (role_name,))

    @staticmethod
    def create_user(username: str, email: str, full_name: str, password_hash: str, role_name: str, department_id=None):
        role = UserRepository.get_role_by_name(role_name)
        if not role:
            raise ValueError(f"Unknown role: {role_name}")
        return db.insert(
            """
            INSERT INTO users (username, email, full_name, password_hash, role_id, department_id, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (username.strip(), email.strip().lower(), full_name.strip(), password_hash, role["id"], department_id, _now()),
        )

    @staticmethod
    def update_profile(user_id: int, full_name: str, email: str):
        db.execute(
            "UPDATE users SET full_name = ?, email = ? WHERE id = ?",
            (full_name.strip(), email.strip().lower(), user_id),
        )

    @staticmethod
    def update_password(user_id: int, password_hash: str):
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))

    @staticmethod
    def toggle_active(user_id: int, is_active: int):
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, user_id))

    @staticmethod
    def list_users(role_name: str | None = None):
        if role_name:
            return db.fetchall(
                """
                SELECT u.id, u.username, u.email, u.full_name, u.department_id, u.is_active, u.created_at,
                       r.name AS role_name, d.name AS department_name, d.code AS department_code
                FROM users u
                JOIN roles r ON u.role_id = r.id
                LEFT JOIN departments d ON u.department_id = d.id
                WHERE r.name = ?
                ORDER BY u.id DESC
                """,
                (role_name,),
            )
        return db.fetchall(
            """
            SELECT u.id, u.username, u.email, u.full_name, u.department_id, u.is_active, u.created_at,
                   r.name AS role_name, d.name AS department_name, d.code AS department_code
            FROM users u
            JOIN roles r ON u.role_id = r.id
            LEFT JOIN departments d ON u.department_id = d.id
            ORDER BY u.id DESC
            """
        )

    @staticmethod
    def count_admins() -> int:
        row = db.fetchone(
            """
            SELECT COUNT(*) AS cnt FROM users u
            JOIN roles r ON u.role_id = r.id
            WHERE r.name = 'admin' AND u.is_active = 1
            """
        )
        return int(row["cnt"]) if row else 0


class DepartmentRepository:
    @staticmethod
    def list_all(active_only: bool = False):
        where = "WHERE is_active = 1" if active_only else ""
        return db.fetchall(f"SELECT * FROM departments {where} ORDER BY name ASC")

    @staticmethod
    def get_by_id(dept_id: int):
        return db.fetchone("SELECT * FROM departments WHERE id = ?", (dept_id,))

    @staticmethod
    def get_by_code(code: str):
        return db.fetchone("SELECT * FROM departments WHERE UPPER(code) = UPPER(?)", (code.strip(),))

    @staticmethod
    def create(code: str, name: str, description: str = "", head_email: str = ""):
        return db.insert(
            """
            INSERT INTO departments (code, name, description, head_email, is_active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (code.strip().upper(), name.strip(), description.strip(), head_email.strip(), _now()),
        )

    @staticmethod
    def toggle_active(dept_id: int, is_active: int):
        db.execute("UPDATE departments SET is_active = ? WHERE id = ?", (1 if is_active else 0, dept_id))


class CategoryRepository:
    @staticmethod
    def list_all(active_only: bool = False):
        where = "WHERE c.is_active = 1" if active_only else ""
        return db.fetchall(
            f"""
            SELECT c.*, d.name AS default_department_name, d.code AS default_department_code
            FROM feedback_categories c
            LEFT JOIN departments d ON c.default_department_id = d.id
            {where}
            ORDER BY c.id ASC
            """
        )

    @staticmethod
    def get_by_id(cat_id: int):
        return db.fetchone("SELECT * FROM feedback_categories WHERE id = ?", (cat_id,))

    @staticmethod
    def get_by_slug_or_name(val: str):
        return db.fetchone(
            "SELECT * FROM feedback_categories WHERE LOWER(slug) = LOWER(?) OR LOWER(name) = LOWER(?)",
            (val.strip(), val.strip()),
        )

    @staticmethod
    def create(slug: str, name: str, description: str = "", default_department_id=None):
        return db.insert(
            """
            INSERT INTO feedback_categories (slug, name, description, default_department_id, is_active)
            VALUES (?, ?, ?, ?, 1)
            """,
            (slug.strip().lower(), name.strip(), description.strip(), default_department_id),
        )


class SettingsRepository:
    @staticmethod
    def get_all() -> dict[str, str]:
        rows = db.fetchall("SELECT setting_key, setting_value FROM app_settings")
        return {r["setting_key"]: r["setting_value"] for r in rows}

    @staticmethod
    def set(key: str, value: str):
        existing = db.fetchone("SELECT setting_key FROM app_settings WHERE setting_key = ?", (key,))
        if existing:
            db.execute(
                "UPDATE app_settings SET setting_value = ?, updated_at = ? WHERE setting_key = ?",
                (str(value), _now(), key),
            )
        else:
            db.execute(
                "INSERT INTO app_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
                (key, str(value), _now()),
            )
