from werkzeug.security import check_password_hash, generate_password_hash

from backend.app.models import ROLE_ADMIN, ROLE_STAFF, ROLE_STUDENT, VALID_ROLES
from backend.app.repositories import DepartmentRepository, UserRepository
from backend.app.utils import sanitize_text, validate_email, validate_password_strength


class AuthService:
    @staticmethod
    def authenticate(identifier: str, password: str) -> tuple[dict | None, str | None]:
        ident = sanitize_text(identifier, 160)
        if not ident or not password:
            return None, "Username/email and password are required."

        user = UserRepository.get_by_username(ident)
        if not user and "@" in ident:
            user = UserRepository.get_by_email(ident)

        if not user or not user.get("is_active"):
            return None, "Invalid credentials or inactive account."

        if not check_password_hash(user["password_hash"], password):
            return None, "Invalid credentials or inactive account."

        return user, None

    @staticmethod
    def register_user(
        *,
        username: str,
        email: str,
        full_name: str,
        password: str,
        role_name: str = ROLE_STUDENT,
        department_id=None,
    ) -> tuple[int | None, str | None]:
        clean_user = sanitize_text(username, 60)
        clean_email = sanitize_text(email, 160)
        clean_name = sanitize_text(full_name, 120)

        if len(clean_user) < 3:
            return None, "Username must be at least 3 characters."
        if len(clean_name) < 2:
            return None, "Full name must be at least 2 characters."
        if not validate_email(clean_email):
            return None, "Please enter a valid email address."
        ok_pw, pw_err = validate_password_strength(password)
        if not ok_pw:
            return None, pw_err
        if role_name not in VALID_ROLES:
            return None, "Invalid role specified."
        if role_name == ROLE_STAFF and department_id:
            if not DepartmentRepository.get_by_id(int(department_id)):
                return None, "Selected department does not exist."

        if UserRepository.get_by_username(clean_user):
            return None, "Username is already taken."
        if UserRepository.get_by_email(clean_email):
            return None, "Email is already registered."

        user_id = UserRepository.create_user(
            username=clean_user,
            email=clean_email,
            full_name=clean_name,
            password_hash=generate_password_hash(password),
            role_name=role_name,
            department_id=int(department_id) if department_id else None,
        )
        return user_id, None

    @staticmethod
    def change_password(user_id: int, current_password: str, new_password: str) -> tuple[bool, str | None]:
        user = UserRepository.get_by_id(user_id)
        if not user:
            return False, "User not found."
        if not check_password_hash(user["password_hash"], current_password):
            return False, "Current password is incorrect."
        ok_pw, pw_err = validate_password_strength(new_password)
        if not ok_pw:
            return False, pw_err
        UserRepository.update_password(user_id, generate_password_hash(new_password))
        return True, None

    @staticmethod
    def update_profile(user_id: int, full_name: str, email: str) -> tuple[bool, str | None]:
        clean_name = sanitize_text(full_name, 120)
        clean_email = sanitize_text(email, 160)
        if len(clean_name) < 2:
            return False, "Full name must be at least 2 characters."
        if not validate_email(clean_email):
            return False, "Please provide a valid email address."
        existing = UserRepository.get_by_email(clean_email)
        if existing and existing["id"] != user_id:
            return False, "That email is already used by another account."
        UserRepository.update_profile(user_id, clean_name, clean_email)
        return True, None
