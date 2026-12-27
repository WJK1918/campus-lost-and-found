from datetime import datetime

import pytest

from app.extensions import db
from app.models import Claim, Item, Notification, User
from tests.conftest import login


@pytest.fixture
def other_user(app):
    user = User(name="申请人", email="other@campus.edu", role="user")
    user.set_password("other123")
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def demo_item(app):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    item = Item(
        title="图书馆黑色双肩包",
        description="包内有线性代数教材和蓝色挂件",
        item_type="lost",
        category="其他",
        location="图书馆三楼",
        contact="13800001111",
        owner_id=demo.id,
    )
    db.session.add(item)
    db.session.commit()
    return item


def test_register_login_logout(client):
    response = client.post(
        "/auth/register",
        data={
            "name": "新同学",
            "email": "new@campus.edu",
            "password": "secret123",
            "confirm": "secret123",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "注册成功" in response.get_data(as_text=True)
    assert "新同学" in response.get_data(as_text=True)

    response = client.post("/auth/logout", follow_redirects=True)
    assert "你已安全退出登录" in response.get_data(as_text=True)

    response = login(client, "new@campus.edu", "secret123")
    assert "欢迎回来" in response.get_data(as_text=True)


def test_publish_and_search(client):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/items/new",
        data={
            "title": "东操场白色耳机",
            "description": "捡到一副白色头戴式耳机，盒子上有卡通贴纸。",
            "item_type": "found",
            "category": "电子产品",
            "location": "东操场看台",
            "event_time": "2026-12-27T10:30",
            "contact": "13900002222",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "东操场白色耳机" in text
    assert "13900002222" in text

    client.post("/auth/logout", follow_redirects=True)
    item = Item.query.filter_by(title="东操场白色耳机").first()
    response = client.get(f"/items/{item.id}")
    assert response.status_code == 200
    assert "东操场白色耳机" in response.get_data(as_text=True)
    assert "139****2222" in response.get_data(as_text=True)


def test_claim_approve_rejects_other_claims(client, app, other_user, demo_item):
    # other user submits a claim
    login(client, "other@campus.edu", "other123")
    response = client.post(
        f"/claims/items/{demo_item.id}",
        data={"message": "包侧袋有校园卡，挂件是蓝色的。"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    claim = Claim.query.filter_by(item_id=demo_item.id).first()
    assert claim is not None
    assert claim.status == "pending"
    assert db.session.get(Item, demo_item.id).status == "pending"

    # a second pending claim from another account
    extra = User(name="第二位申请人", email="extra@campus.edu", role="user")
    extra.set_password("extra123")
    db.session.add(extra)
    db.session.commit()
    second = Claim(
        item_id=demo_item.id,
        claimant_id=extra.id,
        message="我也认为是我的包。",
    )
    db.session.add(second)
    db.session.commit()

    # non-owner cannot approve
    response = client.post(f"/claims/{claim.id}/approve")
    assert response.status_code == 403

    # owner approves first claim
    client.post("/auth/logout")
    login(client, "demo@campus.edu", "demo123")
    response = client.post(f"/claims/{claim.id}/approve", follow_redirects=True)
    assert response.status_code == 200
    assert "已通过该申请" in response.get_data(as_text=True)

    db.session.expire_all()
    assert db.session.get(Claim, claim.id).status == "approved"
    assert db.session.get(Claim, second.id).status == "rejected"
    assert db.session.get(Item, demo_item.id).status == "resolved"
    assert Notification.query.filter_by(user_id=other_user.id).count() == 1


def test_reject_reopens_item_when_no_pending_claims(client, other_user, demo_item):
    login(client, "other@campus.edu", "other123")
    client.post(
        f"/claims/items/{demo_item.id}",
        data={"message": "这是我的物品。"},
        follow_redirects=True,
    )
    claim = Claim.query.filter_by(item_id=demo_item.id).first()

    client.post("/auth/logout")
    login(client, "demo@campus.edu", "demo123")
    response = client.post(f"/claims/{claim.id}/reject", follow_redirects=True)
    assert "已驳回该申请" in response.get_data(as_text=True)
    db.session.expire_all()
    assert db.session.get(Claim, claim.id).status == "rejected"
    assert db.session.get(Item, demo_item.id).status == "open"


def test_admin_permission(client, other_user):
    login(client, "other@campus.edu", "other123")
    assert client.get("/admin/").status_code == 403

    client.post("/auth/logout")
    login(client, "admin@campus.edu", "admin123")
    response = client.get("/admin/")
    assert response.status_code == 200
    assert "管理后台" in response.get_data(as_text=True)
