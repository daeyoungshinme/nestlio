"""월말 정리 — 단계별 todo/done/skip 판정과 기본 달."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from app.services import account_service, cashflow_plan_service, month_close_service, settlement_service
from tests.factories import make_transaction, make_user

YM = "2026-07"
TODAY = date(2026, 7, 31)


def _steps(db, year_month=YM, today=TODAY):
    result = month_close_service.build(db, year_month, today)
    return {s["key"]: s for s in result["steps"]}, result


def _plan(db, user, category, ym, amount="300000"):
    cashflow_plan_service.upsert_item(
        db, None, category.type, None, category.name, Decimal(amount), 0, ym, user.id, category_id=category.id
    )


@pytest.mark.parametrize(
    ("today", "expected"),
    [(date(2026, 7, 7), "2026-06"), (date(2026, 7, 8), "2026-07"), (date(2027, 1, 3), "2026-12")],
)
def test_default_month_is_previous_month_until_the_seventh(today, expected):
    assert month_close_service.default_month(today) == expected


def test_empty_single_person_household(seeded_db):
    steps, result = _steps(seeded_db["db"])

    assert {k: s["status"] for k, s in steps.items()} == {
        "estimated": "done",
        "duplicates": "done",
        "balances": "skip",  # 통장이 없다
        "settlement": "skip",  # 두 사람이 아니다
        "next_plan": "todo",
    }
    assert steps["next_plan"]["action"] == "open_plan"  # 옮길 이번 달 계획도 없다
    assert (result["year_month"], result["next_year_month"], result["remaining"]) == (YM, "2026-08", 1)


def test_estimated_and_duplicates_count_only_this_month(seeded_db):
    db, me, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    make_transaction(db, me, food, "80000", date(2026, 7, 25), amount_estimated=True)
    make_transaction(db, me, food, "80000", date(2026, 6, 25), amount_estimated=True)  # 지난달 것은 안 센다
    make_transaction(db, me, food, "45000", date(2026, 7, 10), description="저녁")
    make_transaction(db, spouse, food, "45000", date(2026, 7, 10), description="고깃집")  # 둘이 같은 날 같은 돈

    steps, _ = _steps(db)

    assert (steps["estimated"]["status"], steps["estimated"]["count"]) == ("todo", 1)
    assert (steps["duplicates"]["status"], steps["duplicates"]["count"]) == ("todo", 1)
    assert _steps(db, "2026-08")[0]["duplicates"]["status"] == "done"


def test_balances_need_a_check_since_the_first_and_ignore_cash(seeded_db):
    db = seeded_db["db"]
    # 계좌를 만들며 적은 잔액도 맞춘 것으로 친다 — 지난달에 만든 통장
    bank = account_service.create_account(db, "생활비 통장", "bank", Decimal("100000"), now=datetime(2026, 6, 30, 22, 0))
    account_service.create_account(db, "지갑", "cash", Decimal("30000"), now=datetime(2026, 6, 1, 9, 0))

    step = _steps(db)[0]["balances"]
    assert (step["status"], step["count"]) == ("todo", 1)  # 지난달에 맞춘 건 이번 달 정리가 아니고, 현금은 안 센다

    account_service.reconcile_balances(db, {bank.id: Decimal("100000")}, now=datetime(2026, 7, 1, 9, 0))
    assert _steps(db)[0]["balances"]["status"] == "done"


def test_settlement_is_todo_until_settled(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    mine = account_service.create_account(db, "내 월급통장", "bank", Decimal("0"), owner_user_id=me.id)
    make_transaction(db, me, seeded_db["food"], "30000", date(2026, 7, 5), account_id=mine.id)  # 공통을 내가 냄

    step = _steps(db)[0]["settlement"]
    assert (step["status"], step["count"], step["amount"]) == ("todo", 1, Decimal("15000"))

    transfer = settlement_service.build(db, YM)["transfer"]
    settlement_service.settle(db, YM, transfer, user_id=spouse.id, now=datetime(2026, 7, 31, 21, 0))
    assert _steps(db)[0]["settlement"]["status"] == "done"


def test_next_plan_copies_this_month_or_is_done(seeded_db):
    db, me, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _plan(db, me, food, YM)
    step = _steps(db)[0]["next_plan"]
    assert (step["status"], step["action"]) == ("todo", "copy_previous_month")

    _plan(db, me, food, "2026-08")
    assert _steps(db)[0]["next_plan"] == {
        "key": "next_plan", "status": "done", "count": 0, "amount": None, "action": None
    }


def test_december_with_an_empty_next_year_points_to_the_new_year_wizard(seeded_db):
    db, me, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _plan(db, me, food, "2026-12")
    today = date(2026, 12, 31)
    assert _steps(db, "2026-12", today)[0]["next_plan"]["action"] == "new_year_wizard"

    _plan(db, me, food, "2027-03")  # 새해 계획을 시작했으면 마법사 대신 12월 계획을 1월로 옮긴다
    assert _steps(db, "2026-12", today)[0]["next_plan"]["action"] == "copy_previous_month"
