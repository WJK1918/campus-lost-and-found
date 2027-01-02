import os

from dotenv import load_dotenv
from flask import Flask, render_template

from .extensions import csrf, db, login_manager
from .utils import MAX_IMAGE_SIZE, format_dt, mask_contact


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    upload_folder = os.path.join(app.static_folder, "uploads")
    os.makedirs(upload_folder, exist_ok=True)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-key-change-me"),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL",
            "sqlite:///" + os.path.join(app.instance_path, "lostfound.db"),
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        # 还要给表单字段和 multipart 边界预留空间，单张图片仍限制为 5 MB。
        MAX_CONTENT_LENGTH=MAX_IMAGE_SIZE + 1024 * 1024,
        UPLOAD_FOLDER=upload_folder,
        ALLOWED_EXTENSIONS={"png", "jpg", "jpeg", "gif", "webp"},
        SEED_DEMO=True,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .claims import bp as claims_bp
    from .items import bp as items_bp
    from .notifications import bp as notifications_bp
    from .profile import bp as profile_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(claims_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(admin_bp)

    app.jinja_env.filters["mask_contact"] = mask_contact
    app.jinja_env.filters["format_dt"] = format_dt

    @app.context_processor
    def inject_globals():
        from flask_login import current_user

        from .models import CATEGORIES, Notification

        unread_count = 0
        if current_user.is_authenticated:
            unread_count = Notification.query.filter_by(
                user_id=current_user.id, is_read=False
            ).count()
        return {
            "unread_count": unread_count,
            "CATEGORIES": CATEGORIES,
            "current_year": 2026,
        }

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(error):
        return render_template("errors/413.html"), 413

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        db.create_all()
        seed_defaults(app)

    return app


def seed_defaults(app):
    from datetime import datetime, timedelta

    from .models import Item, User

    admin = User.query.filter_by(email="admin@campus.edu").first()
    if not admin:
        admin = User(name="系统管理员", email="admin@campus.edu", role="admin")
        admin.set_password("admin123")
        db.session.add(admin)

    demo = User.query.filter_by(email="demo@campus.edu").first()
    if not demo:
        demo = User(name="演示同学", email="demo@campus.edu", role="user")
        demo.set_password("demo123")
        db.session.add(demo)
        db.session.flush()

    if app.config.get("SEED_DEMO") and Item.query.count() == 0:
        demo_items = [
            Item(
                title="黑色双肩包（图书馆三楼自习区）",
                description="双肩包内有笔记本电脑、充电器和一本线性代数教材，包侧挂着蓝色挂件。",
                item_type="lost",
                category="其他",
                location="图书馆三楼自习区",
                event_time=datetime.now() - timedelta(hours=6),
                contact="13800001111",
                owner=demo,
            ),
            Item(
                title="二食堂拾到一张校园卡",
                description="校园卡姓名以“张”开头，请失主描述学号和卡面照片后认领。",
                item_type="found",
                category="证件",
                location="第二食堂一楼窗口",
                event_time=datetime.now() - timedelta(days=1, hours=2),
                contact="demo@campus.edu",
                owner=demo,
            ),
            Item(
                title="白色头戴式耳机",
                description="在操场看台捡到，耳机盒上贴有卡通贴纸。",
                item_type="found",
                category="电子产品",
                location="东操场看台",
                event_time=datetime.now() - timedelta(days=1, hours=8),
                contact="13900002222",
                owner=demo,
            ),
            Item(
                title="一串钥匙（带红色挂绳）",
                description="钥匙共三把，红色挂绳上有校徽，可能掉落在一教附近。",
                item_type="lost",
                category="钥匙",
                location="第一教学楼 A 区",
                event_time=datetime.now() - timedelta(days=2),
                contact="13700003333",
                owner=demo,
            ),
        ]
        db.session.add_all(demo_items)

    db.session.commit()
