import io
import qrcode
from qrcode.image.pil import PilImage

from backend.app.repositories import DepartmentRepository


class QRService:
    @staticmethod
    def generate_department_qr_png(department_id: int, base_url: str) -> tuple[bytes | None, dict | None, str | None]:
        dept = DepartmentRepository.get_by_id(department_id)
        if not dept or not dept.get("is_active"):
            return None, None, "Department not found or inactive."

        clean_base = base_url.rstrip("/")
        target_url = f"{clean_base}/portal?dept={dept['id']}&channel=qr"

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=3,
        )
        qr.add_data(target_url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="#0f172a", back_color="#ffffff", image_factory=PilImage)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), dept, None
