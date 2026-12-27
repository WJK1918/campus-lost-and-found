from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .extensions import db
from .models import User

bp = Blueprint("auth", __name__, url_prefix="/auth")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _safe_next(target):
    if not target:
        return None
    host = urlparse(request.host_url)
    test = urlparse(urljoin(request.host_url, target))
    if test.scheme in ("http", "https") and host.netloc == test.netloc:
        return target
    return None


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("items.index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not name or not email or not password:
            flash("请完整填写姓名、邮箱和密码。", "danger")
        elif "@" not in email:
            flash("请输入有效的邮箱地址。", "danger")
        elif len(password) < 6:
            flash("密码至少需要 6 位。", "danger")
        elif password != confirm:
            flash("两次输入的密码不一致。", "danger")
        elif User.query.filter_by(email=email).first():
            flash("该邮箱已经注册，请直接登录。", "warning")
        else:
            user = User(name=name, email=email, role="user")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("注册成功，欢迎加入汕头大学校园失物招领系统！", "success")
            return redirect(_safe_next(request.args.get("next")) or url_for("items.index"))

    return render_template("auth/register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("items.index"))

    next_url = request.args.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next", next_url)
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("邮箱或密码不正确，请重试。", "danger")
        else:
            login_user(user, remember=bool(request.form.get("remember")))
            flash(f"欢迎回来，{user.name}！", "success")
            return redirect(_safe_next(next_url) or url_for("items.index"))

    return render_template("auth/login.html", next_url=next_url)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("你已安全退出登录。", "info")
    return redirect(url_for("items.index"))
