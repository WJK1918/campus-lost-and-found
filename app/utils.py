import os
import re
import uuid
from datetime import datetime

from flask import current_app
from PIL import Image

from .extensions import db
from .models import Notification


def notify(user_id, message, link=None):
    """Create an in-app notification for a user."""
    db.session.add(Notification(user_id=user_id, message=message, link=link))


def mask_contact(value):
    """Hide part of a phone number or email address before showing it publicly."""
    if not value:
        return "未填写"
    value = value.strip()
    if "@" in value:
        local, domain = value.split("@", 1)
        if len(local) <= 2:
            return "***@" + domain
        return local[:2] + "***@" + domain
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 7:
        return value[:3] + "****" + value[-4:]
    if len(value) <= 2:
        return "***"
    return value[:2] + "***"


def parse_event_time(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


MAX_IMAGE_SIZE = 5 * 1024 * 1024


def save_image(file):
    """Validate and save an uploaded image, returning its generated filename."""
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed = current_app.config["ALLOWED_EXTENSIONS"]
    if ext not in allowed:
        raise ValueError("图片仅支持 PNG、JPG、JPEG、GIF、WEBP 格式。")

    file.stream.seek(0, os.SEEK_END)
    size = file.stream.tell()
    file.stream.seek(0)
    if size == 0:
        raise ValueError("图片文件是空的，请重新选择。")
    if size > MAX_IMAGE_SIZE:
        raise ValueError("图片大小不能超过 5MB。")

    expected = "JPEG" if ext in ("jpg", "jpeg") else ext.upper()
    try:
        with Image.open(file.stream, formats=[expected]) as image:
            image.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("图片无法读取，请检查文件内容和后缀是否一致。") from exc
    file.stream.seek(0)

    filename = f"{uuid.uuid4().hex}.{ext}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    file.save(os.path.join(upload_folder, filename))
    return filename


def format_dt(value, fmt="%Y-%m-%d %H:%M"):
    if not value:
        return "未填写"
    return value.strftime(fmt)
