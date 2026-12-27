from flask import Blueprint, render_template
from flask_login import current_user, login_required

from .extensions import db
from .models import Notification

bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@bp.route("/")
@login_required
def list():
    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    for notification in notifications:
        notification.is_read = True
    db.session.commit()
    return render_template("notifications/list.html", notifications=notifications)
