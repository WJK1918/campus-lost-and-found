from urllib.parse import parse_qs, urlsplit

import pytest

from app.models import User
from tests.conftest import login


def test_password_is_stored_as_hash(client):
    client.post(
        "/auth/register",
        data={
            "name": "新同学",
            "email": "new@campus.edu",
            "password": "secret123",
            "confirm": "secret123",
        },
        follow_redirects=True,
    )

    user = User.query.filter_by(email="new@campus.edu").first()
    assert user is not None
    assert user.password_hash != "secret123"
    assert user.check_password("secret123")
    assert not user.check_password("wrong-password")


def test_register_rejects_mismatched_passwords(client):
    response = client.post(
        "/auth/register",
        data={
            "name": "新同学",
            "email": "new@campus.edu",
            "password": "secret123",
            "confirm": "secret456",
        },
        follow_redirects=True,
    )

    assert "两次输入的密码不一致" in response.get_data(as_text=True)
    assert User.query.filter_by(email="new@campus.edu").first() is None


def test_register_rejects_short_password(client):
    response = client.post(
        "/auth/register",
        data={
            "name": "新同学",
            "email": "new@campus.edu",
            "password": "12345",
            "confirm": "12345",
        },
        follow_redirects=True,
    )

    assert "密码至少需要 6 位" in response.get_data(as_text=True)
    assert User.query.filter_by(email="new@campus.edu").first() is None


def test_register_rejects_invalid_email(client):
    response = client.post(
        "/auth/register",
        data={
            "name": "新同学",
            "email": "not-an-email",
            "password": "secret123",
            "confirm": "secret123",
        },
        follow_redirects=True,
    )

    assert "请输入有效的邮箱地址" in response.get_data(as_text=True)


def test_register_rejects_duplicate_email(client):
    response = client.post(
        "/auth/register",
        data={
            "name": "另一个演示同学",
            "email": "demo@campus.edu",
            "password": "secret123",
            "confirm": "secret123",
        },
        follow_redirects=True,
    )

    assert "该邮箱已经注册" in response.get_data(as_text=True)
    assert User.query.filter_by(email="demo@campus.edu").count() == 1


def test_login_with_wrong_password_is_rejected(client):
    response = client.post(
        "/auth/login",
        data={"email": "demo@campus.edu", "password": "wrong-password"},
        follow_redirects=True,
    )

    assert "邮箱或密码不正确" in response.get_data(as_text=True)
    response = client.get("/my/items")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_logout_clears_login_state(client):
    login(client, "demo@campus.edu", "demo123")
    assert client.get("/my/items").status_code == 200

    response = client.post("/auth/logout", follow_redirects=True)
    assert "你已安全退出登录" in response.get_data(as_text=True)

    response = client.get("/my/items")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_login_redirects_back_to_original_page(client):
    response = client.get("/items/new")
    assert response.status_code == 302
    location = response.headers["Location"]
    assert "/auth/login" in location

    next_url = parse_qs(urlsplit(location).query)["next"][0]
    response = client.post(
        "/auth/login",
        data={
            "email": "demo@campus.edu",
            "password": "demo123",
            "next": next_url,
        },
    )
    assert response.status_code == 302
    assert urlsplit(response.headers["Location"]).path == "/items/new"
    assert client.get("/items/new").status_code == 200


@pytest.mark.parametrize(
    "next_url",
    ["https://evil.example.com", "//evil.example.com"],
)
def test_login_ignores_external_next(client, next_url):
    response = client.post(
        "/auth/login",
        data={
            "email": "demo@campus.edu",
            "password": "demo123",
            "next": next_url,
        },
    )

    assert response.status_code == 302
    location = response.headers["Location"]
    assert "evil.example.com" not in location
    # 回退到站内首页（首页有两个路由：/ 和 /items）
    assert urlsplit(location).path in ("/", "/items")


def test_auth_forms_have_csrf_token_and_require_it(client, app):
    app.config["WTF_CSRF_ENABLED"] = True

    page = client.get("/auth/login").get_data(as_text=True)
    assert 'name="csrf_token"' in page

    response = client.post(
        "/auth/login",
        data={"email": "demo@campus.edu", "password": "demo123"},
    )
    assert response.status_code == 400
