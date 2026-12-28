import base64
import io
import re

import pytest

from app.extensions import db
from app.models import Item, User
from tests.conftest import login

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def item_form(**overrides):
    data = {
        "title": "东操场白色耳机",
        "description": "在操场看台捡到一副白色头戴式耳机。",
        "item_type": "found",
        "category": "电子产品",
        "location": "东操场看台",
        "event_time": "2026-12-27T10:30",
        "contact": "13900002222",
    }
    data.update(overrides)
    return data


def upload_form(**overrides):
    return {**item_form(), "image": (io.BytesIO(PNG_BYTES), "photo.png")}


@pytest.fixture
def upload_dir(app, tmp_path):
    path = tmp_path / "uploads"
    app.config["UPLOAD_FOLDER"] = str(path)
    return path


@pytest.fixture
def demo_user(app):
    return User.query.filter_by(email="demo@campus.edu").first()


@pytest.fixture
def other_user(app):
    user = User(name="另一位同学", email="other@campus.edu", role="user")
    user.set_password("other123")
    db.session.add(user)
    db.session.commit()
    return user


def create_item(owner, **fields):
    data = {
        "title": "图书馆黑色双肩包",
        "description": "包里有笔记本和蓝色挂件。",
        "item_type": "lost",
        "category": "其他",
        "location": "图书馆三楼",
        "contact": "13800001111",
        "owner_id": owner.id,
    }
    data.update(fields)
    item = Item(**data)
    db.session.add(item)
    db.session.commit()
    return item


def test_publish_with_image(client, upload_dir):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/items/new", data=upload_form(), content_type="multipart/form-data"
    )
    assert response.status_code == 302
    item = Item.query.filter_by(title="东操场白色耳机").first()
    assert item is not None
    assert item.owner.email == "demo@campus.edu"
    assert item.status == "open"
    # 文件名用随机 UUID，扩展名统一成小写
    assert re.fullmatch(r"[0-9a-f]{32}\.png", item.image_filename)
    assert (upload_dir / item.image_filename).exists()

    response = client.get(f"/items/{item.id}")
    assert f"/static/uploads/{item.image_filename}" in response.get_data(as_text=True)


def test_publish_form_validation(client):
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        "/items/new",
        data=item_form(title="", description="", location=""),
        follow_redirects=True,
    )
    assert "标题、描述和地点为必填项。" in response.get_data(as_text=True)

    response = client.post(
        "/items/new", data=item_form(event_time="2026-13-40 99:99"), follow_redirects=True
    )
    assert "丢失/拾获时间格式不正确。" in response.get_data(as_text=True)
    assert Item.query.count() == 0


def test_publish_rejects_bad_image_extension(client, upload_dir):
    login(client, "demo@campus.edu", "demo123")
    data = {**item_form(), "image": (io.BytesIO(b"hello"), "notes.txt")}
    response = client.post(
        "/items/new", data=data, content_type="multipart/form-data", follow_redirects=True
    )
    text = response.get_data(as_text=True)
    assert "图片仅支持 PNG、JPG、JPEG、GIF、WEBP 格式。" in text
    # 出错后表单里填过的标题还在
    assert "东操场白色耳机" in text
    assert Item.query.count() == 0
    assert not upload_dir.exists() or not any(upload_dir.iterdir())


def test_publish_rejects_empty_image(client, upload_dir):
    login(client, "demo@campus.edu", "demo123")
    data = {**item_form(), "image": (io.BytesIO(b""), "empty.png")}
    response = client.post(
        "/items/new", data=data, content_type="multipart/form-data", follow_redirects=True
    )
    assert "图片文件是空的，请重新选择。" in response.get_data(as_text=True)
    assert Item.query.count() == 0


def test_publish_rejects_too_large_image(client, app, upload_dir):
    login(client, "demo@campus.edu", "demo123")

    # 1. 整个请求超过 MAX_CONTENT_LENGTH，走 413 页面
    big = io.BytesIO(b"0" * (5 * 1024 * 1024 + 10))
    data = {**item_form(), "image": (big, "big.jpg")}
    response = client.post("/items/new", data=data, content_type="multipart/form-data")
    assert response.status_code == 413
    assert "上传文件过大" in response.get_data(as_text=True)

    # 2. 放宽请求上限后，save_image 里的 5MB 单文件校验也要拦住
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    big = io.BytesIO(b"0" * (5 * 1024 * 1024 + 1))
    data = {**item_form(), "image": (big, "big.jpg")}
    response = client.post(
        "/items/new", data=data, content_type="multipart/form-data", follow_redirects=True
    )
    assert "图片大小不能超过 5MB。" in response.get_data(as_text=True)
    assert Item.query.count() == 0


def test_edit_by_owner_keeps_image_when_no_new_file(client, upload_dir, demo_user):
    item = create_item(demo_user, image_filename="old.png")
    (upload_dir).mkdir(parents=True, exist_ok=True)
    (upload_dir / "old.png").write_bytes(PNG_BYTES)

    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        f"/items/{item.id}/edit",
        data=item_form(title="东操场白色耳机（已更新）", category="其他"),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "信息已更新。" in response.get_data(as_text=True)
    db.session.expire_all()
    updated = db.session.get(Item, item.id)
    assert updated.title == "东操场白色耳机（已更新）"
    assert updated.category == "其他"
    assert updated.image_filename == "old.png"
    assert (upload_dir / "old.png").exists()


def test_edit_permission(client, demo_user, other_user):
    item = create_item(demo_user)

    response = client.get(f"/items/{item.id}/edit")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]

    login(client, "other@campus.edu", "other123")
    assert client.get(f"/items/{item.id}/edit").status_code == 403
    response = client.post(f"/items/{item.id}/edit", data=item_form(title="别人改的"))
    assert response.status_code == 403
    db.session.expire_all()
    assert db.session.get(Item, item.id).title == "图书馆黑色双肩包"

    client.post("/auth/logout")
    login(client, "admin@campus.edu", "admin123")
    response = client.post(
        f"/items/{item.id}/edit", data=item_form(title="管理员改的"), follow_redirects=True
    )
    assert response.status_code == 200
    db.session.expire_all()
    assert db.session.get(Item, item.id).title == "管理员改的"


def test_edit_rejects_resolved_or_closed_item(client, demo_user):
    item = create_item(demo_user, status="closed")
    login(client, "demo@campus.edu", "demo123")
    response = client.post(
        f"/items/{item.id}/edit", data=item_form(title="关闭后还能改"), follow_redirects=True
    )
    assert "已解决或已关闭的信息不能再编辑。" in response.get_data(as_text=True)
    db.session.expire_all()
    assert db.session.get(Item, item.id).title == "图书馆黑色双肩包"


def test_edit_replaces_image_and_removes_old(client, upload_dir, demo_user):
    item = create_item(demo_user)
    login(client, "demo@campus.edu", "demo123")

    first = client.post(
        f"/items/{item.id}/edit",
        data={**item_form(), "image": (io.BytesIO(PNG_BYTES), "first.PNG")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert first.status_code == 200
    db.session.expire_all()
    old_name = db.session.get(Item, item.id).image_filename
    assert old_name.endswith(".png")
    assert (upload_dir / old_name).exists()

    second = client.post(
        f"/items/{item.id}/edit",
        data={**item_form(), "image": (io.BytesIO(PNG_BYTES), "second.jpg")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert second.status_code == 200
    db.session.expire_all()
    new_name = db.session.get(Item, item.id).image_filename
    assert new_name.endswith(".jpg")
    assert new_name != old_name
    assert not (upload_dir / old_name).exists()
    assert (upload_dir / new_name).exists()


def test_edit_keeps_old_image_when_new_image_invalid(client, upload_dir, demo_user):
    item = create_item(demo_user, image_filename="old.png")
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / "old.png").write_bytes(PNG_BYTES)
    login(client, "demo@campus.edu", "demo123")

    response = client.post(
        f"/items/{item.id}/edit",
        data={**item_form(title="改了标题"), "image": (io.BytesIO(b"x"), "a.exe")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "图片仅支持" in text
    assert "改了标题" in text
    db.session.expire_all()
    updated = db.session.get(Item, item.id)
    assert updated.title == "图书馆黑色双肩包"
    assert updated.image_filename == "old.png"
    assert (upload_dir / "old.png").exists()
