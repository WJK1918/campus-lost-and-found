import pytest

from app.extensions import db
from app.models import Claim, Item, User
from tests.conftest import login


def make_user(name, email, password="pass1234", role="user"):
    user = User(name=name, email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def make_item(owner_id, title="图书馆黑色双肩包", status="open"):
    item = Item(
        title=title,
        description="包内有线性代数教材和蓝色挂件",
        item_type="lost",
        category="其他",
        location="图书馆三楼",
        contact="13800001111",
        status=status,
        owner_id=owner_id,
    )
    db.session.add(item)
    db.session.commit()
    return item


def make_claim(item_id, claimant_id, status="pending", message="包侧袋有校园卡。"):
    claim = Claim(
        item_id=item_id,
        claimant_id=claimant_id,
        message=message,
        status=status,
    )
    db.session.add(claim)
    db.session.commit()
    return claim


def login_as(client, user, password="pass1234"):
    client.post("/auth/logout", follow_redirects=True)
    response = login(client, user.email, password)
    assert response.status_code == 200
    return response


def submit_claim(client, item_id, message="包侧袋有校园卡，挂件是蓝色的。"):
    return client.post(
        f"/claims/items/{item_id}",
        data={"message": message},
        follow_redirects=True,
    )


def refresh():
    db.session.expire_all()


@pytest.fixture
def owner(app):
    return make_user("发布者", "owner@campus.edu")


@pytest.fixture
def applicant(app):
    return make_user("申请人", "applicant@campus.edu")


@pytest.fixture
def second_applicant(app):
    return make_user("第二申请人", "second@campus.edu")


def test_owner_cannot_claim_own_item(client, owner):
    item = make_item(owner.id)
    login_as(client, owner)

    response = submit_claim(client, item.id)

    assert response.status_code == 200
    assert "不能认领自己发布的信息" in response.get_data(as_text=True)
    assert Claim.query.count() == 0
    refresh()
    assert db.session.get(Item, item.id).status == "open"


def test_guest_is_redirected_to_login_for_claim_actions(client, owner, applicant):
    item = make_item(owner.id)
    response = client.post(f"/claims/items/{item.id}", data={"message": "测试"})
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]

    claim = make_claim(item.id, applicant.id)
    item.status = "pending"
    db.session.commit()
    for path in (
        f"/claims/{claim.id}/approve",
        f"/claims/{claim.id}/reject",
        f"/claims/{claim.id}/cancel",
    ):
        response = client.post(path)
        assert response.status_code == 302
        assert "/auth/login" in response.headers["Location"]

    refresh()
    assert Claim.query.count() == 1
    assert db.session.get(Claim, claim.id).status == "pending"


@pytest.mark.parametrize("message", ["", "   "])
def test_claim_requires_message(client, owner, applicant, message):
    item = make_item(owner.id)
    login_as(client, applicant)

    response = submit_claim(client, item.id, message)

    assert response.status_code == 200
    assert "请填写认领说明" in response.get_data(as_text=True)
    assert Claim.query.count() == 0
    refresh()
    assert db.session.get(Item, item.id).status == "open"


def test_duplicate_pending_claim_is_blocked(client, owner, applicant):
    item = make_item(owner.id)
    login_as(client, applicant)

    submit_claim(client, item.id)
    response = submit_claim(client, item.id)

    assert response.status_code == 200
    assert "已经提交过待审核的申请" in response.get_data(as_text=True)
    assert Claim.query.filter_by(item_id=item.id, claimant_id=applicant.id).count() == 1
    refresh()
    assert db.session.get(Item, item.id).status == "pending"


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_cannot_claim_resolved_or_closed_item(client, owner, applicant, status):
    item = make_item(owner.id, status=status)
    login_as(client, applicant)

    response = submit_claim(client, item.id)

    assert response.status_code == 200
    assert "该信息当前不可申请认领" in response.get_data(as_text=True)
    assert Claim.query.count() == 0
    refresh()
    assert db.session.get(Item, item.id).status == status


def test_non_owner_non_admin_cannot_review(client, owner, applicant, second_applicant):
    item = make_item(owner.id)
    login_as(client, applicant)
    submit_claim(client, item.id)
    claim = Claim.query.filter_by(item_id=item.id).first()

    # 申请人本人也不能审核自己的申请
    assert client.post(f"/claims/{claim.id}/approve").status_code == 403

    login_as(client, second_applicant)
    assert client.post(f"/claims/{claim.id}/approve").status_code == 403
    assert client.post(f"/claims/{claim.id}/reject").status_code == 403

    refresh()
    assert db.session.get(Claim, claim.id).status == "pending"
    assert db.session.get(Item, item.id).status == "pending"


def test_my_claims_only_shows_own(client, owner, applicant, second_applicant):
    own_item = make_item(owner.id, title="只属于申请人的物品")
    other_item = make_item(owner.id, title="第二申请人的物品")
    login_as(client, applicant)
    submit_claim(client, own_item.id)
    login_as(client, second_applicant)
    submit_claim(client, other_item.id)

    login_as(client, applicant)
    response = client.get("/claims/my")
    text = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "只属于申请人的物品" in text
    assert "第二申请人的物品" not in text


def test_detail_claim_area_by_role(client, owner, applicant):
    item = make_item(owner.id)

    response = client.get(f"/items/{item.id}")
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "登录后申请认领" in text
    assert "收到的认领申请" not in text

    login_as(client, applicant)
    submit_claim(client, item.id)
    response = client.get(f"/items/{item.id}")
    text = response.get_data(as_text=True)
    assert "申请审核中" in text
    assert "通过申请" not in text

    login_as(client, owner)
    response = client.get(f"/items/{item.id}")
    text = response.get_data(as_text=True)
    assert "收到的认领申请" in text
    assert applicant.name in text
    assert "通过申请" in text
    assert "驳回" in text
    assert "这是你发布的信息" in text


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_detail_shows_ended_for_resolved_or_closed(client, owner, applicant, status):
    item = make_item(owner.id, status=status)
    login_as(client, applicant)

    response = client.get(f"/items/{item.id}")
    text = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "该信息已结束" in text
    assert f"/claims/items/{item.id}" not in text
