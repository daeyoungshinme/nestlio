"""다가오는 큰 지출 — 계획·매년 반복거래·작년 같은 달을 겹치지 않게 모으고, 매달 떼어 둘 금액을 낸다."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.schemas.expense_project import ExpenseProjectItemIn
from app.services import (
    annual_plan_service,
    cashflow_plan_service,
    expense_project_service,
    insurance_service,
    recurring_service,
    transaction_refund_service,
    upcoming_expense_service,
)
from app.services.upcoming_expense_service import monthly_reserve
from tests.factories import make_transaction

D = Decimal
TODAY = date(2026, 11, 20)  # 12월, 이듬해 1·2월을 본다


def _plan(db, user, name, months: dict[str, str], category=None, section="irregular"):
    year = int(min(months)[:4])
    return annual_plan_service.upsert_item(
        db, None, year, section, None, name, category.id if category else None, 0, user.id,
        f"{year}-01", f"{year}-12", [{"year_month": m, "target_amount": D(a)} for m, a in months.items()],
    )


def _yearly(db, user, category, name, amount, start):
    return recurring_service.create_recurring(db, name, category.id, D(amount), "yearly", start, user.id)


def _found(db):
    out = upcoming_expense_service.build(db, TODAY)
    return {m["year_month"]: [(e.source, e.name, e.amount) for e in m["items"]] for m in out["months"]}


@pytest.mark.parametrize(
    "totals,expected",
    [
        (["0", "0", "0"], "0"),
        (["100", "0", "0"], "100"),  # 다음 달이면 이번 달에 다 모아야 한다
        (["0", "0", "300"], "100"),
        (["90", "30", "300"], "140"),
        (["300", "0", "300"], "300"),  # 먼저 오는 큰 지출이 기준
        (["0", "0", "100"], "33"),
    ],
)
def test_monthly_reserve(totals, expected):
    assert monthly_reserve([D(t) for t in totals]) == D(expected)


def test_plan_items_for_a_few_months_only(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _plan(db, user, "재산세", {"2026-07": "200000", "2026-12": "200000"})
    _plan(db, user, "명절비", {"2027-02": "500000"})
    _plan(db, user, "이번 달 일", {"2026-11": "300000"})
    _plan(db, user, "작은 것", {"2026-12": "49999"})
    _plan(db, user, "매달 예산", {f"2026-{m:02d}": "100000" for m in range(1, 13)})
    _plan(db, user, "생활비", {"2026-12": "900000"}, section="variable")
    cashflow_plan_service.split_item_into_months(
        db, name="냉장고 할부", total_amount=D("900000"), months=2, start_year_month="2026-11",
        category_id=None, owner_user_id=None, updated_by=user.id, section="irregular", sort_order=0,
    )

    assert _found(db) == {
        "2026-12": [("plan", "재산세", D("200000"))],
        "2027-02": [("plan", "명절비", D("500000"))],
    }


def test_yearly_recurring_replaces_same_plan_item(seeded_db):
    db, user, rent, events = (seeded_db[k] for k in ("db", "user", "rent", "events"))
    _yearly(db, user, rent, "자동차보험", "700000", date(2027, 1, 15))
    recurring_service.create_recurring(db, "월세", rent.id, D("800000"), "monthly", date(2026, 12, 1), user.id)
    _plan(db, user, "자동차보험", {"2027-01": "650000"})
    _plan(db, user, "돌잔치", {"2027-01": "100000"}, events)

    [month] = upcoming_expense_service.build(db, TODAY)["months"]

    assert [(e.source, e.name, e.due_date) for e in month["items"]] == [
        ("recurring", "자동차보험", date(2027, 1, 15)),
        ("plan", "돌잔치", None),
    ]
    assert month["total"] == D("800000")


def test_last_year_fills_only_what_is_not_planned(seeded_db):
    db, user, events, food = (seeded_db[k] for k in ("db", "user", "events", "food"))
    make_transaction(db, user, events, "30000", date(2025, 12, 3), description="축의금")
    big = make_transaction(db, user, events, "290000", date(2025, 12, 31), description="자동차세")
    transaction_refund_service.create_refund(
        db, big.id, user_id=user.id, amount=D("20000"), transaction_date=date(2025, 12, 31)
    )
    make_transaction(db, user, events, "400000", date(2026, 1, 5), description="설 선물")
    make_transaction(db, user, food, "999000", date(2025, 12, 5), description="외식")  # 비정기가 아니다
    _plan(db, user, "새해 경조사", {"2027-01": "150000"}, events)

    out = upcoming_expense_service.build(db, TODAY)

    [december, january] = out["months"]
    assert [(e.source, e.name, e.amount, e.memo) for e in december["items"]] == [
        ("last_year", "경조사비", D("300000"), "자동차세")
    ]
    assert [(e.source, e.name) for e in january["items"]] == [("plan", "새해 경조사")]
    assert (out["total"], out["monthly_reserve"]) == (D("450000"), D("300000"))


def test_average_budget_does_not_hide_last_year(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    _plan(db, user, "경조사비 예산", {f"2026-{m:02d}": "60000" for m in range(1, 13)}, events)
    make_transaction(db, user, events, "300000", date(2025, 12, 3))

    assert _found(db) == {"2026-12": [("last_year", "경조사비", D("300000"))]}


def test_last_year_skips_recurring_and_project_spending(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    ended = _yearly(db, user, events, "끝난 연회비", "120000", date(2025, 12, 1))
    recurring_service.deactivate_recurring(db, ended.id)
    recorded = make_transaction(db, user, events, "120000", date(2025, 12, 1), description="끝난 연회비")
    recorded.recurring_expense_id = ended.id
    db.commit()
    project = expense_project_service.create_project(db, name="결혼 준비", items=[ExpenseProjectItemIn(name="식장")])
    make_transaction(
        db, user, events, "5000000", date(2025, 12, 10), expense_project_item_id=project["items"][0]["id"]
    )

    assert _found(db) == {}


def test_lunar_holiday_moves_to_this_years_month(seeded_db):
    """2025년 추석은 10월 6일, 2026년은 9월 25일 — 작년 10월에 쓴 추석 돈은 올해 9월 것이다."""
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    chuseok = make_transaction(db, user, events, "500000", date(2025, 10, 4), description="추석 선물")
    transaction_refund_service.create_refund(
        db, chuseok.id, user_id=user.id, amount=D("100000"), transaction_date=date(2025, 10, 8)
    )
    make_transaction(db, user, events, "80000", date(2025, 10, 4), description="축의금")

    out = upcoming_expense_service.build(db, date(2026, 8, 10))

    assert [(m["year_month"], [(e.amount, e.memo) for e in m["items"]]) for m in out["months"]] == [
        ("2026-09", [(D("400000"), "추석 선물")]),
        ("2026-10", [(D("80000"), "축의금")]),
    ]


def test_plan_action(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    make_transaction(db, user, events, "300000", date(2025, 12, 3))
    make_transaction(db, user, events, "200000", date(2026, 1, 3))

    def actions():
        months = upcoming_expense_service.build(db, TODAY)["months"]
        return [(m["year_month"], m["items"][0].source, m["items"][0].plan_action) for m in months]

    _plan(db, user, "재산세", {"2026-07": "200000"})
    assert actions() == [("2026-12", "last_year", "add"), ("2027-01", "last_year", "start_plan")]

    annual_plan_service.add_irregular_month(db, "2026-12", events.id, D("300000"), user.id)
    assert actions()[0] == ("2026-12", "plan", None)

    _plan(db, user, "매달 경조사", {f"2027-{m:02d}": "60000" for m in range(1, 13)}, events)
    assert actions()[1] == ("2027-01", "last_year", None)


def _policy(db, name="다이렉트 자동차", premium="700000", renewal=date(2027, 1, 15), **kw):
    fields = {
        "name": name, "policy_type": "auto", "premium_amount": D(premium), "payment_frequency": "yearly",
        "is_renewable": True, "next_renewal_date": renewal, **kw,
    }
    return insurance_service.create_policy(db, fields)


def test_yearly_insurance_renewal(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    category = Category(name="자동차세/보험료", type="irregular")
    db.add(category)
    db.commit()
    _policy(db, coverage_end_date=date(2027, 1, 14))  # 자동차보험의 만기는 갱신 전날이다
    _policy(db, "둘째 차", "500000", date(2026, 1, 31))  # 갱신일을 안 고쳤어도 해마다 같은 달
    _policy(db, "매달 내는 보험", payment_frequency="monthly")
    _policy(db, "다 낸 보험", policy_type="diagnosis", payment_end_date=date(2027, 1, 1))
    _policy(db, "석 달 뒤보다 먼 보험", renewal=date(2027, 6, 1))
    make_transaction(db, user, category, "650000", date(2026, 1, 15), description="자동차보험")  # 같은 돈

    [month] = upcoming_expense_service.build(db, TODAY)["months"]
    [item] = month["items"]
    assert (item.source, item.name, item.amount, item.due_date) == (
        "insurance", "다이렉트 자동차 외 1건", D("1200000"), date(2027, 1, 15),
    )
    assert (item.category_id, item.plan_action) == (category.id, "start_plan")

    _plan(db, user, "재산세", {"2027-07": "200000"})
    annual_plan_service.add_irregular_month(db, "2027-01", category.id, D("1200000"), user.id)
    assert _found(db) == {"2027-01": [("plan", "자동차세/보험료", D("1200000"))]}


def test_insurance_already_tracked_by_recurring(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    yearly = _yearly(db, user, rent, "차 보장료", "700000", date(2027, 1, 15))
    _policy(db, recurring_expense_id=yearly.id)
    assert _found(db) == {"2027-01": [("recurring", "차 보장료", D("700000"))]}

    recurring_service.deactivate_recurring(db, yearly.id)
    [item] = upcoming_expense_service.build(db, TODAY)["months"][0]["items"]
    assert (item.source, item.category_id, item.plan_action) == ("insurance", None, None)  # 넣을 카테고리가 없다


def test_insurance_renewal_on_leap_day(seeded_db):
    _policy(seeded_db["db"], renewal=date(2028, 2, 29))
    [item] = upcoming_expense_service.build(seeded_db["db"], TODAY)["months"][0]["items"]
    assert item.due_date == date(2027, 2, 28)
