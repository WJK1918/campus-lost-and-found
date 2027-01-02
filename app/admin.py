import os

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from .auth import admin_required
from .extensions import db
from .models import Claim, Item, Notification, User

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/")
@admin_required
def dashboard():
    stats = {
        "users": User.query.count(),
        "items": Item.query.count(),
        "open_items": Item.query.filter(Item.status.in_(["open", "pending"])).count(),
        "resolved_items": Item.query.filter_by(status="resolved").count(),
        "pending_claims": Claim.query.filter_by(status="pending").count(),
    }
    pending_claims = (
        Claim.query.filter_by(status="pending")
        .order_by(Claim.created_at.desc())
        .limit(8)
        .all()
    )
    recent_items = Item.query.order_by(Item.created_at.desc()).limit(6).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        pending_claims=pending_claims,
        recent_items=recent_items,
    )


@bp.route("/users")
@admin_required
def users():
    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users)


@bp.route("/users/<int:user_id>/toggle-role", methods=["POST"])
@admin_required
def toggle_role(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        flash("不能修改自己的管理员身份。", "warning")
    else:
        user.role = "user" if user.is_admin else "admin"
        db.session.commit()
        flash(f"已将 {user.name} 的角色调整为{'管理员' if user.is_admin else '普通用户'}。", "success")
    return redirect(url_for("admin.users"))


@bp.route("/items")
@admin_required
def items():
    all_items = Item.query.order_by(Item.created_at.desc()).all()
    return render_template("admin/items.html", items=all_items)


@bp.route("/items/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_item(item_id):
    item = db.get_or_404(Item, item_id)
    if item.image_filename:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], item.image_filename)
        if os.path.exists(path):
            os.remove(path)
    # 清理指向该信息详情页的通知，避免用户点击后进入 404 页面。
    Notification.query.filter_by(
        link=url_for("items.detail", item_id=item.id)
    ).delete(synchronize_session=False)
    db.session.delete(item)
    db.session.commit()
    flash("信息已删除。", "success")
    return redirect(url_for("admin.items"))
