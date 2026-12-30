import os
from datetime import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import or_

from .extensions import db
from .models import (
    CATEGORIES,
    ITEM_STATUS,
    ITEM_TYPES,
    Claim,
    Item,
    User,
)
from .utils import notify, parse_event_time, save_image

bp = Blueprint("items", __name__)


def _can_manage(item):
    return current_user.is_authenticated and (
        current_user.is_admin or item.owner_id == current_user.id
    )


def _remove_image(filename):
    if not filename:
        return
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    if os.path.exists(path):
        os.remove(path)


@bp.route("/")
@bp.route("/items")
def index():
    q = request.args.get("q", "").strip()
    item_type = request.args.get("type", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()

    query = Item.query
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Item.title.ilike(like),
                Item.description.ilike(like),
                Item.location.ilike(like),
            )
        )
    if item_type in ITEM_TYPES:
        query = query.filter(Item.item_type == item_type)
    if category in CATEGORIES:
        query = query.filter(Item.category == category)
    if status in ITEM_STATUS:
        query = query.filter(Item.status == status)
    else:
        query = query.filter(Item.status != "closed")

    query = query.order_by(Item.created_at.desc())
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = 9
    total = query.count()
    items = query.offset((page - 1) * per_page).limit(per_page).all()
    pages = max((total + per_page - 1) // per_page, 1)

    stats = {
        "total": Item.query.count(),
        "open": Item.query.filter(Item.status.in_(["open", "pending"])).count(),
        "resolved": Item.query.filter_by(status="resolved").count(),
    }

    return render_template(
        "items/index.html",
        items=items,
        stats=stats,
        q=q,
        type_filter=item_type,
        category_filter=category,
        status_filter=status,
        page=page,
        pages=pages,
        total=total,
    )


@bp.route("/items/<int:item_id>")
def detail(item_id):
    item = db.get_or_404(Item, item_id)
    can_manage = _can_manage(item)
    claims = []
    my_pending_claim = None

    if can_manage:
        claims = item.claims.order_by(Claim.created_at.desc()).all()
    elif current_user.is_authenticated:
        my_pending_claim = Claim.query.filter_by(
            item_id=item.id, claimant_id=current_user.id, status="pending"
        ).first()

    return render_template(
        "items/detail.html",
        item=item,
        claims=claims,
        can_manage=can_manage,
        my_pending_claim=my_pending_claim,
    )


@bp.route("/items/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        item_type = request.form.get("item_type", "lost")
        category = request.form.get("category", "其他")
        location = request.form.get("location", "").strip()
        event_time_raw = request.form.get("event_time", "")
        contact = request.form.get("contact", "").strip()

        if not title or not description or not location:
            flash("标题、描述和地点为必填项。", "danger")
        elif item_type not in ITEM_TYPES:
            flash("信息类型不正确。", "danger")
        elif category not in CATEGORIES:
            flash("物品分类不正确。", "danger")
        else:
            try:
                image_filename = save_image(request.files.get("image"))
            except ValueError as exc:
                flash(str(exc), "danger")
            else:
                item = Item(
                    title=title,
                    description=description,
                    item_type=item_type,
                    category=category,
                    location=location,
                    event_time=parse_event_time(event_time_raw),
                    image_filename=image_filename,
                    contact=contact,
                    status="open",
                    owner_id=current_user.id,
                )
                db.session.add(item)
                db.session.commit()
                flash("信息发布成功，已进入公开列表。", "success")
                return redirect(url_for("items.detail", item_id=item.id))

    return render_template("items/form.html", item=None, mode="create")


@bp.route("/items/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit(item_id):
    item = db.get_or_404(Item, item_id)
    if not _can_manage(item):
        abort(403)
    if item.status in ("resolved", "closed"):
        flash("已解决或已关闭的信息不能再编辑。", "warning")
        return redirect(url_for("items.detail", item_id=item.id))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        item_type = request.form.get("item_type", "lost")
        category = request.form.get("category", "其他")
        location = request.form.get("location", "").strip()
        event_time_raw = request.form.get("event_time", "")
        contact = request.form.get("contact", "").strip()

        if not title or not description or not location:
            flash("标题、描述和地点为必填项。", "danger")
        elif item_type not in ITEM_TYPES:
            flash("信息类型不正确。", "danger")
        elif category not in CATEGORIES:
            flash("物品分类不正确。", "danger")
        else:
            new_image = request.files.get("image")
            if new_image and new_image.filename:
                try:
                    image_filename = save_image(new_image)
                except ValueError as exc:
                    flash(str(exc), "danger")
                    return render_template("items/form.html", item=item, mode="edit")
                _remove_image(item.image_filename)
                item.image_filename = image_filename

            item.title = title
            item.description = description
            item.item_type = item_type
            item.category = category
            item.location = location
            item.event_time = parse_event_time(event_time_raw)
            item.contact = contact
            db.session.commit()
            flash("信息已更新。", "success")
            return redirect(url_for("items.detail", item_id=item.id))

    return render_template("items/form.html", item=item, mode="edit")


@bp.route("/items/<int:item_id>/close", methods=["POST"])
@login_required
def close(item_id):
    item = db.get_or_404(Item, item_id)
    if not _can_manage(item):
        abort(403)
    if item.status == "closed":
        flash("该信息已经关闭。", "info")
        return redirect(url_for("items.detail", item_id=item.id))

    item.status = "closed"
    now = datetime.now()
    for claim in item.claims.filter_by(status="pending").all():
        claim.status = "rejected"
        claim.reviewed_at = now
        claim.reviewer_id = current_user.id
        notify(
            claim.claimant_id,
            f"《{item.title}》已关闭，你的申请自动驳回。",
            url_for("items.detail", item_id=item.id),
        )
    db.session.commit()
    flash("信息已关闭。", "success")
    return redirect(url_for("items.detail", item_id=item.id))


@bp.route("/my/items")
@login_required
def my_items():
    status_filter = request.args.get("status", "").strip()
    base_query = Item.query.filter_by(owner_id=current_user.id)
    counts = dict(
        base_query.with_entities(Item.status, db.func.count()).group_by(Item.status).all()
    )

    query = base_query
    if status_filter in ITEM_STATUS:
        query = query.filter_by(status=status_filter)
    else:
        status_filter = ""
    items = query.order_by(Item.created_at.desc()).all()

    return render_template(
        "items/my_items.html",
        items=items,
        counts=counts,
        statuses=ITEM_STATUS,
        total=sum(counts.values()),
        status_filter=status_filter,
    )
