import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.gift_record import GiftRecord
from app.models.transaction import Transaction
from app.services import (
    event_service,
    gift_ledger_service,
    transaction_refund_service,
    transaction_service,
    user_service,
)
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


# --- 지난 경조사 일정 중 장부에 낸 돈이 없는 것 ---

TODAY = date(2026, 7, 15)


def _gift_event(db, user, *, name="김민준", day=date(2026, 7, 14), kind="wedding", title=None):
    return event_service.create_event(
        db,
        created_by=user.id,
        title=title or f"{name} 결혼식",
        start_at=datetime.combine(day, datetime.min.time()).replace(hour=12),
        gift_person_name=name,
        gift_event_kind=kind,
    )


def test_pending_events_lists_recent_gift_events_without_a_given_record(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    yesterday = _gift_event(db, user)
    today = _gift_event(db, user, name="이서연", day=TODAY, kind="funeral", title="이서연 부친상")
    _gift_event(db, user, name="박지훈", day=date(2026, 6, 30))  # 15일 전 — 창 밖
    _gift_event(db, user, name="최유나", day=date(2026, 7, 16))  # 아직 안 온 날
    # 경조사 칸이 없는 일정은 보지 않는다
    event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 14, 10))
    # 그 사람이 예전에 낸 돈·받은 돈은 합계로 함께 준다
    _gift(db, user, person_name="김민준", event_date=date(2025, 3, 1), amount=Decimal("100000"))
    _gift(db, user, person_name=" 김민준", direction="given", event_date=date(2024, 1, 1), amount=Decimal("50000"))

    rows = gift_ledger_service.pending_events(db, today=TODAY)

    assert [r["event_id"] for r in rows] == [today.id, yesterday.id]  # 최근 순
    kim = rows[1]
    assert (kim["person_name"], kim["event_kind"], kim["date"], kim["title"]) == (
        "김민준",
        "wedding",
        date(2026, 7, 14),
        "김민준 결혼식",
    )
    assert (kim["given_total"], kim["received_total"]) == (Decimal("50000"), Decimal("100000"))
    assert (rows[0]["given_total"], rows[0]["received_total"]) == (Decimal("0"), Decimal("0"))
    # 마지막으로 받은 금액 — 낸 돈 폼이 "지난번 받은 만큼"으로 채운다
    assert (kim["last_received_amount"], rows[0]["last_received_amount"]) == (Decimal("100000"), None)


def test_pending_events_drops_events_with_a_given_record_near_the_day(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift_event(db, user, name="김민준", day=date(2026, 7, 10))
    _gift_event(db, user, name="이서연", day=date(2026, 7, 10))
    _gift_event(db, user, name="박지훈", day=date(2026, 7, 10))
    # 일주일 안에 낸 돈(이름 대소문자·공백이 달라도 같은 사람) → 적은 것
    _gift(db, user, person_name="김민준 ", direction="given", event_date=date(2026, 7, 17))
    # 받은 돈은 보지 않는다
    _gift(db, user, person_name="이서연", direction="received", event_date=date(2026, 7, 10))
    # 일주일 넘게 떨어진 낸 돈은 다른 행사
    _gift(db, user, person_name="박지훈", direction="given", event_date=date(2026, 7, 2))

    rows = gift_ledger_service.pending_events(db, today=TODAY)

    assert sorted(r["person_name"] for r in rows) == ["박지훈", "이서연"]


def test_pending_events_empty_without_gift_events(seeded_db):
    assert gift_ledger_service.pending_events(seeded_db["db"], today=TODAY) == []


def test_gift_event_fields_are_only_for_one_off_events(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(event_service.GiftEventRecurringError):
        event_service.create_event(
            db,
            created_by=user.id,
            title="모임",
            start_at=datetime(2026, 7, 1, 12),
            frequency="weekly",
            gift_person_name="김민준",
            gift_event_kind="other",
        )
    event = _gift_event(db, user)
    # 반복으로 바꾸면서 경조사 칸을 그대로 두면(PUT에서 생략) 막는다
    with pytest.raises(event_service.GiftEventRecurringError):
        event_service.update_event(db, event.id, frequency="weekly")
    # 경조사 칸을 함께 비우면 된다
    updated = event_service.update_event(db, event.id, frequency="weekly", gift_person_name=None, gift_event_kind=None)
    assert updated.frequency == "weekly" and updated.gift_person_name is None


def test_dismissed_pending_event_is_left_out_until_undismissed(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    kim = _gift_event(db, user)
    lee = _gift_event(db, user, name="이서연", day=date(2026, 7, 13))

    assert gift_ledger_service.dismiss_pending_event(db, kim.id) is True
    assert gift_ledger_service.dismiss_pending_event(db, kim.id) is True  # 두 번 눌러도 그대로
    assert [r["event_id"] for r in gift_ledger_service.pending_events(db, today=TODAY)] == [lee.id]

    assert gift_ledger_service.undismiss_pending_event(db, kim.id) is True
    assert [r["event_id"] for r in gift_ledger_service.pending_events(db, today=TODAY)] == [kim.id, lee.id]


def test_dismiss_rejects_events_without_gift_fields(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    plain = event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 14, 10))

    assert gift_ledger_service.dismiss_pending_event(db, plain.id) is False
    assert gift_ledger_service.undismiss_pending_event(db, plain.id) is False
    assert gift_ledger_service.dismiss_pending_event(db, 999_999) is False


def test_period_summary_sums_the_period_by_direction_and_kind(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _gift(db, user, person_name="김철수", direction="given", event_date=date(2026, 3, 1), amount=Decimal("100000"))
    _gift(db, user, person_name="김철수 ", direction="given", event_date=date(2026, 9, 1), amount=Decimal("50000"))
    _gift(db, user, person_name="이서연", direction="given", event_kind="funeral", event_date=date(2026, 5, 1))
    _gift(db, user, person_name="박지훈", direction="received", event_date=date(2026, 12, 31), amount=Decimal("30000"))
    _gift(db, user, person_name="최유나", direction="given", event_date=date(2025, 12, 31))  # 기간 밖

    summary = gift_ledger_service.period_summary(db, date(2026, 1, 1), date(2026, 12, 31))

    assert summary["given_total"] == Decimal("250000") and summary["given_count"] == 3
    assert summary["received_total"] == Decimal("30000") and summary["received_count"] == 1
    assert summary["people_count"] == 3  # 김철수는 공백이 달라도 한 사람
    assert [(k["event_kind"], k["count"]) for k in summary["by_kind"]] == [("wedding", 3), ("funeral", 1)]
    wedding = summary["by_kind"][0]
    assert (wedding["given_total"], wedding["received_total"]) == (Decimal("150000"), Decimal("30000"))
    assert gift_ledger_service.period_summary(db, date(2027, 1, 1), date(2027, 12, 31)) is None
