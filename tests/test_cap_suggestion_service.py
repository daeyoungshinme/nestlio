"""지출 상한 챌린지 상한 제안 — 오늘이 든 달 앞 3개월(기록 있는 달만)의 하루 평균 × 기간 일수, 칩은 천 원 내림."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.services import cap_suggestion_service, transaction_refund_service
from app.services.cap_suggestion_service import CapSuggestionError, MonthSpend
from tests.factories import make_transaction

TODAY = date(2026, 8, 6)  # 센 달: 5월(31일)·6월(30일)·7월(31일)


@pytest.fixture
def setup(seeded_db):
    db = seeded_db["db"]
    savings = Category(name="적금", type="fixed", color="#888888", is_savings=True)
    db.add(savings)
    db.commit()
    return db, seeded_db["user"], {**seeded_db, "savings": savings}


def test_averages_the_last_three_months_per_day_and_scales_to_the_period(setup):
    db, user, s = setup
    make_transaction(db, user, s["food"], "31000", date(2026, 5, 10))
    make_transaction(db, user, s["rent"], "500000", date(2026, 6, 1))  # 6월은 식비 0원으로 센다
    tx = make_transaction(db, user, s["food"], "62000", date(2026, 7, 3))
    transaction_refund_service.create_refund(db, tx.id, user_id=user.id, amount=Decimal("1000"), transaction_date=date(2026, 7, 9))
    make_transaction(db, user, s["savings"], "300000", date(2026, 7, 5))  # 저축은 지출 기록이 아니다
    make_transaction(db, user, s["food"], "999999", date(2026, 4, 30))  # 석 달보다 앞
    make_transaction(db, user, s["food"], "50000", date(2026, 8, 2))  # 이번 달은 빼고 본다

    out = cap_suggestion_service.build(db, [s["food"].id], date(2026, 9, 1), date(2026, 9, 30), today=TODAY)

    # (31000 + 61000) / (31 + 30 + 31)일 = 하루 1000원 × 30일
    assert out == {
        "months_counted": 3,
        "period_days": 30,
        "average_amount": Decimal("30000"),
        "options": [
            {"off_pct": 0, "amount": Decimal("30000")},
            {"off_pct": 10, "amount": Decimal("27000")},
            {"off_pct": 20, "amount": Decimal("24000")},
        ],
    }


def test_months_before_the_household_started_recording_are_not_counted(setup):
    db, user, s = setup
    make_transaction(db, user, s["food"], "31000", date(2026, 7, 20))
    make_transaction(db, user, s["savings"], "100000", date(2026, 6, 20))  # 저축만 있는 달도 세지 않는다

    out = cap_suggestion_service.build(db, [s["food"].id], date(2026, 8, 10), date(2026, 8, 19), today=TODAY)

    assert (out["months_counted"], out["average_amount"]) == (1, Decimal("10000"))  # 7월 하루 1000원 × 10일


def test_several_categories_are_summed(setup):
    db, user, s = setup
    make_transaction(db, user, s["food"], "62000", date(2026, 7, 1))
    make_transaction(db, user, s["events"], "31000", date(2026, 7, 2))

    out = cap_suggestion_service.build(db, [s["food"].id, s["events"].id, s["food"].id], date(2026, 8, 7), date(2026, 8, 7), today=TODAY)

    assert out["average_amount"] == Decimal("3000")


def test_no_records_gives_no_suggestion(setup):
    db, _user, s = setup

    out = cap_suggestion_service.build(db, [s["food"].id], date(2026, 8, 7), date(2026, 8, 31), today=TODAY)

    assert out == {"months_counted": 0, "period_days": 25, "average_amount": None, "options": []}


def test_inactive_categories_are_accepted(setup):
    """다시 하기에서 예전에 묶은 카테고리의 평균도 볼 수 있게."""
    db, user, s = setup
    make_transaction(db, user, s["food"], "31000", date(2026, 7, 1))
    s["food"].is_active = False
    db.commit()

    out = cap_suggestion_service.build(db, [s["food"].id], date(2026, 8, 7), date(2026, 8, 7), today=TODAY)

    assert out["average_amount"] == Decimal("1000")


@pytest.mark.parametrize(
    ("pick", "start", "end", "message"),
    [
        (lambda s: [], date(2026, 8, 1), date(2026, 8, 31), "하나 이상"),
        (lambda s: [s["food"].id], date(2026, 8, 31), date(2026, 8, 1), "앞설 수 없어요"),
        (lambda s: [s["food"].id], date(2026, 1, 1), date(2027, 1, 2), "366일"),
        (lambda s: [s["salary"].id], date(2026, 8, 1), date(2026, 8, 31), "지출 카테고리가 아니라"),
        (lambda s: [s["savings"].id], date(2026, 8, 1), date(2026, 8, 31), "지출 카테고리가 아니라"),
        (lambda s: [987654], date(2026, 8, 1), date(2026, 8, 31), "찾을 수 없어요"),
    ],
)
def test_rejects_bad_input(setup, pick, start, end, message):
    db, _user, s = setup

    with pytest.raises(CapSuggestionError, match=message):
        cap_suggestion_service.build(db, pick(s), start, end, today=TODAY)


def test_chips_round_down_to_thousands_and_drop_zero():
    out = cap_suggestion_service.compute([MonthSpend(days=30, amount=Decimal("45000"))], 1)  # 하루 1500원

    assert out["average_amount"] == Decimal("1500")
    assert out["options"] == [
        {"off_pct": 0, "amount": Decimal("1000")},
        {"off_pct": 10, "amount": Decimal("1000")},  # 1350
        {"off_pct": 20, "amount": Decimal("1000")},  # 1200
    ]
    assert cap_suggestion_service.compute([MonthSpend(days=30, amount=Decimal("27000"))], 1)["options"] == []  # 900원


def test_refunds_larger_than_spending_floor_at_zero():
    out = cap_suggestion_service.compute([MonthSpend(days=31, amount=Decimal("-5000"))], 31)

    assert (out["average_amount"], out["options"]) == (Decimal("0"), [])
