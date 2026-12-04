from flask import Blueprint, Response, request

from backend.app.services import QRService

qr_bp = Blueprint("qr", __name__)


@qr_bp.route("/qr/<int:department_id>.png", methods=["GET"])
def department_qr_png(department_id: int):
    png_bytes, dept, err = QRService.generate_department_qr_png(department_id, request.host_url)
    if err or png_bytes is None:
        return Response(err or "Invalid department", status=404, mimetype="text/plain")

    download = request.args.get("download") == "1"
    headers = {}
    if download:
        headers["Content-Disposition"] = f"attachment; filename=feedback_qr_{dept['code'].lower()}.png"

    return Response(png_bytes, mimetype="image/png", headers=headers)
