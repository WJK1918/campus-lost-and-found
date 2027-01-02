from app.extensions import db
from app.models import Claim, Item, User
from tests.conftest import login


def create_item(owner, title, status="open"):
    item = Item(
        title=title,
        description="测试描述",
        item_type="lost",
        category="其他",
        location="图书馆",
        contact="13800001111",
        status=status,
        owner_id=owner.id,
    )
    db.session.add(item)
    db.session.commit()
    return item


def test_profile_requires_login(client):
    response = client.get("/profile/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_profile_shows_user_info_and_stats(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    admin = User.query.filter_by(email="admin@campus.edu").first()
    open_item = create_item(demo, "我的待处理信息", status="open")
    resolved_item = create_item(demo, "我的已解决信息", status="resolved")
    assert open_item.id and resolved_item.id
    admin_item = create_item(admin, "管理员发布的信息")
    claim = Claim(
        item_id=admin_item.id,
        claimant_id=demo.id,
        message="我丢失了该物品",
    )
    db.session.add(claim)
    db.session.commit()

    login(client, "demo@campus.edu", "demo123")
    text = client.get("/profile/").get_data(as_text=True)
    assert "个人中心" in text
    assert "演示同学" in text
    assert "demo@campus.edu" in text
    assert "普通用户" in text
    assert "我的待处理信息" in text
    assert "我的已解决信息" in text
    assert "管理员发布的信息" in text
    assert "修改密码" in text
    assert "built-in" not in text


def test_profile_shows_admin_role(client):
    login(client, "admin@campus.edu", "admin123")
    text = client.get("/profile/").get_data(as_text=True)
    assert "系统管理员" in text
    assert "管理员" in text


def test_change_password_requires_login(client):
    response = client.get("/profile/password")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_change_password_rejects_wrong_old_password(client):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/profile/password",
        data={
            "old_password": "wrong123",
            "new_password": "newpass123",
            "confirm_password": "newpass123",
        },
        follow_redirects=True,
    )
    assert "当前密码不正确" in response.get_data(as_text=True)
    user = User.query.filter_by(email="demo@campus.edu").first()
    assert user.check_password("demo123") is True
    assert user.check_password("newpass123") is False


def test_change_password_validates_new_password(client):
    login(client, "demo@campus.edu", "demo123")
    cases = [
        ({"old_password": "demo123", "new_password": "12345", "confirm_password": "12345"}, "至少需要 6 位"),
        ({"old_password": "demo123", "new_password": "newpass123", "confirm_password": "different123"}, "不一致"),
        ({"old_password": "demo123", "new_password": "demo123", "confirm_password": "demo123"}, "不能和当前密码相同"),
    ]
    for data, message in cases:
        response = client.post("/profile/password", data=data, follow_redirects=True)
        assert message in response.get_data(as_text=True)
    user = User.query.filter_by(email="demo@campus.edu").first()
    assert user.check_password("demo123") is True


def test_change_password_success_and_login_with_new_password(client):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/profile/password",
        data={
            "old_password": "demo123",
            "new_password": "newpass123",
            "confirm_password": "newpass123",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "密码修改成功" in response.get_data(as_text=True)
    assert "个人中心" in response.get_data(as_text=True)

    user = User.query.filter_by(email="demo@campus.edu").first()
    assert user.check_password("newpass123") is True
    assert user.check_password("demo123") is False

    client.post("/auth/logout")
    old_login = login(client, "demo@campus.edu", "demo123")
    assert "邮箱或密码不正确" in old_login.get_data(as_text=True)
    new_login = login(client, "demo@campus.edu", "newpass123")
    assert "欢迎回来" in new_login.get_data(as_text=True)
