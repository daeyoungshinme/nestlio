"""이번 주 생활비 — 달 변동비 예산을 남은 날에 나눈 이번 주 몫."""

from datetime import date
from decimal import Decimal as D

from app.services import cashflow_plan_service, transaction_refund_service, week_budget_service
from tests.factories import make_transaction


def test_week_span_is_cut_to_this_month():
    # 2026-12-01은 화요일 — 그 주 월요일(11-30)은 지난달이라 12-01부터
    assert week_budget_service.week_span(date(2026, 12, 2)) == week_budget_service.WeekSpan(
        date(2026, 12, 1), date(2026, 12, 6)
    )
    # 2026-12-31은 목요일 — 일요일(1-3)은 다음 달이라 12-31까지
    assert week_budget_service.week_span(date(2026, 12, 30)) == week_budget_service.WeekSpan(
        date(2026, 12, 28), date(2026, 12, 31)
    )
    assert week_budget_service.week_span(date(2026, 12, 16)) == week_budget_service.WeekSpan(
        date(2026, 12, 14), date(2026, 12, 20)
    )


def test_compute_splits_what_is_left_of_the_month_by_days():
    # 12-14(월) ~ 12-20(일): 7일, 12-14 ~ 12-31: 18일. (900,000 − 360,000) × 7 / 18 = 210,000
    result = week_budget_service.compute(date(2026, 12, 16), D("900000"), D("360000"), D("50000"), "plan")
    assert result == {
        "basis": "plan",
        "week_start": date(2026, 12, 14),
        "week_end": date(2026, 12, 20),
        "month_budget": D("900000"),
        "budget": D("210000"),
        "spent": D("50000"),
        "left": D("160000"),
        "days_left": 5,  # 16~20일
        "daily_left": D("32000"),
    }


def test_compute_short_weeks_at_month_edges():
    # 월초 짧은 주 12-01 ~ 12-06: 6일 / 31일
    first = week_budget_service.compute(date(2026, 12, 1), D("310000"), D("0"), D("0"), "plan")
    assert (first["budget"], first["days_left"], first["daily_left"]) == (D("60000"), 6, D("10000"))
    # 월말 짧은 주 12-28 ~ 12-31: 4일 / 4일 — 남은 예산을 모두 받는다
    last = week_budget_service.compute(date(2026, 12, 31), D("310000"), D("250000"), D("0"), "plan")
    assert (last["budget"], last["days_left"], last["daily_left"]) == (D("60000"), 1, D("60000"))


def test_compute_overspending_this_week_does_not_shrink_its_share():
    result = week_budget_service.compute(date(2026, 12, 16), D("900000"), D("360000"), D("250000"), "plan")
    assert (result["budget"], result["left"], result["daily_left"]) == (D("210000"), D("-40000"), None)


def test_compute_month_already_used_up_gives_zero_share():
    result = week_budget_service.compute(date(2026, 12, 16), D("300000"), D("400000"), D("0"), "average")
    assert (result["budget"], result["left"], result["daily_left"], result["basis"]) == (
        D("0"),
        D("0"),
        None,
        "average",
    )


def test_build_uses_the_variable_plan_and_variable_spending_only(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    cashflow_plan_service.upsert_item(db, None, "variable", None, "식비", D("900000"), 0, "2026-12", user.id, category_id=food.id)
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", D("700000"), 0, "2026-12", user.id, category_id=rent.id)
    make_transaction(db, user, food, "360000", date(2026, 12, 5))  # 이번 주 전
    make_transaction(db, user, rent, "700000", date(2026, 12, 10))  # 고정비 — 보지 않는다
    make_transaction(db, user, food, "60000", date(2026, 12, 15))  # 이번 주
    refund_src = make_transaction(db, user, food, "20000", date(2026, 12, 16))
    transaction_refund_service.create_refund(
        db, refund_src.id, user_id=user.id, amount=D("10000"), transaction_date=date(2026, 12, 16)
    )
    make_transaction(db, user, food, "99000", date(2026, 12, 18))  # 미리 적은 미래 거래 — 빠진다

    result = week_budget_service.build(db, date(2026, 12, 16))

    assert result["basis"] == "plan"
    assert (result["month_budget"], result["budget"], result["spent"], result["left"]) == (
        D("900000"),
        D("210000"),
        D("70000"),
        D("140000"),
    )


def test_build_falls_back_to_the_three_month_average(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    # 9월엔 기록이 없다 — 기록 있는 두 달만 센다: (300,000 + 400,000) / 2
    make_transaction(db, user, food, "300000", date(2026, 10, 10))
    make_transaction(db, user, food, "400000", date(2026, 11, 10))

    result = week_budget_service.build(db, date(2026, 12, 1))

    assert (result["basis"], result["month_budget"]) == ("average", D("350000"))
    assert result["budget"] == D("67742")  # 350,000 × 6 / 31


def test_build_none_without_plan_or_history(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    make_transaction(db, user, rent, "700000", date(2026, 11, 10))  # 고정비만
    assert week_budget_service.build(db, date(2026, 12, 16)) is None

