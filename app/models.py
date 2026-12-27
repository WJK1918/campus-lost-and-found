from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager

CATEGORIES = ["证件", "电子产品", "书籍资料", "衣物", "钥匙", "雨伞", "水杯", "其他"]
ITEM_TYPES = {"lost": "寻物启事", "found": "招领启事"}
ITEM_STATUS = {
    "open": "可申请",
    "pending": "待审核",
    "resolved": "已解决",
    "closed": "已关闭",
}
CLAIM_STATUS = {
    "pending": "待审核",
    "approved": "已通过",
    "rejected": "已驳回",
    "cancelled": "已取消",
}


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(db.DateTime, default=datetime.now)

    items = db.relationship(
        "Item",
        backref="owner",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    claims = db.relationship(
        "Claim",
        backref="claimant",
        lazy="dynamic",
        foreign_keys="Claim.claimant_id",
        cascade="all, delete-orphan",
    )
    notifications = db.relationship(
        "Notification",
        backref="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Item(db.Model):
    __tablename__ = "items"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    item_type = db.Column(db.String(10), nullable=False, default="lost")
    category = db.Column(db.String(40), nullable=False, default="其他")
    location = db.Column(db.String(120), nullable=False)
    event_time = db.Column(db.DateTime, nullable=True)
    image_filename = db.Column(db.String(255), nullable=True)
    contact = db.Column(db.String(120), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="open", index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    claims = db.relationship(
        "Claim",
        backref="item",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    @property
    def type_label(self):
        return ITEM_TYPES.get(self.item_type, "寻物启事")

    @property
    def status_label(self):
        return ITEM_STATUS.get(self.status, self.status)

    @property
    def claim_count(self):
        return self.claims.count()


class Claim(db.Model):
    __tablename__ = "claims"

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id"), nullable=False, index=True)
    claimant_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)

    @property
    def status_label(self):
        return CLAIM_STATUS.get(self.status, self.status)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    link = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
