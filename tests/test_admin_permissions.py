import pytest

from app.extensions import db
from app.models import User
from tests.conftest import login


def test_anonymous_visit_admin_redirects_to_login(client):
    response = client.get("/admin/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("path", ["/admin/", "/admin/users", "/admin/items"])
def test_normal_user_gets_403_on_admin_pages(client, path):
    login(client, "demo@campus.edu", "demo123")
    assert client.get(path).status_code == 403


def test_admin_can_view_all_users(client, app):
    extra = User(name="待查看同学", email="extra.list@campus.edu", role="user")
    extra.set_password("extra123")
    db.session.add(extra)
    db.session.commit()

    login(client, "admin@campus.edu", "admin123")
    response = client.get("/admin/users")
    assert response.status_code == 200

    text = response.get_data(as_text=True)
    assert "admin@campus.edu" in text
    assert "demo@campus.edu" in text
    assert "extra.list@campus.edu" in text


def test_admin_can_toggle_role_of_other_user(client, app):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    login(client, "admin@campus.edu", "admin123")

    response = client.post(
        f"/admin/users/{demo.id}/toggle-role",
        follow_redirects=True,
    )
    assert response.status_code == 200
    db.session.expire_all()
    assert db.session.get(User, demo.id).role == "admin"

    response = client.post(
        f"/admin/users/{demo.id}/toggle-role",
        follow_redirects=True,
    )
    assert response.status_code == 200
    db.session.expire_all()
    assert db.session.get(User, demo.id).role == "user"


def test_admin_cannot_change_own_role(client, app):
    admin = User.query.filter_by(email="admin@campus.edu").first()
    login(client, "admin@campus.edu", "admin123")

    response = client.post(
        f"/admin/users/{admin.id}/toggle-role",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "不能修改自己的管理员身份" in response.get_data(as_text=True)

    db.session.expire_all()
    assert db.session.get(User, admin.id).role == "admin"


def test_normal_user_cannot_post_toggle_role(client, app):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    target = User(name="被切换对象", email="target@campus.edu", role="user")
    target.set_password("target123")
    db.session.add(target)
    db.session.commit()

    login(client, "demo@campus.edu", "demo123")
    response = client.post(f"/admin/users/{target.id}/toggle-role")
    assert response.status_code == 403

    db.session.expire_all()
    assert db.session.get(User, target.id).role == "user"
    assert demo.role == "user"


def test_admin_row_shows_current_account_without_toggle_button(client, app):
    admin = User.query.filter_by(email="admin@campus.edu").first()
    login(client, "admin@campus.edu", "admin123")

    response = client.get("/admin/users")
    assert response.status_code == 200
    text = response.get_data(as_text=True)

    assert "当前账号" in text

    # 管理员自己那一行不应出现切换角色的按钮
    row_start = text.find(admin.email)
    row_end = text.find("</tr>", row_start)
    own_row = text[row_start:row_end]
    assert "设为管理员" not in own_row
    assert "设为普通用户" not in own_row
