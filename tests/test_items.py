import io
import re

import pytest
from PIL import Image

from app.extensions import db
from app.models import Item, User
from tests.conftest import login


def photo(fmt="PNG"):
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), "blue").save(stream, fmt)
    return stream.getvalue()


def form(**changes):
    data = dict(title="白色耳机", description="头戴式耳机", location="操场看台",
                item_type="found", category="电子产品", event_time="2026-12-27T10:30")
    return {**data, **changes}


@pytest.fixture
def uploads(app, tmp_path):
    path = tmp_path / "uploads"
    app.config["UPLOAD_FOLDER"] = str(path)
    return path


@pytest.fixture
def owner(client):
    login(client, "demo@campus.edu", "demo123")
    return client


@pytest.fixture
def item(owner, uploads):
    data = form(item_type="lost", category="其他", image=(io.BytesIO(photo()), "old.PNG"))
    assert owner.post("/items/new", data=data).status_code == 302
    return Item.query.one()


@pytest.mark.parametrize("ext, fmt", [
    ("PNG", "PNG"), ("jpg", "JPEG"), ("jpeg", "JPEG"), ("gif", "GIF"), ("webp", "WEBP"),
])
def test_publish(owner, uploads, ext, fmt):
    content = photo(fmt)
    if fmt == "PNG":
        content = content.ljust(5 * 1024 * 1024, b"\0")
    data = form(image=(io.BytesIO(content), "photo." + ext))
    assert owner.post("/items/new", data=data).status_code == 302
    entry = Item.query.one()
    assert entry.owner.email == "demo@campus.edu" and entry.status == "open"
    assert re.fullmatch(r"[0-9a-f]{32}\." + ext.lower(), entry.image_filename)
    assert (uploads / entry.image_filename).read_bytes() == content
    detail = owner.get(f"/items/{entry.id}").text
    assert f"/static/uploads/{entry.image_filename}" in detail
    for url in ("/", "/my/items"):
        assert entry.title in owner.get(url).text


@pytest.mark.parametrize("changes, message", [
    ({"title": "  "}, "必填项"), ({"location": ""}, "必填项"), ({"description": ""}, "必填项"),
    ({"event_time": "2026-13-40"}, "时间格式"), ({"category": "无效"}, "分类不正确"),
    ({"item_type": "unknown"}, "类型不正确"),
])
def test_invalid_form(owner, changes, message):
    assert message in owner.post("/items/new", data=form(**changes)).text
    assert Item.query.count() == 0


@pytest.mark.parametrize("name, content, message", [
    ("notes.txt", b"hello", "图片仅支持"), ("empty.png", b"", "图片文件是空的"),
    ("bad.png", b"hello", "图片无法读取"), ("photo.jpg", photo(), "图片无法读取"),
    ("large.png", b"x" * (5 * 1024 * 1024 + 1), "图片大小不能超过"),
], ids=["extension", "empty", "invalid", "mismatch", "oversize"])
def test_bad_image(owner, uploads, name, content, message):
    data = form(image=(io.BytesIO(content), name))
    result = owner.post("/items/new", data=data)
    assert message in result.text and "白色耳机" in result.text
    assert Item.query.count() == 0
    assert not uploads.exists() or not any(uploads.iterdir())


def test_request_limit(owner):
    data = form(image=(io.BytesIO(b"x" * (6 * 1024 * 1024)), "large.png"))
    response = owner.post("/items/new", data=data)
    assert response.status_code == 413 and "上传文件过大" in response.text


def test_edit_image(owner, item, uploads):
    url = f"/items/{item.id}/edit"
    old = uploads / item.image_filename
    assert owner.post(url, data=form(title="改了标题")).status_code == 302
    db.session.refresh(item)
    assert item.title == "改了标题" and item.category == "电子产品"
    assert old.name == item.image_filename and old.exists()
    data = form(image=(io.BytesIO(photo("JPEG")), "new.jpg"))
    assert owner.post(url, data=data).status_code == 302
    db.session.refresh(item)
    assert item.image_filename.endswith(".jpg") and not old.exists()
    assert (uploads / item.image_filename).exists()


def test_failed_edit_preserves_form_and_old_image(owner, item, uploads):
    old = item.image_filename
    data = form(title="改了标题", image=(io.BytesIO(b"bad"), "bad.png"))
    text = owner.post(f"/items/{item.id}/edit", data=data).text
    assert "图片无法读取" in text and "改了标题" in text
    assert 'value="found" checked' in text and 'value="电子产品" selected' in text
    db.session.refresh(item)
    assert item.title == "白色耳机" and item.image_filename == old
    assert (uploads / old).exists()


@pytest.mark.parametrize("status", ["closed", "resolved"])
def test_finished_item_cannot_be_edited(owner, item, status):
    item.status = status
    db.session.commit()
    result = owner.post(f"/items/{item.id}/edit", data=form(title="不应修改"), follow_redirects=True)
    assert "不能再编辑" in result.text
    db.session.refresh(item)
    assert item.title == "白色耳机"


def test_manage_permissions(client, item):
    url = f"/items/{item.id}"
    client.post("/auth/logout")
    assert "/auth/login" in client.get(url + "/edit").location
    user = User(name="另一位同学", email="other@campus.edu", role="user")
    user.set_password("other123")
    db.session.add(user)
    db.session.commit()
    login(client, user.email, "other123")
    assert client.get(url + "/edit").status_code == 403
    assert client.post(url + "/edit", data=form(title="别人改的")).status_code == 403
    assert client.post(url + "/close").status_code == 403
    db.session.refresh(item)
    assert item.title == "白色耳机" and item.status == "open"
    client.post("/auth/logout")
    login(client, "admin@campus.edu", "admin123")
    assert client.post(url + "/edit", data=form(title="管理员改的")).status_code == 302
    db.session.refresh(item)
    assert item.title == "管理员改的"


def test_owner_can_close(owner, item):
    assert owner.post(f"/items/{item.id}/close").status_code == 302
    db.session.refresh(item)
    assert item.status == "closed"
