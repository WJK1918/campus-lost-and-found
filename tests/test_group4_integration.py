from datetime import datetime, timedelta

from app.extensions import db
from app.models import Claim, Item, Notification, User
from tests.conftest import login


def create_user(name, email, password, role="user"):
    user = User(name=name, email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def create_item(owner, title, **overrides):
    data = {
        "title": title,
        "description": "测试描述",
        "item_type": "lost",
        "category": "其他",
        "location": "图书馆",
        "contact": "13800001111",
        "status": "open",
        "owner_id": owner.id,
    }
    data.update(overrides)
    item = Item(**data)
    db.session.add(item)
    db.session.commit()
    return item


def test_admin_dashboard_and_content_list(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    pending_item = create_item(demo, "待审核的黑色背包", status="pending")
    closed_item = create_item(demo, "已经关闭的钥匙", status="closed")
    applicant = create_user("申请人", "applicant@campus.edu", "applicant123")
    claim = Claim(
        item_id=pending_item.id,
        claimant_id=applicant.id,
        message="包侧有蓝色挂件",
    )
    db.session.add(claim)
    db.session.commit()

    login(client, "admin@campus.edu", "admin123")
    text = client.get("/admin/").get_data(as_text=True)
    assert "待审核的黑色背包" in text
    assert "申请人" in text
    assert "信息总数" in text
    assert "built-in" not in text

    text = client.get("/admin/items").get_data(as_text=True)
    assert "待审核的黑色背包" in text
    assert "已经关闭的钥匙" in text
    assert closed_item.title in text


def test_admin_delete_item_cascades_claims_and_image(app, client, tmp_path):
    upload_folder = tmp_path / "uploads"
    upload_folder.mkdir()
    app.config["UPLOAD_FOLDER"] = str(upload_folder)

    demo = User.query.filter_by(email="demo@campus.edu").first()
    item = create_item(demo, "待删除的校园卡", image_filename="delete-me.png")
    image_path = upload_folder / "delete-me.png"
    image_path.write_bytes(b"fake-image")
    applicant = create_user("申请人", "applicant@campus.edu", "applicant123")
    second = create_user("第二申请人", "second@campus.edu", "second123")
    db.session.add_all(
        [
            Claim(item_id=item.id, claimant_id=applicant.id, message="第一条申请"),
            Claim(item_id=item.id, claimant_id=second.id, message="第二条申请"),
            Notification(
                user_id=demo.id,
                message="待删除信息的通知",
                link=f"/items/{item.id}",
            ),
            Notification(
                user_id=demo.id,
                message="其他信息的通知",
                link="/items/999",
            ),
        ]
    )
    db.session.commit()
    item_id = item.id

    login(client, "admin@campus.edu", "admin123")
    response = client.post(f"/admin/items/{item_id}/delete", follow_redirects=True)
    assert "信息已删除" in response.get_data(as_text=True)
    assert db.session.get(Item, item_id) is None
    assert Claim.query.filter_by(item_id=item_id).count() == 0
    assert Notification.query.filter_by(link=f"/items/{item_id}").count() == 0
    assert Notification.query.filter_by(link="/items/999").count() == 1
    assert not image_path.exists()


def test_non_admin_cannot_delete_item(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    item = create_item(demo, "普通用户不能删除的信息")
    item_id = item.id

    login(client, "demo@campus.edu", "demo123")
    assert client.post(f"/admin/items/{item_id}/delete").status_code == 403
    assert db.session.get(Item, item_id) is not None


def test_notification_center_marks_read_and_isolates_users(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    admin = User.query.filter_by(email="admin@campus.edu").first()
    own_notice = Notification(user_id=demo.id, message="你的认领申请已通过")
    other_notice = Notification(user_id=admin.id, message="管理员专属通知")
    db.session.add_all([own_notice, other_notice])
    db.session.commit()

    login(client, "demo@campus.edu", "demo123")
    text = client.get("/notifications/").get_data(as_text=True)
    assert "你的认领申请已通过" in text
    assert "管理员专属通知" not in text
    db.session.refresh(own_notice)
    db.session.refresh(other_notice)
    assert own_notice.is_read is True
    assert other_notice.is_read is False


def test_notification_center_requires_login(client):
    response = client.get("/notifications/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_search_filters_and_closed_default(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    earphone = create_item(
        demo,
        "白色耳机",
        item_type="found",
        category="电子产品",
    )
    charger = create_item(
        demo,
        "白色充电器",
        item_type="found",
        category="电子产品",
    )
    textbook = create_item(
        demo,
        "线性代数教材",
        category="书籍资料",
        status="resolved",
    )
    closed_umbrella = create_item(
        demo,
        "已关闭的雨伞",
        category="雨伞",
        status="closed",
    )
    assert earphone.id and charger.id and textbook.id and closed_umbrella.id

    text = client.get("/items?q=耳机").get_data(as_text=True)
    assert "白色耳机" in text
    assert "白色充电器" not in text

    text = client.get("/items?type=found").get_data(as_text=True)
    assert "白色耳机" in text and "白色充电器" in text
    assert "线性代数教材" not in text

    text = client.get("/items?category=书籍资料").get_data(as_text=True)
    assert "线性代数教材" in text
    assert "白色耳机" not in text

    text = client.get("/items?status=resolved").get_data(as_text=True)
    assert "线性代数教材" in text
    assert "白色耳机" not in text

    text = client.get("/items").get_data(as_text=True)
    assert "已关闭的雨伞" not in text
    text = client.get("/items?status=closed").get_data(as_text=True)
    assert "已关闭的雨伞" in text


def test_search_pagination(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    base = datetime.now()
    for index in range(10):
        create_item(
            demo,
            f"分页物品{index:02d}",
            created_at=base - timedelta(minutes=index),
        )

    page_one = client.get("/items").get_data(as_text=True)
    assert "分页物品00" in page_one
    assert "分页物品09" not in page_one

    page_two = client.get("/items?page=2").get_data(as_text=True)
    assert "分页物品09" in page_two
    assert "分页物品00" not in page_two


def test_close_item_rejects_pending_claims_and_notifies(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    applicant = create_user("申请人", "applicant@campus.edu", "applicant123")
    second = create_user("第二申请人", "second@campus.edu", "second123")
    item = create_item(demo, "等待审核的校园卡", status="pending")
    claim_one = Claim(
        item_id=item.id,
        claimant_id=applicant.id,
        message="第一条申请",
    )
    claim_two = Claim(
        item_id=item.id,
        claimant_id=second.id,
        message="第二条申请",
    )
    db.session.add_all([claim_one, claim_two])
    db.session.commit()
    item_id = item.id
    claim_ids = [claim_one.id, claim_two.id]

    login(client, "demo@campus.edu", "demo123")
    response = client.post(f"/items/{item_id}/close", follow_redirects=True)
    assert "信息已关闭" in response.get_data(as_text=True)

    db.session.expire_all()
    assert db.session.get(Item, item_id).status == "closed"
    for claim_id in claim_ids:
        assert db.session.get(Claim, claim_id).status == "rejected"
    assert Notification.query.filter_by(user_id=applicant.id).count() == 1
    assert Notification.query.filter_by(user_id=second.id).count() == 1


def test_end_to_end_publish_claim_approve_and_notify(client):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/items/new",
        data={
            "title": "全链路测试耳机",
            "description": "黑色头戴式耳机，带收纳盒",
            "item_type": "found",
            "category": "电子产品",
            "location": "东操场看台",
            "contact": "13900002222",
        },
    )
    assert response.status_code == 302
    item = Item.query.filter_by(title="全链路测试耳机").one()
    item_id = item.id

    client.post("/auth/logout")
    response = client.post(
        "/auth/register",
        data={
            "name": "申请人",
            "email": "flow@campus.edu",
            "password": "flow12345",
            "confirm": "flow12345",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    applicant = User.query.filter_by(email="flow@campus.edu").one()

    response = client.post(
        f"/claims/items/{item_id}",
        data={"message": "耳机盒上有一张蓝色贴纸"},
        follow_redirects=True,
    )
    assert "申请已提交" in response.get_data(as_text=True)
    claim = Claim.query.filter_by(item_id=item_id).one()

    client.post("/auth/logout")
    login(client, "demo@campus.edu", "demo123")
    response = client.post(f"/claims/{claim.id}/approve", follow_redirects=True)
    assert "已通过该申请" in response.get_data(as_text=True)

    db.session.expire_all()
    assert db.session.get(Item, item_id).status == "resolved"
    assert db.session.get(Claim, claim.id).status == "approved"
    assert Notification.query.filter_by(user_id=applicant.id).count() == 1

    client.post("/auth/logout")
    login(client, "admin@campus.edu", "admin123")
    text = client.get("/admin/").get_data(as_text=True)
    assert "已解决" in text
