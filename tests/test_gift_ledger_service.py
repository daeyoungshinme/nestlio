import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.gift_record import GiftRecord
from app.models.transaction import Transaction
from app.services import gift_ledger_service, transaction_refund_service, transaction_service, user_service
from tests.factories import make_transaction, make_user


def _gift(db, user, **overrides):
    values = {
        "direction": "received",
        "person_name": "김철수",
        "relation": "대학 친구",
        "event_kind": "wedding",
        "event_date": date(2026, 5, 9),
        "amount": Decimal("100000"),
        "side_user_id": None,
        "memo": None,
        "transaction_id": None,
        "record_transaction": False,
        "category_id": None,
        "created_by": user.id,
    }
    values.update(overrides)
    return gift_ledger_service.create_gift(db, **values)


def test_name_key_merges_spacing_and_case():
    assert gift_ledger_service.normalize_name("  김  철수 ") == "김 철수"
    assert gift_ledger_service.name_key("Kim  Chulsoo") == gift_ledger_service.name_key("kim chulsoo")


def test_people_sums_given_and_received_per_name(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift(db, user, person_name="김철수")
    _gift(db, user, person_name=" 김철수 ", direction="given", amount=Decimal("50000"), event_date=date(2026, 9, 1), relation=None)
    _gift(db, user, person_name="이영희", relation="회사", event_date=date(2026, 3, 1))

    people = gift_ledger_service.people(db)
    assert [p["name"] for p in people] == ["김철수", "이영희"]  # 최근 행사 순
    kim = people[0]
    assert (kim["received_total"], kim["given_total"], kim["balance"]) == (Decimal("100000"), Decimal("50000"), Decimal("50000"))
    assert (kim["received_count"], kim["given_count"]) == (1, 1)
    # 최근 기록에 관계가 비었으면 그전 기록의 관계
    assert kim["relation"] == "대학 친구"
    assert kim["last_event_date"] == date(2026, 9, 1)

    assert [p["name"] for p in gift_ledger_service.people(db, query="회사")] == ["이영희"]
    assert [p["name"] for p in gift_ledger_service.people(db, query="철")] == ["김철수"]


def test_history_by_name(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift(db, user)
    _gift(db, user, direction="given", amount=Decimal("70000"), event_date=date(2026, 10, 1))
    _gift(db, user, person_name="다른 사람")

    history = gift_ledger_service.history(db, "김철수 ")
    assert history["name"] == "김철수"
    assert (history["received_total"], history["given_total"]) == (Decimal("100000"), Decimal("70000"))
    assert [g.event_date for g in history["records"]] == [date(2026, 10, 1), date(2026, 5, 9)]

    empty = gift_ledger_service.history(db, " 처음  보는 ")
    assert (empty["name"], empty["records"], empty["given_total"]) == ("처음 보는", [], Decimal("0"))


def test_history_matches_case_and_spacing_but_not_other_names(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift(db, user, person_name="John  Smith")
    _gift(db, user, person_name="john smith", direction="given", amount=Decimal("30000"))
    _gift(db, user, person_name="John Smithson")

    history = gift_ledger_service.history(db, "  JOHN   SMITH ")
    assert len(history["records"]) == 2
    assert (history["received_total"], history["given_total"]) == (Decimal("100000"), Decimal("30000"))


def test_list_filters(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift(db, user, event_date=date(2025, 4, 1))
    _gift(db, user, direction="given", person_name="박민수", memo="부조 봉투", event_date=date(2026, 2, 1))

    assert [g.person_name for g in gift_ledger_service.list_gifts(db)] == ["박민수", "김철수"]
    assert [g.person_name for g in gift_ledger_service.list_gifts(db, direction="received")] == ["김철수"]
    assert [g.person_name for g in gift_ledger_service.list_gifts(db, year=2025)] == ["김철수"]
    assert [g.person_name for g in gift_ledger_service.list_gifts(db, query="봉투")] == ["박민수"]


def test_record_transaction_creates_expense_in_default_category(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    gift = _gift(
        db, user, direction="given", person_name="최지훈", amount=Decimal("50000"), side_user_id=partner.id,
        record_transaction=True,
    )
    tx = db.get(Transaction, gift.transaction_id)
    assert (tx.type, tx.amount, tx.transaction_date) == ("expense", Decimal("50000"), date(2026, 5, 9))
    assert tx.category_id == seeded_db["events"].id
    assert (tx.description, tx.owner_user_id, tx.user_id) == ("최지훈 결혼식", partner.id, user.id)


def test_record_transaction_uses_chosen_category_and_rejects_bad_ones(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    gift = _gift(db, user, direction="given", record_transaction=True, category_id=seeded_db["food"].id)
    assert db.get(Transaction, gift.transaction_id).category_id == seeded_db["food"].id

    for bad in (seeded_db["salary"].id, 99999):
        with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
            _gift(db, user, direction="given", record_transaction=True, category_id=bad)


def test_record_transaction_without_default_category_is_400(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    seeded_db["events"].is_active = False
    db.commit()
    with pytest.raises(gift_ledger_service.GiftCategoryNotFoundError):
        _gift(db, user, direction="given", record_transaction=True)
    assert db.query(Transaction).count() == 0
    assert db.query(GiftRecord).count() == 0


def test_link_existing_expense_once(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    tx = make_transaction(db, user, seeded_db["events"], "100000", date(2026, 5, 9))
    gift = _gift(db, user, direction="given", transaction_id=tx.id)
    assert gift.transaction_id == tx.id

    with pytest.raises(gift_ledger_service.GiftTransactionLinkedError):
        _gift(db, user, direction="given", person_name="다른 사람", transaction_id=tx.id)
    # 같은 기록을 다시 저장하는 건 괜찮다
    fields = {"transaction_id": tx.id, "memo": "봉투"}
    assert gift_ledger_service.update_gift(db, gift.id, fields).memo == "봉투"


def test_link_rejects_income_refund_received_and_both_ways(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    income = make_transaction(db, user, seeded_db["salary"], "100000", date(2026, 5, 9), type_="income")
    expense = make_transaction(db, user, seeded_db["events"], "100000", date(2026, 5, 9))
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="given", transaction_id=income.id)
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="given", transaction_id=99999)
    refund = transaction_refund_service.create_refund(
        db, expense.id, user_id=user.id, amount=Decimal("10000"), transaction_date=date(2026, 5, 10)
    )
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="given", transaction_id=refund.id)
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="received", transaction_id=expense.id)
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="received", record_transaction=True)
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="given", transaction_id=expense.id, record_transaction=True)


def test_side_user_must_be_active_member(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    gift = _gift(db, user, side_user_id=partner.id)
    user_service.remove_user(db, partner, user, now=datetime(2026, 7, 15, 12, 0))
    # 제거된 배우자를 새로 고를 수는 없지만, 이미 그 사람인 기록은 그대로 고칠 수 있다
    with pytest.raises(gift_ledger_service.GiftSideUserError):
        _gift(db, user, side_user_id=partner.id)
    assert gift_ledger_service.update_gift(db, gift.id, {"side_user_id": partner.id, "memo": "x"}).memo == "x"


def test_update_keeps_or_clears_link_and_normalizes_name(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    tx = make_transaction(db, user, seeded_db["events"], "100000", date(2026, 5, 9))
    gift = _gift(db, user, direction="given", transaction_id=tx.id)

    updated = gift_ledger_service.update_gift(db, gift.id, {"person_name": "  김  철수 ", "amount": Decimal("120000")})
    assert (updated.person_name, updated.transaction_id) == ("김 철수", tx.id)
    # 이은 거래의 금액은 바꾸지 않는다
    assert db.get(Transaction, tx.id).amount == Decimal("100000")

    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        gift_ledger_service.update_gift(db, gift.id, {"direction": "received"})
    assert gift_ledger_service.update_gift(db, gift.id, {"direction": "received", "transaction_id": None}).transaction_id is None
    assert gift_ledger_service.update_gift(db, 99999, {"memo": "x"}) is None


def test_deleting_transaction_clears_link_and_deleting_gift_keeps_transaction(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    tx = make_transaction(db, user, seeded_db["events"], "100000", date(2026, 5, 9))
    gift = _gift(db, user, direction="given", transaction_id=tx.id)
    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    db.expire_all()
    assert db.get(GiftRecord, gift.id).transaction_id is None

    tx2 = make_transaction(db, user, seeded_db["events"], "50000", date(2026, 6, 1))
    gift2 = _gift(db, user, direction="given", transaction_id=tx2.id)
    assert gift_ledger_service.delete_gift(db, gift2.id) is True
    assert db.get(Transaction, tx2.id) is not None
    assert gift_ledger_service.delete_gift(db, gift2.id) is False


def test_savings_category_is_not_linkable(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings = Category(name="적금", type="fixed", is_savings=True)
    db.add(savings)
    db.commit()
    tx = make_transaction(db, user, savings, "100000", date(2026, 5, 9))
    with pytest.raises(gift_ledger_service.GiftTransactionNotAllowedError):
        _gift(db, user, direction="given", transaction_id=tx.id)


def test_create_received_bulk_saves_every_row_in_one_commit(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    created, total = gift_ledger_service.create_received_bulk(
        db,
        event_kind="wedding",
        event_date=date(2026, 10, 3),
        side_user_id=partner.id,
        rows=[
            {"person_name": "  김  철수 ", "amount": Decimal("100000"), "relation": "대학 친구", "memo": None},
            {"person_name": "이영희", "amount": Decimal("50000"), "relation": None, "memo": "회사 동기"},
            # 같은 이름이 두 줄이어도 두 건 — 동명이인일 수 있다
            {"person_name": "이영희", "amount": Decimal("30000"), "relation": None, "memo": None},
        ],
        created_by=user.id,
    )
    assert (created, total) == (3, Decimal("180000"))
    records = db.query(GiftRecord).order_by(GiftRecord.id).all()
    assert [r.person_name for r in records] == ["김 철수", "이영희", "이영희"]
    assert {(r.direction, r.event_kind, r.event_date, r.side_user_id, r.transaction_id) for r in records} == {
        ("received", "wedding", date(2026, 10, 3), partner.id, None)
    }
    assert db.query(Transaction).count() == 0


def test_create_received_bulk_saves_nothing_for_unknown_side_user(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(gift_ledger_service.GiftSideUserError):
        gift_ledger_service.create_received_bulk(
            db,
            event_kind="wedding",
            event_date=date(2026, 10, 3),
            side_user_id=uuid.uuid4(),
            rows=[{"person_name": "김철수", "amount": Decimal("100000")}],
            created_by=user.id,
        )
    assert db.query(GiftRecord).count() == 0
