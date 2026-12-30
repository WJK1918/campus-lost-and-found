from app.extensions import db
from app.models import Item, User
from tests.conftest import login


def create_item(owner, title, status="open"):
    item = Item(
        title=title,
        description="测试信息",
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


def test_my_items_only_shows_own(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    admin = User.query.filter_by(email="admin@campus.edu").first()
    create_item(demo, "我的寻物信息")
    create_item(admin, "管理员发布的信息")

    login(client, "demo@campus.edu", "demo123")
    text = client.get("/my/items").get_data(as_text=True)
    assert "我的寻物信息" in text
    assert "管理员发布的信息" not in text
    assert "全部 1" in text and "可申请 1" in text
    assert "已解决 0" in text


def test_my_items_filter_by_status(client):
    demo = User.query.filter_by(email="demo@campus.edu").first()
    create_item(demo, "我的寻物信息")
    create_item(demo, "我的已关闭信息", status="closed")

    login(client, "demo@campus.edu", "demo123")
    text = client.get("/my/items").get_data(as_text=True)
    assert "全部 2" in text
    assert "可申请 1" in text
    assert "已关闭 1" in text

    text = client.get("/my/items?status=closed").get_data(as_text=True)
    assert "我的已关闭信息" in text
    assert "我的寻物信息" not in text

    text = client.get("/my/items?status=resolved").get_data(as_text=True)
    assert "这个状态下没有信息" in text

    # 乱传 status 时当作全部处理
    text = client.get("/my/items?status=xxx").get_data(as_text=True)
    assert "我的寻物信息" in text
    assert "我的已关闭信息" in text


def test_my_items_requires_login(client):
    response = client.get("/my/items")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
