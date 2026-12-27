from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .extensions import db
from .models import Claim, Item
from .utils import notify

bp = Blueprint("claims", __name__, url_prefix="/claims")


@bp.route("/items/<int:item_id>", methods=["POST"])
@login_required
def create(item_id):
    item = db.get_or_404(Item, item_id)
    if item.owner_id == current_user.id:
        flash("不能认领自己发布的信息。", "warning")
        return redirect(url_for("items.detail", item_id=item.id))
    if item.status not in ("open", "pending"):
        flash("该信息当前不可申请认领。", "warning")
        return redirect(url_for("items.detail", item_id=item.id))

    message = request.form.get("message", "").strip()
    if not message:
        flash("请填写认领说明或物品特征，便于发布者核实。", "danger")
        return redirect(url_for("items.detail", item_id=item.id))

    existing = Claim.query.filter_by(
        item_id=item.id, claimant_id=current_user.id, status="pending"
    ).first()
    if existing:
        flash("你已经提交过待审核的申请，请等待处理。", "info")
        return redirect(url_for("items.detail", item_id=item.id))

    claim = Claim(item_id=item.id, claimant_id=current_user.id, message=message)
    db.session.add(claim)
    if item.status == "open":
        item.status = "pending"
    notify(
        item.owner_id,
        f"{current_user.name} 申请认领《{item.title}》，请及时审核。",
        url_for("items.detail", item_id=item.id),
    )
    db.session.commit()
    flash("申请已提交，发布者会收到通知。", "success")
    return redirect(url_for("items.detail", item_id=item.id))


@bp.route("/<int:claim_id>/<action>", methods=["POST"])
@login_required
def review(claim_id, action):
    claim = db.get_or_404(Claim, claim_id)
    item = claim.item
    if not (current_user.is_admin or item.owner_id == current_user.id):
        abort(403)
    if action not in ("approve", "reject"):
        abort(404)
    if claim.status != "pending":
        flash("该申请已经处理过，不能重复审核。", "warning")
        return redirect(url_for("items.detail", item_id=item.id))

    now = datetime.now()
    if action == "approve":
        if item.status not in ("open", "pending"):
            flash("该信息已经解决或关闭，不能再通过申请。", "warning")
            return redirect(url_for("items.detail", item_id=item.id))
        claim.status = "approved"
        claim.reviewer_id = current_user.id
        claim.reviewed_at = now
        item.status = "resolved"
        for other in item.claims.filter(
            Claim.id != claim.id, Claim.status == "pending"
        ).all():
            other.status = "rejected"
            other.reviewer_id = current_user.id
            other.reviewed_at = now
            notify(
                other.claimant_id,
                f"《{item.title}》的认领申请已通过其他申请人，你的申请被驳回。",
                url_for("items.detail", item_id=item.id),
            )
        notify(
            claim.claimant_id,
            f"好消息！你对《{item.title}》的认领申请已通过，请与发布者联系归还。",
            url_for("items.detail", item_id=item.id),
        )
        flash("已通过该申请，物品状态更新为“已解决”。", "success")
    else:
        claim.status = "rejected"
        claim.reviewer_id = current_user.id
        claim.reviewed_at = now
        notify(
            claim.claimant_id,
            f"很遗憾，你对《{item.title}》的认领申请被驳回。",
            url_for("items.detail", item_id=item.id),
        )
        pending_left = item.claims.filter_by(status="pending").count()
        if item.status == "pending" and pending_left == 0:
            item.status = "open"
        flash("已驳回该申请。", "info")

    db.session.commit()
    return redirect(url_for("items.detail", item_id=item.id))


@bp.route("/<int:claim_id>/cancel", methods=["POST"])
@login_required
def cancel(claim_id):
    claim = db.get_or_404(Claim, claim_id)
    if claim.claimant_id != current_user.id:
        abort(403)
    if claim.status != "pending":
        flash("只有待审核的申请可以取消。", "warning")
        return redirect(url_for("claims.my_claims"))

    claim.status = "cancelled"
    item = claim.item
    pending_left = item.claims.filter_by(status="pending").count()
    if item.status == "pending" and pending_left == 0:
        item.status = "open"
    db.session.commit()
    flash("申请已取消。", "info")
    return redirect(url_for("claims.my_claims"))


@bp.route("/my")
@login_required
def my_claims():
    claims = (
        Claim.query.filter_by(claimant_id=current_user.id)
        .order_by(Claim.created_at.desc())
        .all()
    )
    return render_template("claims/my_claims.html", claims=claims)
