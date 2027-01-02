from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .extensions import db
from .models import Claim, Item

bp = Blueprint("profile", __name__, url_prefix="/profile")


@bp.route("/")
@login_required
def index():
    items = (
        Item.query.filter_by(owner_id=current_user.id)
        .order_by(Item.created_at.desc())
        .all()
    )
    claims = (
        Claim.query.filter_by(claimant_id=current_user.id)
        .order_by(Claim.created_at.desc())
        .all()
    )
    stats = {
        "items": len(items),
        "open_items": sum(1 for item in items if item.status in ("open", "pending")),
        "resolved_items": sum(1 for item in items if item.status == "resolved"),
        "claims": len(claims),
        "pending_claims": sum(1 for claim in claims if claim.status == "pending"),
    }
    return render_template(
        "profile/index.html",
        stats=stats,
        recent_items=items[:3],
        recent_claims=claims[:3],
    )


@bp.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_password = request.form.get("old_password", "")
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")

        if not current_user.check_password(old_password):
            flash("当前密码不正确，请重新输入。", "danger")
        elif len(new_password) < 6:
            flash("新密码至少需要 6 位。", "danger")
        elif new_password != confirm:
            flash("两次输入的新密码不一致。", "danger")
        elif new_password == old_password:
            flash("新密码不能和当前密码相同。", "danger")
        else:
            current_user.set_password(new_password)
            db.session.commit()
            flash("密码修改成功，下次登录请使用新密码。", "success")
            return redirect(url_for("profile.index"))

    return render_template("profile/password.html")
