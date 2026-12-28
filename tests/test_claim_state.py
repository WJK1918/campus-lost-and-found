import pytest

from app.extensions import db
from app.models import Claim, Item, Notification, User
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


@pytest.fixture
def admin(app):
    return make_user("管理员", "admin2@campus.edu", role="admin")


def test_admin_can_approve_and_reject(client, owner, applicant, second_applicant, admin):
    approve_item = make_item(owner.id, title="待通过的信息")
    reject_item = make_item(owner.id, title="待驳回的信息")
    login_as(client, applicant)
    submit_claim(client, approve_item.id)
    login_as(client, second_applicant)
    submit_claim(client, reject_item.id)
    approve_claim = Claim.query.filter_by(item_id=approve_item.id).first()
    reject_claim = Claim.query.filter_by(item_id=reject_item.id).first()

    login_as(client, admin)
    response = client.post(f"/claims/{approve_claim.id}/approve", follow_redirects=True)
    assert response.status_code == 200
    assert "已通过该申请" in response.get_data(as_text=True)

    response = client.post(f"/claims/{reject_claim.id}/reject", follow_redirects=True)
    assert response.status_code == 200
    assert "已驳回该申请" in response.get_data(as_text=True)

    refresh()
    assert db.session.get(Claim, approve_claim.id).status == "approved"
    assert db.session.get(Item, approve_item.id).status == "resolved"
    assert db.session.get(Claim, reject_claim.id).status == "rejected"
    assert db.session.get(Item, reject_item.id).status == "open"


def test_repeated_review_does_not_change_processed_claim(
    client, owner, applicant, second_applicant
):
    item = make_item(owner.id)
    login_as(client, applicant)
    submit_claim(client, item.id)
    login_as(client, second_applicant)
    submit_claim(client, item.id)
    first = Claim.query.filter_by(item_id=item.id, claimant_id=applicant.id).first()
    second = Claim.query.filter_by(item_id=item.id, claimant_id=second_applicant.id).first()

    login_as(client, owner)
    client.post(f"/claims/{first.id}/approve", follow_redirects=True)
    notification_count = Notification.query.count()
    for action in ("approve", "reject"):
        response = client.post(f"/claims/{first.id}/{action}", follow_redirects=True)
        assert "已经处理过" in response.get_data(as_text=True)

    refresh()
    assert db.session.get(Claim, first.id).status == "approved"
    assert db.session.get(Claim, second.id).status == "rejected"
    assert db.session.get(Item, item.id).status == "resolved"
    assert Notification.query.count() == notification_count

    # 已驳回的申请同样不能被再次审核
    other_item = make_item(owner.id, title="另一条信息")
    login_as(client, applicant)
    submit_claim(client, other_item.id)
    rejected = Claim.query.filter_by(item_id=other_item.id).first()
    login_as(client, owner)
    client.post(f"/claims/{rejected.id}/reject", follow_redirects=True)
    rejected_notification_count = Notification.query.count()
    for action in ("approve", "reject"):
        response = client.post(f"/claims/{rejected.id}/{action}", follow_redirects=True)
        assert "已经处理过" in response.get_data(as_text=True)

    refresh()
    assert db.session.get(Claim, rejected.id).status == "rejected"
    assert db.session.get(Item, other_item.id).status == "open"
    assert Notification.query.count() == rejected_notification_count


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_approve_blocked_when_item_not_open_or_pending(client, owner, applicant, status):
    item = make_item(owner.id, status=status)
    claim = make_claim(item.id, applicant.id)
    login_as(client, owner)

    response = client.post(f"/claims/{claim.id}/approve", follow_redirects=True)

    assert response.status_code == 200
    assert "不能再通过申请" in response.get_data(as_text=True)
    refresh()
    assert db.session.get(Claim, claim.id).status == "pending"
    assert db.session.get(Item, item.id).status == status


def test_reject_keeps_item_pending_until_last_claim(
    client, owner, applicant, second_applicant
):
    item = make_item(owner.id)
    login_as(client, applicant)
    submit_claim(client, item.id)
    login_as(client, second_applicant)
    submit_claim(client, item.id)
    first = Claim.query.filter_by(item_id=item.id, claimant_id=applicant.id).first()
    second = Claim.query.filter_by(item_id=item.id, claimant_id=second_applicant.id).first()

    login_as(client, owner)
    client.post(f"/claims/{first.id}/reject", follow_redirects=True)
    refresh()
    assert db.session.get(Claim, first.id).status == "rejected"
    assert db.session.get(Item, item.id).status == "pending"

    response = client.post(f"/claims/{second.id}/reject", follow_redirects=True)
    assert "已驳回该申请" in response.get_data(as_text=True)
    refresh()
    assert db.session.get(Claim, second.id).status == "rejected"
    assert db.session.get(Item, item.id).status == "open"


def test_cancel_reopens_item_only_when_last_pending(
    client, owner, applicant, second_applicant
):
    item = make_item(owner.id)
    login_as(client, applicant)
    submit_claim(client, item.id)
    login_as(client, second_applicant)
    submit_claim(client, item.id)
    first = Claim.query.filter_by(item_id=item.id, claimant_id=applicant.id).first()
    second = Claim.query.filter_by(item_id=item.id, claimant_id=second_applicant.id).first()

    login_as(client, applicant)
    response = client.post(f"/claims/{first.id}/cancel", follow_redirects=True)
    assert response.status_code == 200
    assert "申请已取消" in response.get_data(as_text=True)
    refresh()
    assert db.session.get(Claim, first.id).status == "cancelled"
    assert db.session.get(Item, item.id).status == "pending"

    response = client.post(f"/claims/{first.id}/cancel", follow_redirects=True)
    assert "只有待审核的申请可以取消" in response.get_data(as_text=True)
    refresh()
    assert db.session.get(Claim, first.id).status == "cancelled"

    login_as(client, second_applicant)
    client.post(f"/claims/{second.id}/cancel", follow_redirects=True)
    refresh()
    assert db.session.get(Claim, second.id).status == "cancelled"
    assert db.session.get(Item, item.id).status == "open"


def test_applicant_cannot_cancel_others_claim(client, owner, applicant, second_applicant):
    item = make_item(owner.id)
    login_as(client, applicant)
    submit_claim(client, item.id)
    claim = Claim.query.filter_by(item_id=item.id).first()

    login_as(client, second_applicant)
    assert client.post(f"/claims/{claim.id}/cancel").status_code == 403

    refresh()
    assert db.session.get(Claim, claim.id).status == "pending"
    assert db.session.get(Item, item.id).status == "pending"
