from datetime import date
from decimal import Decimal

import pytest

from app.services import (
    account_structure_service,
    cashflow_plan_service,
    coaching_engine,
    coaching_settings_service,
    goal_service,
    net_worth_service,
    savings_coaching_service,
    savings_product_service,
    transaction_report_service,
    transaction_service,
)
from app.services.coaching_engine import (
    budget_overrun_insights,
    category_benchmark_insights,
    category_benchmark_rows,
    debt_ratio_insight,
    discretionary_ratio_insight,
    emergency_fund_insight,
    fixed_cost_ratio_insight,
    goal_pace_insight,
    month_label,
    savings_execution_insight,
    savings_rate_insight,
    variable_spend_trend_insights,
)
from app.services.savings_coaching_service import (
    investable_surplus,
    recommend_surplus_allocation,
    savings_pace_basis,
    savings_streak_months,
)


def _totals(income, expense, fixed, variable):
    income, expense, fixed, variable = map(Decimal, (income, expense, fixed, variable))
    return {"income": income, "expense": expense, "fixed": fixed, "variable": variable, "savings": income - expense}


# --- savings rate: <10% critical, 10-20% warning, >=20% info -------------------------------

@pytest.mark.parametrize(
    "income,expense,expected_severity",
    [
        (1_000_000, 950_000, "critical"),  # 5% savings
        (1_000_000, 900_000, "warning"),  # exactly 10% -> boundary is warning (not <10)
        (1_000_000, 895_000, "warning"),  # 10.5%
        (1_000_000, 800_000, "info"),  # exactly 20% -> boundary is info (not <20)
        (1_000_000, 700_000, "info"),  # 30%
    ],
)
def test_savings_rate_boundaries(income, expense, expected_severity):
    totals = _totals(income, expense, 0, expense)
    insight = savings_rate_insight(totals)
    assert insight.severity == expected_severity


def test_savings_rate_skips_when_no_income():
    assert savings_rate_insight(_totals(0, 0, 0, 0)) is None


# --- fixed cost ratio: >=50% critical, >=40% warning, else None ----------------------------

@pytest.mark.parametrize(
    "fixed,expected",
    [
        (390_000, None),
        (400_000, "warning"),  # exactly 40%
        (450_000, "warning"),
        (500_000, "critical"),  # exactly 50%
        (600_000, "critical"),
    ],
)
def test_fixed_cost_ratio_boundaries(fixed, expected):
    totals = _totals(1_000_000, fixed, fixed, 0)
    insight = fixed_cost_ratio_insight(totals)
    if expected is None:
        assert insight is None
    else:
        assert insight.severity == expected


def test_fixed_cost_ratio_ignores_irregular_spend():
    # 30% fixed (below warn) plus a large irregular expense should not push the ratio into warning/critical
    totals = {
        "income": Decimal("1000000"),
        "fixed": Decimal("300000"),
        "irregular": Decimal("900000"),
    }
    assert fixed_cost_ratio_insight(totals) is None


# --- budget overrun: mirrors budget_service status (90% warn / 100% critical) --------------

def test_budget_overrun_insights_filters_unbudgeted_and_under_threshold():
    rows = [
        {"name": "식비", "budget": Decimal("0"), "actual": Decimal("50000"), "pct": 100.0, "status": "warn"},
        {"name": "쇼핑", "budget": Decimal("100000"), "actual": Decimal("50000"), "pct": 50.0, "status": "ok"},
        {"name": "여가", "budget": Decimal("100000"), "actual": Decimal("95000"), "pct": 95.0, "status": "warn"},
        {"name": "교통", "budget": Decimal("100000"), "actual": Decimal("110000"), "pct": 110.0, "status": "critical"},
    ]
    insights = budget_overrun_insights(rows)
    names = {i.message.split()[0] for i in insights}
    assert names == {"여가", "교통"}


# --- variable spend trend: +20% vs trailing 3-month average --------------------------------

def test_variable_spend_trend_flags_at_20_percent_increase():
    breakdown = [
        {"category_id": 1, "name": "식비", "type": "variable", "amount": Decimal("120000")},
        {"category_id": 2, "name": "주거비", "type": "fixed", "amount": Decimal("800000")},  # fixed, ignored
        {"category_id": 3, "name": "쇼핑", "type": "variable", "amount": Decimal("119000")},
        {"category_id": 4, "name": "경조사비", "type": "irregular", "amount": Decimal("500000")},  # irregular, ignored
    ]
    trailing_avg = {1: Decimal("100000"), 3: Decimal("100000"), 4: Decimal("100000")}

    insights = variable_spend_trend_insights(breakdown, trailing_avg)

    flagged = {i.message.split()[0] for i in insights}
    assert flagged == {"식비"}  # 20% increase flagged, 19% not, fixed/irregular categories never considered
    assert [i.category_id for i in insights] == [1]  # 화면이 그 카테고리로 바로 보낸다


# --- discretionary ratio: (여가+쇼핑)/income >= 15% ------------------------------------------

@pytest.mark.parametrize("discretionary,expected", [(140_000, None), (150_000, "warning"), (200_000, "warning")])
def test_discretionary_ratio_boundaries(discretionary, expected):
    totals = _totals(1_000_000, discretionary, 0, discretionary)
    breakdown = [{"name": "여가", "amount": Decimal(discretionary), "is_discretionary": True}]
    insight = discretionary_ratio_insight(totals, breakdown)
    if expected is None:
        assert insight is None
    else:
        assert insight.severity == expected


# --- debt ratio: 대출상환/income >= 30% ------------------------------------------------------

@pytest.mark.parametrize("debt,expected", [(290_000, None), (300_000, "warning"), (350_000, "warning")])
def test_debt_ratio_boundaries(debt, expected):
    totals = _totals(1_000_000, debt, debt, 0)
    breakdown = [{"name": "대출상환", "amount": Decimal(debt), "is_debt": True}]
    insight = debt_ratio_insight(totals, breakdown)
    if expected is None:
        assert insight is None
    else:
        assert insight.severity == expected


# --- category benchmark: 표준 그룹별 소득 대비 지출 vs 가이드라인 비율 ----------------------

_BENCHMARK_PCTS = {"food": 15, "leisure": 10}


def test_category_benchmark_rows_skips_untagged_categories():
    totals = _totals(1_000_000, 500_000, 0, 500_000)
    breakdown = [
        {"name": "장보기", "amount": Decimal("200000"), "benchmark_group": None},
        {"name": "기타", "amount": Decimal("100000"), "benchmark_group": "other"},  # 가이드라인 없는 그룹
    ]
    assert category_benchmark_rows(totals, breakdown, _BENCHMARK_PCTS) == []


def test_category_benchmark_rows_sums_multiple_categories_into_same_group():
    totals = _totals(1_000_000, 300_000, 0, 300_000)
    breakdown = [
        {"name": "장보기", "amount": Decimal("100000"), "benchmark_group": "food"},
        {"name": "배달음식", "amount": Decimal("100000"), "benchmark_group": "food"},
    ]
    rows = category_benchmark_rows(totals, breakdown, _BENCHMARK_PCTS)
    assert len(rows) == 1
    assert rows[0]["group"] == "food"
    assert rows[0]["amount"] == Decimal("200000")
    assert rows[0]["pct"] == pytest.approx(20.0)


@pytest.mark.parametrize(
    "amount,expected_status",
    [(140_000, "ok"), (150_000, "warn"), (200_000, "warn")],  # 15%는 정확히 임계값 -> warn
)
def test_category_benchmark_rows_status_boundary(amount, expected_status):
    totals = _totals(1_000_000, amount, 0, amount)
    breakdown = [{"name": "장보기", "amount": Decimal(amount), "benchmark_group": "food"}]
    rows = category_benchmark_rows(totals, breakdown, _BENCHMARK_PCTS)
    assert rows[0]["status"] == expected_status


def test_category_benchmark_rows_empty_when_no_income():
    totals = _totals(0, 0, 0, 0)
    breakdown = [{"name": "장보기", "amount": Decimal("100000"), "benchmark_group": "food"}]
    assert category_benchmark_rows(totals, breakdown, _BENCHMARK_PCTS) == []


def test_category_benchmark_insights_only_includes_warn_rows_sorted_by_overage():
    totals = _totals(1_000_000, 450_000, 0, 450_000)
    breakdown = [
        {"name": "장보기", "amount": Decimal("160000"), "benchmark_group": "food"},  # 16% vs 15% -> +1pt
        {"name": "여가", "amount": Decimal("140000"), "benchmark_group": "leisure"},  # 14% vs 10% -> +4pt
        {"name": "교통", "amount": Decimal("150000"), "benchmark_group": "transport"},  # 가이드라인 없음, 무시
    ]
    rows = category_benchmark_rows(totals, breakdown, _BENCHMARK_PCTS)
    insights = category_benchmark_insights(rows)
    assert [i.rule_code for i in insights] == ["category_benchmark", "category_benchmark"]
    assert "여가" in insights[0].message  # 초과폭이 더 큰 항목(여가/문화, +4pt)이 먼저
    assert "식비" in insights[1].message  # 표준 그룹 라벨 기준 메시지(원래 카테고리명 "장보기"가 아님)


# --- goal pace: actual vs target (savings_pace_basis가 고른 쌍) --------------------------------

@pytest.mark.parametrize(
    "actual_savings,target_monthly,expected_severity",
    [
        (300_000, 1_000_000, "critical"),  # 30%
        (690_000, 1_000_000, "critical"),  # 69%
        (700_000, 1_000_000, "warning"),  # exactly 70% -> boundary is warning
        (990_000, 1_000_000, "warning"),  # 99%
        (1_000_000, 1_000_000, "info"),  # exactly 100% -> boundary is info
        (1_200_000, 1_000_000, "info"),  # 120%
    ],
)
def test_goal_pace_boundaries(actual_savings, target_monthly, expected_severity):
    insight = goal_pace_insight(Decimal(actual_savings), Decimal(target_monthly))
    assert insight.severity == expected_severity


def test_goal_pace_skips_without_target():
    assert goal_pace_insight(Decimal("500000"), Decimal("0")) is None


def test_goal_pace_in_progress_month_compares_with_share_due_so_far():
    """진행 중인 달은 월 계획 × 경과일/말일 대비 — 10일(1/3 경과)에 계획 90만 중 30만이면 페이스 100%."""
    insight = goal_pace_insight(Decimal("300000"), Decimal("900000"), Decimal(10) / Decimal(30))
    assert insight.severity == "info"
    assert "오늘까지의 계획 페이스의 100%" in insight.message


def test_goal_pace_in_progress_month_without_deposit_yet_is_silent():
    """진행 중인 달에 아직 납입이 없으면(월급날 자동이체 전) 판정하지 않는다 — 끝난 달의 0원은 그대로 critical."""
    assert goal_pace_insight(Decimal("0"), Decimal("900000"), Decimal(20) / Decimal(30)) is None
    assert goal_pace_insight(Decimal("0"), Decimal("900000")).severity == "critical"


@pytest.mark.parametrize(
    ("year_month", "today", "expected"),
    [
        ("2026-07", date(2026, 7, 15), "이번달"),
        ("2026-06", date(2026, 7, 1), "지난달"),
        ("2025-12", date(2026, 1, 1), "지난달"),
        ("2026-03", date(2026, 7, 15), "3월"),
        ("2025-11", date(2026, 7, 15), "2025년 11월"),
    ],
)
def test_month_label_names_the_month_the_advice_is_about(year_month, today, expected):
    assert month_label(year_month, today) == expected


def test_month_rules_use_the_given_month_label():
    assert savings_rate_insight(_totals(1000, 900, 0, 900), label="지난달").message.startswith("지난달 저축률")
    assert goal_pace_insight(Decimal("0"), Decimal("900000"), label="3월").message.startswith("3월 저축·투자가")


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 7, 10), Decimal(10) / Decimal(31)),
        (date(2026, 7, 31), Decimal(1)),
        (date(2026, 8, 1), None),  # 끝난 달
        (date(2026, 6, 30), None),  # 아직 시작 안 한 달
    ],
)
def test_month_elapsed_ratio(today, expected):
    assert coaching_engine.month_elapsed_ratio(date(2026, 7, 1), date(2026, 7, 31), today) == expected


@pytest.mark.parametrize(
    "planned,deposits,goals_monthly,surplus,expected",
    [
        # 저축·투자 계획이 있으면 계획 대비 실제 납입액 — 수입−지출(surplus)은 보지 않는다
        (500_000, 300_000, 900_000, 2_000_000, (300_000, 500_000)),
        # 계획이 없으면 목표 월 저축액 합 대비 수입−지출로 폴백
        (0, 300_000, 900_000, 2_000_000, (2_000_000, 900_000)),
        (0, 0, 0, 100_000, (100_000, 0)),
    ],
)
def test_savings_pace_basis_prefers_savings_plan(planned, deposits, goals_monthly, surplus, expected):
    result = savings_pace_basis(Decimal(planned), Decimal(deposits), Decimal(goals_monthly), Decimal(surplus))
    assert result == (Decimal(expected[0]), Decimal(expected[1]))


# --- savings execution: actual net-worth savings growth vs theoretical surplus ------------

@pytest.mark.parametrize(
    "surplus,actual_saved,expected_severity",
    [
        (1_000_000, 400_000, "critical"),  # 40%
        (1_000_000, 490_000, "critical"),  # 49%
        (1_000_000, 500_000, "warning"),  # exactly 50% -> boundary is warning
        (1_000_000, 790_000, "warning"),  # 79%
        (1_000_000, 800_000, "info"),  # exactly 80% -> boundary is info
        (1_000_000, 1_000_000, "info"),  # 100%
    ],
)
def test_savings_execution_boundaries(surplus, actual_saved, expected_severity):
    insight = savings_execution_insight(Decimal(surplus), Decimal(actual_saved))
    assert insight.severity == expected_severity


def test_savings_execution_skips_when_no_surplus():
    assert savings_execution_insight(Decimal("0"), Decimal("100000")) is None
    assert savings_execution_insight(Decimal("-100000"), Decimal("100000")) is None


# --- investable surplus: surplus - actual_saved, floored at 0 -------------------------------

def test_investable_surplus_is_gap_between_surplus_and_actual_saved():
    totals = _totals(3000000, 2000000, 1000000, 500000)  # savings = 1,000,000
    assert investable_surplus(totals, Decimal("400000")) == Decimal("600000")


def test_investable_surplus_floors_at_zero_when_actual_saved_covers_surplus():
    totals = _totals(3000000, 2000000, 1000000, 500000)  # savings = 1,000,000
    assert investable_surplus(totals, Decimal("1500000")) == Decimal("0")


def test_investable_surplus_zero_when_no_surplus():
    totals = _totals(2000000, 2000000, 1000000, 500000)  # savings = 0
    assert investable_surplus(totals, Decimal("100000")) == Decimal("0")
    negative_totals = _totals(1500000, 2000000, 1000000, 500000)  # savings = -500,000
    assert investable_surplus(negative_totals, Decimal("100000")) == Decimal("0")


# --- surplus allocation: split investable_surplus between emergency fund top-up and investing --

def test_surplus_allocation_goes_fully_to_emergency_fund_when_far_below_target():
    # target = 1,000,000 * 6 = 6,000,000; balance 1,000,000 -> shortfall 5,000,000, larger than surplus
    result = recommend_surplus_allocation(Decimal("300000"), Decimal("1000000"), Decimal("1000000"))
    assert result == {"emergency_fund_portion": Decimal("300000"), "investable_portion": Decimal("0")}


def test_surplus_allocation_splits_when_shortfall_smaller_than_surplus():
    # target = 6,000,000; balance 5,800,000 -> shortfall 200,000, surplus 500,000
    result = recommend_surplus_allocation(Decimal("500000"), Decimal("5800000"), Decimal("1000000"))
    assert result == {"emergency_fund_portion": Decimal("200000"), "investable_portion": Decimal("300000")}


def test_surplus_allocation_goes_fully_to_investing_when_fund_already_sufficient():
    result = recommend_surplus_allocation(Decimal("500000"), Decimal("6000000"), Decimal("1000000"))
    assert result == {"emergency_fund_portion": Decimal("0"), "investable_portion": Decimal("500000")}


def test_surplus_allocation_goes_fully_to_investing_when_no_emergency_fund_balance_set():
    result = recommend_surplus_allocation(Decimal("500000"), None, Decimal("1000000"))
    assert result == {"emergency_fund_portion": Decimal("0"), "investable_portion": Decimal("500000")}


def test_surplus_allocation_is_zero_when_no_surplus():
    result = recommend_surplus_allocation(Decimal("0"), Decimal("1000000"), Decimal("1000000"))
    assert result == {"emergency_fund_portion": Decimal("0"), "investable_portion": Decimal("0")}


# --- emergency fund: <3mo critical-ish warning, <6mo info(build up), >=6mo info(sufficient) --

def test_emergency_fund_below_minimum_is_warning():
    insight = emergency_fund_insight(Decimal("2000000"), Decimal("1000000"))  # 2 months
    assert insight.severity == "warning"


def test_emergency_fund_between_min_and_target_is_info():
    insight = emergency_fund_insight(Decimal("4000000"), Decimal("1000000"))  # 4 months
    assert insight.severity == "info"
    assert "이상적" in insight.message


def test_emergency_fund_at_target_is_sufficient():
    insight = emergency_fund_insight(Decimal("6000000"), Decimal("1000000"))  # 6 months
    assert insight.severity == "info"
    assert "충분" in insight.message


def test_emergency_fund_skips_when_no_balance_set():
    assert emergency_fund_insight(None, Decimal("1000000")) is None


# --- savings streak: consecutive trailing months meeting target, counted from the most recent -

def _h(actual, target):
    return (Decimal(actual), Decimal(target))


def test_savings_streak_counts_consecutive_months_hitting_target():
    assert savings_streak_months([_h(500_000, 500_000) for _ in range(3)]) == 3


def test_savings_streak_stops_at_first_miss_from_the_end():
    history = [
        _h(500_000, 500_000),  # met (oldest)
        _h(100_000, 500_000),  # missed
        _h(600_000, 500_000),  # met
        _h(500_000, 500_000),  # met (most recent)
    ]
    assert savings_streak_months(history) == 2


def test_savings_streak_skips_unfinished_current_month():
    history = [_h(500_000, 500_000), _h(500_000, 500_000), _h(0, 500_000)]
    assert savings_streak_months(history) == 0
    assert savings_streak_months(history, last_in_progress=True) == 2
    # 이번 달을 이미 채웠으면 함께 센다
    assert savings_streak_months([*history[:2], _h(500_000, 500_000)], last_in_progress=True) == 3


def test_savings_streak_stops_at_month_without_target():
    assert savings_streak_months([_h(500_000, 500_000), _h(500_000, 0)]) == 0
    assert savings_streak_months([_h(500_000, 0), _h(500_000, 500_000)]) == 1


# --- end-to-end wiring through compute_insights (uses real DB-backed services) -------------

# 끝난 달(2026-07)로 평가한다 — today를 안 넘기면 실제 시계를 읽어, 7월 중에 돌리면 목표 페이스가 경과일 비례로 바뀐다.
_AFTER_JULY = date(2026, 8, 1)

def test_compute_insights_end_to_end(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    ym = "2026-07"
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1600000"), transaction_date=date(2026, 7, 2))  # 53% fixed
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, ym, user.id, category_id=food.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 7, 10))

    insights = coaching_engine.compute_insights(db, ym, today=_AFTER_JULY)

    rule_codes = {i.rule_code for i in insights}
    assert "fixed_cost_ratio" in rule_codes  # 53% fixed >= 50% critical
    assert "budget_overrun" in rule_codes  # 식비 at 100%
    overrun = next(i for i in insights if i.rule_code == "budget_overrun")
    assert overrun.category_id == food.id
    # 모든 조언이 어느 달 기준인지 싣는다 — 링크가 그 달 가계부로 간다.
    assert {i.year_month for i in insights} == {ym}
    # critical items should sort before warning items
    severities = [i.severity for i in insights]
    assert severities == sorted(severities, key=lambda s: {"critical": 0, "warning": 1, "info": 2}[s])


def test_compute_insights_uses_precomputed_totals_breakdown_goals_when_given(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    ym = "2026-07"
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1600000"), transaction_date=date(2026, 7, 2))
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, ym, user.id, category_id=food.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 7, 10))
    start, end = date(2026, 7, 1), date(2026, 7, 31)
    totals = transaction_report_service.period_totals(db, start, end)
    breakdown = transaction_report_service.category_breakdown(db, start, end, "expense")
    goals = goal_service.list_goals(db)

    baseline = coaching_engine.compute_insights(db, ym, today=_AFTER_JULY)
    with_precomputed = coaching_engine.compute_insights(db, ym, totals=totals, breakdown=breakdown, goals=goals, today=_AFTER_JULY)

    assert {i.rule_code for i in with_precomputed} == {i.rule_code for i in baseline}
    baseline_savings_rate = next(i for i in baseline if i.rule_code == "savings_rate")
    assert baseline_savings_rate.severity == "info"  # real data: ~43% savings rate

    # passing deliberately different totals proves the override path is actually used, not silently ignored
    fabricated_totals = _totals(1_000_000, 950_000, 0, 950_000)  # 5% savings rate -> critical
    overridden = coaching_engine.compute_insights(
        db, ym, totals=fabricated_totals, breakdown=breakdown, goals=goals, today=_AFTER_JULY
    )
    overridden_savings_rate = next(i for i in overridden if i.rule_code == "savings_rate")
    assert overridden_savings_rate.severity == "critical"


def test_compute_insights_includes_goal_pace_when_goals_exist(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("1000000"))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1800000"), transaction_date=date(2026, 7, 2))

    insights = coaching_engine.compute_insights(db, "2026-07", today=_AFTER_JULY)

    assert any(i.rule_code == "goal_pace" for i in insights)


def test_compute_insights_goal_pace_compares_savings_plan_with_deposits(seeded_db):
    """저축·투자 계획이 있으면 목표 페이스는 수입−지출이 아니라 계획 대비 실제 납입액으로 판정한다."""
    from app.models.category import Category
    from app.services import savings_product_service

    db, user = seeded_db["db"], seeded_db["user"]
    savings_cat = Category(name="저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(savings_cat)
    db.commit()
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("1000000"))
    # 수입−지출은 넉넉하지만(2,000,000) 적금 납입은 계획(1,000,000)의 30%뿐
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_cat.id, type_="expense", amount=Decimal("300000"), transaction_date=date(2026, 7, 3), savings_product_id=product.id
    )

    [pace] = [i for i in coaching_engine.compute_insights(db, "2026-07", today=date(2026, 8, 1)) if i.rule_code == "goal_pace"]

    assert pace.severity == "critical"
    assert "30%" in pace.message

    # 같은 납입이 7월 9일 현재라면 오늘까지 몫(100만 × 9/31 ≈ 29만) 대비 100%를 넘는다
    [pace] = [i for i in coaching_engine.compute_insights(db, "2026-07", today=date(2026, 7, 9)) if i.rule_code == "goal_pace"]
    assert pace.severity == "info"


def _seed_month_with_deposit(seeded_db):
    """7월: 수입 200만 − 지출 100만 = 여유 100만, 그중 30만을 적금에 납입."""
    from app.models.category import Category

    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("2000000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000000"), transaction_date=date(2026, 7, 2))
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("300000"))
    savings_cat = Category(name="저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(savings_cat)
    db.commit()
    transaction_service.create_transaction(db, user_id=user.id, category_id=savings_cat.id, type_="expense", amount=Decimal("300000"), transaction_date=date(2026, 7, 3), savings_product_id=product.id)
    return db, product


def test_compute_insights_savings_execution_compares_deposits_for_finished_month(seeded_db):
    db, _ = _seed_month_with_deposit(seeded_db)

    insights = coaching_engine.compute_insights(db, "2026-07", today=date(2026, 8, 1))

    savings_execution = next(i for i in insights if i.rule_code == "savings_execution")
    assert savings_execution.severity == "critical"
    assert "300,000원(30%)" in savings_execution.message
    assert "이번달" not in savings_execution.message  # 끝난 달에만 나오는 문구다


def test_compute_insights_savings_execution_ignores_snapshot_changes(seeded_db):
    """평가액이 올라도 저축한 것으로 치지 않는다 — 매월 1일 스냅샷 차이는 지난달 변화이기도 하다."""
    db, product = _seed_month_with_deposit(seeded_db)
    net_worth_service.record_snapshot(db, today=date(2026, 7, 1))
    savings_product_service.update_product(db, product.id, "적금", Decimal("5000000"), Decimal("300000"), "savings")
    net_worth_service.record_snapshot(db, today=date(2026, 8, 1))

    insights = coaching_engine.compute_insights(db, "2026-07", today=date(2026, 8, 1))

    assert "300,000원(30%)" in next(i for i in insights if i.rule_code == "savings_execution").message


def test_compute_insights_skips_savings_execution_for_month_in_progress(seeded_db):
    """달 초에는 납입 전이라 "0원뿐" 경고가 된다."""
    db, _ = _seed_month_with_deposit(seeded_db)

    insights = coaching_engine.compute_insights(db, "2026-07", today=date(2026, 7, 31))

    assert not any(i.rule_code == "savings_execution" for i in insights)


def test_compute_insights_includes_emergency_fund_when_balance_set(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1000000"), transaction_date=date(2026, 6, 1))
    savings_product_service.create_product(
        db, "비상금", Decimal("2000000"), Decimal("0"), product_type="emergency_fund"
    )

    insights = coaching_engine.compute_insights(db, "2026-07", today=_AFTER_JULY)

    assert any(i.rule_code == "emergency_fund" for i in insights)


def test_household_thresholds_drive_the_remaining_rules(seeded_db):
    """설정 화면에서 바꾼 비상금 개월·목표 페이스 기준이 코칭·여유자금 배분·통장 구성에 똑같이 쓰인다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1000000"), transaction_date=date(2026, 6, 1))
    savings_product_service.create_product(db, "비상금", Decimal("2500000"), Decimal("0"), product_type="emergency_fund")
    defaults = coaching_settings_service.get_thresholds(db)
    coaching_settings_service.set_thresholds(
        db, {**defaults, "emergency_fund_min_months": 1, "emergency_fund_target_months": 2}, user.id
    )

    insights = coaching_engine.compute_insights(db, "2026-07", today=_AFTER_JULY)
    allocation = savings_coaching_service.compute_surplus_allocation(db, date(2026, 7, 1), Decimal("500000"))
    structure = account_structure_service.build(db, "2026-07")

    fund = next(i for i in insights if i.rule_code == "emergency_fund")
    assert "충분합니다" in fund.message  # 2.5개월치 ≥ 목표 2개월 (기본 6개월이면 "최소 3개월치")
    assert allocation == {"emergency_fund_portion": Decimal("0"), "investable_portion": Decimal("500000")}
    assert structure["emergency_fund"]["target_months"] == 2


def test_month_count_thresholds_are_whole_numbers(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    defaults = coaching_settings_service.get_thresholds(db)
    coaching_settings_service.set_thresholds(db, {**defaults, "emergency_fund_target_months": 4}, user.id)
    saved = coaching_settings_service.get_thresholds(db)
    assert saved["emergency_fund_target_months"] == 4 and isinstance(saved["emergency_fund_target_months"], int)


@pytest.mark.parametrize(
    ("rule", "default_severity", "custom_severity"),
    [
        (lambda **kw: goal_pace_insight(Decimal("80"), Decimal("100"), **kw), "warning", "info"),
        (lambda **kw: savings_execution_insight(Decimal("100"), Decimal("60"), **kw), "warning", "info"),
    ],
)
def test_pace_rules_accept_household_thresholds(rule, default_severity, custom_severity):
    assert rule().severity == default_severity
    custom = {"info_pct": 75, "critical_pct": 50} if rule().rule_code == "goal_pace" else {"warn_pct": 55, "critical_pct": 30}
    assert rule(**custom).severity == custom_severity


def test_variable_trend_accepts_household_flag_pct():
    breakdown = [{"category_id": 1, "name": "식비", "type": "variable", "amount": Decimal("115")}]
    assert variable_spend_trend_insights(breakdown, {1: Decimal("100")}) == []  # 기본 20%
    assert len(variable_spend_trend_insights(breakdown, {1: Decimal("100")}, flag_pct=10)) == 1


def test_emergency_fund_context_treats_zero_balance_as_empty_fund_not_missing(seeded_db):
    # 잔액 0원짜리 비상금 상품은 "설정 없음"이 아니라 "바닥남" — 경고가 가장 필요한 상태다.
    from app.models.savings_product import SavingsProduct

    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    db.add(SavingsProduct(name="비상금", product_type="emergency_fund", current_balance=Decimal("0"),
                          monthly_saving_amount=Decimal("0")))
    db.commit()
    # 직전 3개월(4~6월) 중 거래가 있는 두 달만 센다 → (100000 + 50001) / 2 = 75000.5 → 원 단위로 반올림.
    # 진행 중인 7월 거래는 평균에 넣지 않는다.
    for amount, day in (("50001", date(2026, 4, 1)), ("100000", date(2026, 6, 1)), ("999999", date(2026, 7, 1))):
        transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal(amount), transaction_date=day)

    balance, avg_fixed = savings_coaching_service.emergency_fund_context(db, date(2026, 7, 1))

    assert balance == Decimal("0")
    assert avg_fixed == Decimal("75000")
    insight = emergency_fund_insight(balance, avg_fixed)
    assert insight is not None and insight.severity == "warning"
    allocation = savings_coaching_service.compute_surplus_allocation(db, date(2026, 7, 1), Decimal("50000"))
    assert allocation["emergency_fund_portion"] == Decimal("50000")


def test_emergency_fund_context_none_when_no_fund_registered(seeded_db):
    assert savings_coaching_service.emergency_fund_context(seeded_db["db"], date(2026, 7, 1)) == (None, None)


def test_savings_pace_history_uses_plan_when_present_and_falls_back_per_month(monkeypatch):
    # 계획이 있는 달은 (납입액, 계획액), 없는 달은 (수입−지출, 목표 월 저축액 합) — 대시보드·요약 메일이 공유한다.
    from types import SimpleNamespace

    from app.services import savings_coaching_service, savings_product_plan_service

    monkeypatch.setattr(
        savings_product_plan_service,
        "plan_totals_for_months",
        lambda _db, months: {"2026-06": (Decimal("0"), Decimal("0")), "2026-07": (Decimal("300000"), Decimal("250000"))},
    )
    trend = [
        {"year_month": "2026-06", "income": Decimal("3000000"), "expense": Decimal("2600000")},
        {"year_month": "2026-07", "income": Decimal("3000000"), "expense": Decimal("2000000")},
    ]
    from app.services import goal_progress_service

    goals = [
        SimpleNamespace(id=1, kind="goal", funding_sources=[], monthly_saving_amount=Decimal("200000"), required_amount=Decimal("5000000"), achieved_on=None, archived_at=None),
        SimpleNamespace(id=2, kind="goal", funding_sources=[], monthly_saving_amount=Decimal("100000"), required_amount=Decimal("5000000"), achieved_on=None, archived_at=None),
    ]
    monkeypatch.setattr(goal_progress_service, "current_amounts", lambda _db, gs: {g.id: Decimal("0") for g in gs})

    history = savings_coaching_service.savings_pace_history(None, trend, goals)

    assert history == [(Decimal("400000"), Decimal("300000")), (Decimal("250000"), Decimal("300000"))]
    assert savings_coaching_service.savings_streak_months(history) == 0


def test_compute_surplus_allocation_without_emergency_fund_invests_everything(seeded_db):
    from app.services import savings_coaching_service

    result = savings_coaching_service.compute_surplus_allocation(seeded_db["db"], date(2026, 7, 1), Decimal("500000"))
    assert result == {"emergency_fund_portion": Decimal("0"), "investable_portion": Decimal("500000")}


def test_compute_insights_budget_rows_use_the_given_breakdown(seeded_db):
    """넘겨받은 지출 분해를 예산 대비 실적에도 쓴다(같은 달을 다시 조회하지 않는다)."""
    from unittest.mock import patch

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, "2026-07", user.id, category_id=food.id
    )
    breakdown = [{"category_id": food.id, "name": food.name, "color": "#000", "type": food.type, "amount": Decimal("100000")}]

    with patch("app.services.budget_service.category_breakdown") as requery:
        insights = coaching_engine.compute_insights(db, "2026-07", breakdown=breakdown, today=_AFTER_JULY)

    requery.assert_not_called()
    assert "budget_overrun" in {i.rule_code for i in insights}  # 거래가 없어도 넘긴 분해 기준 100%


# --- 통장 구성(account_structure_insight) ---


def _structure(basis="plan", remaining=("100000", "50000"), slots=None):
    members = [
        {"display_name": name, "remaining": Decimal(value)} for name, value in zip(("나", "배우자"), remaining, strict=True)
    ]
    return {"basis": basis, "members": members, "slots": slots if slots is not None else []}


def _slot(role, label, accounts=(), status=None):
    return {
        "role": role,
        "label": label,
        "accounts": [{"id": i, "name": f"통장{i}"} for i in accounts],
        "status": status or ("ok" if accounts else "missing"),
    }


def test_account_structure_insight_warns_the_most_short_member():
    insight = coaching_engine.account_structure_insight(_structure(remaining=("-30000", "-120000")))

    assert insight.rule_code == "account_structure"
    assert insight.severity == "warning"
    assert "배우자 몫이 120,000원 모자라요" in insight.message


def test_account_structure_insight_ignores_shortfall_without_income_basis():
    assert coaching_engine.account_structure_insight(_structure(basis="equal", remaining=("-500000", "-500000"))) is None


def test_account_structure_insight_suggests_missing_shared_accounts_only_once_roles_are_used():
    unused = [_slot("salary", "월급통장"), _slot("fixed", "고정비 통장"), _slot("living", "생활비 통장")]
    assert coaching_engine.account_structure_insight(_structure(slots=unused)) is None

    started = [_slot("salary", "월급통장", accounts=[1]), _slot("fixed", "고정비 통장"), _slot("living", "생활비 통장")]
    insight = coaching_engine.account_structure_insight(_structure(slots=started))
    assert insight.severity == "info"
    assert "공동 고정비 통장·생활비 통장" in insight.message

    done = [_slot("fixed", "고정비 통장", accounts=[1]), _slot("living", "생활비 통장", accounts=[2])]
    assert coaching_engine.account_structure_insight(_structure(slots=done)) is None


def test_compute_insights_includes_account_structure_shortfall(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "income", user.id, "월급", Decimal("1000000"), 0, "2026-08", user.id)
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("1500000"), 0, "2026-08", user.id)

    insights = coaching_engine.compute_insights(db, "2026-08", today=date(2026, 8, 15))

    structure = next(i for i in insights if i.rule_code == "account_structure")
    assert structure.severity == "warning"
    assert structure.year_month == "2026-08"
