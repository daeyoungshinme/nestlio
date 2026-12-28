from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.financial_goal import FinancialGoal
from app.models.notification_log import NotificationLog
from app.models.transaction import Transaction
from app.models.wish_item import WishItem, WishItemVote
from app.services import goal_service, notification_settings_service, transaction_service, wish_item_service
from app.services.transaction_service import InvalidTransactionReferenceError
from tests.factories import make_user

NOW = datetime(2026, 12, 28, 12, 0)


def _item(db, user, **overrides):
    values = {"name": "로봇청소기", "price": Decimal("700000"), "priority": "normal", "url": None, "memo": None}
    values.update(overrides)
    return wish_item_service.create_item(db, **values, created_by=user.id)


def _buy(db, item, user, **overrides):
    values = {
        "record_transaction": True,
        "amount": Decimal("650000"),
        "bought_at": date(2026, 12, 20),
        "category_id": None,
        "account_id": None,
        "card_id": None,
        "payment_method": None,
        "owner_user_id": None,
    }
    values.update(overrides)
    return wish_item_service.buy(db, item.id, **values, created_by=user.id)


def _logs(db, notif_type):
    return db.query(NotificationLog).filter(NotificationLog.notif_type == notif_type).order_by(NotificationLog.id).all()


def test_list_orders_open_by_priority_then_created_and_sums_open(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    low = _item(db, user, name="캠핑 의자", price=Decimal("80000"), priority="low")
    first = _item(db, user, name="소파", price=Decimal("1200000"))
    high = _item(db, user, name="전기밥솥", price=Decimal("200000"), priority="high")
    second = _item(db, user, name="공기청정기", price=Decimal("300000"))
    dropped = _item(db, user, name="안마의자", price=Decimal("3000000"))
    wish_item_service.drop(db, dropped.id)
    bought = _item(db, user, name="커피머신", price=Decimal("400000"))
    _buy(db, bought, user, record_transaction=False)

    view = wish_item_service.list_view(db)
    assert [i.id for i in view["open"]] == [high.id, first.id, second.id, low.id]
    assert [i.id for i in view["bought"]] == [bought.id]
    assert [i.id for i in view["dropped"]] == [dropped.id]
    assert view["open_total"] == Decimal("1780000")


def test_vote_rules_creator_cannot_vote_and_same_vote_clears(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    item = _item(db, user)

    with pytest.raises(wish_item_service.WishVoteNotAllowedError):
        wish_item_service.vote(db, item.id, user_id=user.id, value="like")

    _, value = wish_item_service.vote(db, item.id, user_id=partner.id, value="like")
    assert value == "like"
    item, value = wish_item_service.vote(db, item.id, user_id=partner.id, value="rethink")
    assert value == "rethink" and [(v.user_id, v.vote) for v in item.votes] == [(partner.id, "rethink")]
    item, value = wish_item_service.vote(db, item.id, user_id=partner.id, value="rethink")
    assert value is None and item.votes == []
    assert wish_item_service.vote(db, 99999, user_id=partner.id, value="like") is None


def test_buy_records_expense_and_links_it(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    item = _item(db, user)

    item, tx = _buy(db, item, user, category_id=seeded_db["food"].id, owner_user_id=partner.id)

    assert (item.status, item.bought_at, item.transaction_id) == ("bought", date(2026, 12, 20), tx.id)
    assert (tx.type, tx.amount, tx.description, tx.owner_user_id, tx.transaction_date) == (
        "expense",
        Decimal("650000"),
        "로봇청소기",
        partner.id,
        date(2026, 12, 20),
    )
    # 산 것에는 의견·다시 사기·접기를 받지 않는다
    with pytest.raises(wish_item_service.WishItemStateError):
        _buy(db, item, user, category_id=seeded_db["food"].id)
    with pytest.raises(wish_item_service.WishItemStateError):
        wish_item_service.vote(db, item.id, user_id=partner.id, value="like")
    with pytest.raises(wish_item_service.WishItemStateError):
        wish_item_service.drop(db, item.id)
    with pytest.raises(wish_item_service.WishItemStateError):
        wish_item_service.reopen(db, item.id)
    assert db.query(Transaction).count() == 1


def test_buy_without_recording_keeps_only_the_date(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item, tx = _buy(db, _item(db, user), user, record_transaction=False)
    assert tx is None and (item.status, item.transaction_id) == ("bought", None)
    assert db.query(Transaction).count() == 0


@pytest.mark.parametrize("category_key", [None, "salary"])
def test_buy_needs_a_spending_category(seeded_db, category_key):
    db, user = seeded_db["db"], seeded_db["user"]
    item = _item(db, user)
    category_id = seeded_db[category_key].id if category_key else None
    with pytest.raises(wish_item_service.WishCategoryError):
        _buy(db, item, user, category_id=category_id)
    db.refresh(item)
    assert item.status == "open" and db.query(Transaction).count() == 0


def test_buy_rolls_back_when_the_transaction_is_invalid(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = _item(db, user)
    with pytest.raises(InvalidTransactionReferenceError):
        _buy(db, item, user, category_id=seeded_db["food"].id, account_id=99999)
    db.refresh(item)
    assert (item.status, item.bought_at) == ("open", None)
    assert db.query(Transaction).count() == 0


def test_savings_category_cannot_record_a_purchase(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings = Category(name="적금", type="fixed", is_savings=True, color="#000", sort_order=0)
    db.add(savings)
    db.commit()
    with pytest.raises(wish_item_service.WishCategoryError):
        _buy(db, _item(db, user), user, category_id=savings.id)


def test_deleting_the_transaction_keeps_the_item_bought(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item, tx = _buy(db, _item(db, user), user, category_id=seeded_db["food"].id)
    transaction_service.delete_transaction(db, tx.id)
    db.refresh(item)
    assert (item.status, item.transaction_id) == ("bought", None)


def test_drop_and_reopen(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = wish_item_service.drop(db, _item(db, user).id)
    assert item.status == "dropped"
    with pytest.raises(wish_item_service.WishItemStateError):
        wish_item_service.drop(db, item.id)
    assert wish_item_service.reopen(db, item.id).status == "open"
    assert wish_item_service.drop(db, 99999) is None


def test_make_goal_creates_a_long_term_goal_at_the_end(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    goal_service.create_goal(
        db, priority=3, name="여행", target_age=None, required_amount=Decimal("2000000"), monthly_saving_amount=Decimal(0)
    )
    item = _item(db, user, name="새 차", price=Decimal("30000000"))

    item, goal = wish_item_service.make_goal(db, item.id, created_by=user.id, now=NOW)

    assert item.goal_id == goal.id
    assert (goal.kind, goal.name, goal.required_amount, goal.priority) == ("goal", "새 차", Decimal("30000000"), 4)
    with pytest.raises(wish_item_service.WishGoalLinkedError):
        wish_item_service.make_goal(db, item.id, created_by=user.id, now=NOW)
    assert db.query(FinancialGoal).count() == 2

    # 목표를 지우면 연결만 빈다 — 다시 목표로 만들 수 있다
    goal_service.delete_goal(db, goal.id)
    db.refresh(item)
    assert item.goal_id is None and item.status == "open"


def test_make_goal_only_for_open_items(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = wish_item_service.drop(db, _item(db, user).id)
    with pytest.raises(wish_item_service.WishItemStateError):
        wish_item_service.make_goal(db, item.id, created_by=user.id, now=NOW)
    assert db.query(FinancialGoal).count() == 0


def test_delete_removes_votes_but_keeps_transaction_and_goal(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    item = _item(db, user)
    wish_item_service.vote(db, item.id, user_id=partner.id, value="like")
    _, goal = wish_item_service.make_goal(db, item.id, created_by=user.id, now=NOW)
    _, tx = _buy(db, item, user, category_id=seeded_db["food"].id)

    assert wish_item_service.delete_item(db, item.id) is True
    assert db.query(WishItem).count() == 0 and db.query(WishItemVote).count() == 0
    assert db.get(Transaction, tx.id) is not None and db.get(FinancialGoal, goal.id) is not None
    assert wish_item_service.delete_item(db, item.id) is False


def test_update_changes_fields_even_after_buying(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item, _ = _buy(db, _item(db, user), user, record_transaction=False)
    fields = {"name": "로봇청소기 2", "price": Decimal("690000"), "priority": "high", "url": "https://example.com", "memo": "할인"}
    item = wish_item_service.update_item(db, item.id, fields)
    assert (item.name, item.price, item.priority, item.url, item.memo, item.status) == (
        "로봇청소기 2",
        Decimal("690000"),
        "high",
        "https://example.com",
        "할인",
        "bought",
    )
    assert wish_item_service.update_item(db, 99999, fields) is None


def test_notifies_partner_on_add_and_creator_on_vote(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db, display_name="지은")
    item = _item(db, user, price=Decimal("350000"))

    wish_item_service.notify_added_best_effort(db, item, user, now=NOW)
    added = _logs(db, "wish_item")
    assert len(added) == 1 and added[0].related_type == "wish_item" and added[0].related_id == item.id
    assert "로봇청소기 350,000원" in added[0].detail

    item, value = wish_item_service.vote(db, item.id, user_id=partner.id, value="rethink")
    wish_item_service.notify_voted_best_effort(db, item, partner, value, now=NOW)
    voted = _logs(db, "wish_item_vote")
    assert len(voted) == 1 and voted[0].detail == "지은님이 '로봇청소기'에 다시 생각해 보자고 했어요"

    # 의견을 지우면 알리지 않는다
    item, value = wish_item_service.vote(db, item.id, user_id=partner.id, value="rethink")
    wish_item_service.notify_voted_best_effort(db, item, partner, value, now=NOW)
    assert len(_logs(db, "wish_item_vote")) == 1


def test_no_notification_when_alone_or_toggle_off(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = _item(db, user)
    wish_item_service.notify_added_best_effort(db, item, user, now=NOW)
    assert _logs(db, "wish_item") == []

    make_user(db)
    notification_settings_service.set_prefs(db, {"wish_item": False}, updated_by=user.id)
    wish_item_service.notify_added_best_effort(db, item, user, now=NOW)
    assert _logs(db, "wish_item") == []
