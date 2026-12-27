import os
import re
import uuid
from datetime import datetime

from flask import current_app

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


def save_image(file):
    """Validate and save an uploaded image, returning its generated filename."""
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed = current_app.config["ALLOWED_EXTENSIONS"]
    if ext not in allowed:
        raise ValueError("图片仅支持 PNG、JPG、JPEG、GIF、WEBP 格式。")
    filename = f"{uuid.uuid4().hex}.{ext}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    file.save(os.path.join(upload_folder, filename))
    return filename


def format_dt(value, fmt="%Y-%m-%d %H:%M"):
    if not value:
        return "未填写"
    return value.strftime(fmt)
