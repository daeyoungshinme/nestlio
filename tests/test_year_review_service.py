"""연말 부부 결산 — 한 해 합계·저축률·각자 모은 돈·가장 많이 쓴 달·태그·이룬 목표·순자산 변화·정산한 달."""

from datetime import date, datetime
from decimal import Decimal

from app.models.category import Category
from app.models.financial_goal import FinancialGoal
from app.models.net_worth_snapshot import NetWorthSnapshot
from app.services import (
    account_service,
    annual_plan_service,
    gift_ledger_service,
    settlement_service,
    year_review_service,
)
from tests.factories import make_transaction, make_user

TODAY = date(2026, 12, 20)


def test_year_review_sums_the_year_and_finds_highlights(seeded_db):
    db, me, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    spouse = make_user(db)
    make_transaction(db, me, salary, "3000000", date(2026, 3, 25), type_="income", owner_user_id=me.id)
    make_transaction(db, me, food, "100000", date(2026, 3, 5), tags=["제주여행"])
    make_transaction(db, me, food, "400000", date(2026, 7, 5), owner_user_id=spouse.id, tags=["제주여행"])
    make_transaction(db, me, food, "-50000", date(2026, 7, 6))  # 환불은 순액에서 빠진다
    make_transaction(db, me, food, "999999", date(2025, 12, 31))  # 다른 해
    db.add(Category(name="적금", type="fixed", color="#000000", is_savings=True))
    db.commit()
    savings = db.query(Category).filter_by(name="적금").one()
    make_transaction(db, me, savings, "200000", date(2026, 4, 1), owner_user_id=me.id)

    result = year_review_service.build(db, 2026, today=TODAY)

    assert result["in_progress"] is True and result["months_with_records"] == 2
    assert result["totals"]["income"] == Decimal("3000000") and result["totals"]["expense"] == Decimal("450000")
    assert result["savings_investment"] == Decimal("200000")
    assert result["savings_rate_pct"] == Decimal("85.0")  # (300만 - 45만) / 300만
    assert result["biggest_expense_month"] == {"year_month": "2026-07", "expense": Decimal("350000")}
    assert result["monthly_average_expense"] == Decimal("225000")
    [top] = result["top_categories"]
    assert top["category_id"] == food.id and top["amount"] == Decimal("450000")
    [tag] = result["top_tags"]
    assert tag["name"] == "제주여행" and tag["expense"] == Decimal("500000")
    by_owner = {o["owner_user_id"]: o for o in result["owner_totals"]}
    assert by_owner[spouse.id]["expense"] == Decimal("400000")
    assert by_owner[me.id]["savings_investment"] == Decimal("200000")


def test_year_review_goals_net_worth_and_settlements(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    db.add_all([
        FinancialGoal(name="비상금", required_amount=Decimal("5000000"), achieved_on=date(2026, 5, 2)),
        FinancialGoal(name="작년 목표", required_amount=Decimal("1000000"), achieved_on=date(2025, 11, 1)),
        FinancialGoal(name="진행 중", required_amount=Decimal("9000000")),
        # 스냅샷은 그달 1일 값 — 2026년은 2026-01(연초)부터 2027-01(연말)까지
        NetWorthSnapshot(year_month="2025-12", snapshot_date=date(2025, 12, 1), net_worth=Decimal("1")),
        NetWorthSnapshot(year_month="2026-01", snapshot_date=date(2026, 1, 1), net_worth=Decimal("50000000")),
        NetWorthSnapshot(year_month="2026-12", snapshot_date=date(2026, 12, 1), net_worth=Decimal("60000000")),
        NetWorthSnapshot(year_month="2027-01", snapshot_date=date(2027, 1, 1), net_worth=Decimal("62000000")),
        NetWorthSnapshot(year_month="2027-02", snapshot_date=date(2027, 2, 1), net_worth=Decimal("99")),
    ])
    db.commit()
    mine = account_service.create_account(db, "내 통장", "bank", Decimal("0"), owner_user_id=me.id)
    for month in (3, 4):
        make_transaction(db, me, seeded_db["food"], "20000", date(2026, month, 3), account_id=mine.id)
        settlement_service.settle(
            db, f"2026-0{month}", settlement_service.Transfer(spouse.id, me.id, Decimal("10000")),
            user_id=me.id, now=datetime(2026, month + 1, 1, 9),
        )
    settlement_service.unsettle(db, "2026-04", user_id=me.id)  # 취소한 달은 세지 않는다

    result = year_review_service.build(db, 2026, today=TODAY)

    assert [g["name"] for g in result["goals_achieved"]] == ["비상금"]
    assert result["net_worth"] == {
        "start_date": date(2026, 1, 1), "start": Decimal("50000000"),
        "end_date": date(2027, 1, 1), "end": Decimal("62000000"), "change": Decimal("12000000"),
    }
    # 연말 기록이 아직 없으면(올해) 마지막 기록까지
    in_progress = year_review_service.build(db, 2027, today=date(2027, 1, 20))["net_worth"]
    assert (in_progress["start_date"], in_progress["end_date"]) == (date(2027, 1, 1), date(2027, 2, 1))
    assert (result["settled_months"], result["settled_total"]) == (1, Decimal("10000"))


def test_year_review_compares_with_the_same_period_last_year(seeded_db):
    """진행 중인 올해는 지난해 같은 기간(1월 1일 ~ 1년 전 오늘)과, 끝난 해는 지난해 한 해와 비교한다."""
    db, me, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    make_transaction(db, me, salary, "2000000", date(2025, 3, 25), type_="income")
    make_transaction(db, me, food, "500000", date(2025, 3, 5))
    make_transaction(db, me, food, "700000", date(2025, 12, 25))  # 1년 전 오늘(12-20) 뒤 — 진행 중 비교엔 빠진다
    make_transaction(db, me, salary, "3000000", date(2026, 3, 25), type_="income")
    make_transaction(db, me, food, "450000", date(2026, 3, 5))

    prev = year_review_service.build(db, 2026, today=TODAY)["previous_year"]

    assert (prev["start"], prev["end"]) == (date(2025, 1, 1), date(2025, 12, 20))
    assert (prev["income"], prev["expense"], prev["savings_rate_pct"]) == (Decimal("2000000"), Decimal("500000"), Decimal("75.0"))
    full = year_review_service.build(db, 2026, today=date(2027, 1, 1))["previous_year"]
    assert full["end"] == date(2025, 12, 31) and full["expense"] == Decimal("1200000")
    assert year_review_service.build(db, 2025, today=TODAY)["previous_year"] is None  # 2024년 기록 없음


def _plan(db, user, year, section, category, monthly):
    annual_plan_service.upsert_item(
        db, None, year, section, None, category.name, category.id, 0, user.id, f"{year}-01", f"{year}-12",
        monthly_targets=[{"year_month": f"{year}-{m:02d}", "target_amount": Decimal(monthly)} for m in range(1, 13)],
    )


def test_year_review_compares_with_the_years_plan(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    food, rent, events = seeded_db["food"], seeded_db["rent"], seeded_db["events"]
    _plan(db, me, 2025, "variable", food, "300000")  # 한 해 360만
    _plan(db, me, 2025, "fixed", rent, "800000")  # 한 해 960만
    make_transaction(db, me, food, "4000000", date(2025, 5, 5))
    make_transaction(db, me, rent, "9000000", date(2025, 6, 5))
    make_transaction(db, me, events, "200000", date(2025, 7, 5))  # 계획에 없던 지출

    plan = year_review_service.build(db, 2025, today=TODAY)["plan"]

    assert {(s["section"], s["planned"], s["actual"]) for s in plan["sections"]} == {
        ("fixed", Decimal("9600000"), Decimal("9000000")),
        ("variable", Decimal("3600000"), Decimal("4000000")),
        ("irregular", Decimal("0"), Decimal("200000")),
    }
    assert [(c["name"], c["actual"] - c["budget"]) for c in plan["over_categories"]] == [(food.name, Decimal("400000"))]
    assert [c["name"] for c in plan["unplanned_categories"]] == [events.name]
    assert [(c["name"], c["budget"] - c["actual"]) for c in plan["under_categories"]] == [(rent.name, Decimal("600000"))]


def test_year_review_unplanned_skips_sections_planned_by_a_free_text_item(seeded_db):
    """카테고리 없는 "생활비" 항목으로 변동지출을 계획했으면 변동 카테고리 지출은 계획에 없던 지출이 아니다."""
    db, me, food, events = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["events"]
    annual_plan_service.upsert_item(
        db, None, 2025, "variable", None, "생활비", None, 0, me.id, "2025-01", "2025-12",
        monthly_targets=[{"year_month": f"2025-{m:02d}", "target_amount": Decimal("500000")} for m in range(1, 13)],
    )
    make_transaction(db, me, food, "300000", date(2025, 5, 5))  # 변동 — 생활비로 계획됨
    make_transaction(db, me, events, "200000", date(2025, 7, 5))  # 비정기 — 계획 없음

    plan = year_review_service.build(db, 2025, today=TODAY)["plan"]

    assert [c["name"] for c in plan["unplanned_categories"]] == [events.name]


def test_year_review_plan_in_progress_counts_months_so_far_and_skips_under(seeded_db):
    db, me, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    _plan(db, me, 2026, "fixed", rent, "800000")
    make_transaction(db, me, rent, "800000", date(2026, 3, 5))

    plan = year_review_service.build(db, 2026, today=TODAY)["plan"]

    [fixed] = plan["sections"]
    assert fixed["planned"] == Decimal("9600000")  # 12월 20일 — 12월까지 지나간 달
    assert plan["under_categories"] == []  # 진행 중인 해는 남은 달 몫이 섞여 덜 쓴 곳을 말하지 않는다
    assert year_review_service.build(db, 2024, today=TODAY)["plan"] is None  # 계획 없는 해


def test_in_progress_year_counts_up_to_today_only(seeded_db):
    """올해 결산은 오늘까지 — 미래 날짜로 미리 적은 거래는 합계·달·태그·지난해 비교에 섞이지 않는다."""
    db, me, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, me, food, "100000", date(2026, 12, 5), tags=["연말"])
    make_transaction(db, me, food, "900000", date(2026, 12, 25), tags=["연말"])  # 오늘(12-20) 뒤
    make_transaction(db, me, food, "50000", date(2025, 12, 5))

    result = year_review_service.build(db, 2026, today=TODAY)

    assert result["end"] == TODAY
    assert result["totals"]["expense"] == Decimal("100000")
    assert result["biggest_expense_month"] == {"year_month": "2026-12", "expense": Decimal("100000")}
    assert result["top_tags"][0]["expense"] == Decimal("100000")
    assert result["previous_year"]["expense"] == Decimal("50000")
    done = year_review_service.build(db, 2026, today=date(2027, 1, 1))
    assert done["end"] == date(2026, 12, 31) and done["totals"]["expense"] == Decimal("1000000")


def test_empty_past_year(seeded_db):
    result = year_review_service.build(seeded_db["db"], 2024, today=TODAY)
    assert result["in_progress"] is False and result["months_with_records"] == 0
    assert result["savings_rate_pct"] is None and result["biggest_expense_month"] is None
    assert result["monthly_average_expense"] is None and result["net_worth"] is None
    assert result["top_tags"] == [] and result["goals_achieved"] == []


def _gift(db, user, direction, day, amount):
    return gift_ledger_service.create_gift(
        db,
        direction=direction,
        person_name="김민준",
        relation=None,
        event_kind="wedding",
        event_date=day,
        amount=Decimal(amount),
        side_user_id=None,
        memo=None,
        transaction_id=None,
        record_transaction=False,
        category_id=None,
        created_by=user.id,
    )


def test_year_review_gifts_count_the_ledger_up_to_today(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    _gift(db, me, "given", date(2026, 4, 11), "100000")
    _gift(db, me, "received", date(2026, 12, 19), "50000")
    _gift(db, me, "given", date(2026, 12, 27), "70000")  # 오늘(12-20) 뒤 — 진행 중 결산엔 빠진다

    gifts = year_review_service.build(db, 2026, today=TODAY)["gifts"]

    assert (gifts["given_total"], gifts["given_count"]) == (Decimal("100000"), 1)
    assert (gifts["received_total"], gifts["received_count"]) == (Decimal("50000"), 1)
    assert year_review_service.build(db, 2026, today=date(2027, 1, 1))["gifts"]["given_count"] == 2
    assert year_review_service.build(db, 2025, today=TODAY)["gifts"] is None
