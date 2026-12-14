"""비정기 지출을 이듬해 나갈 달로 옮기기 — 새해 계획 마법사의 "최근 1년 평균"이 목돈을 쓴 달에 넣는다."""

from datetime import date
from decimal import Decimal

from app.models.category import Category
from app.schemas.expense_project import ExpenseProjectItemIn
from app.services import (
    annual_plan_service,
    expense_project_service,
    irregular_spending_service,
    transaction_refund_service,
)
from tests.factories import make_transaction

D = Decimal
TODAY = date(2026, 12, 14)  # 직전 12개월 = 2025-12 ~ 2026-11


def _category(db, name):
    category = Category(name=name, type="irregular")
    db.add(category)
    db.commit()
    return category


def _targets(db, year, name):
    [item] = [i for i in annual_plan_service.list_items(db, year) if i.name == name]
    return {t.year_month: t.target_amount for t in item.monthly_targets}


def test_year_average_seed_puts_lump_sums_in_their_months(seeded_db):
    db, user, events, food = (seeded_db[k] for k in ("db", "user", "events", "food"))
    holiday, tax = _category(db, "명절비"), _category(db, "자동차세/보험료")
    make_transaction(db, user, holiday, "500000", date(2026, 2, 14))
    chuseok = make_transaction(db, user, holiday, "400000", date(2026, 9, 24))
    transaction_refund_service.create_refund(
        db, chuseok.id, user_id=user.id, amount=D("50000"), transaction_date=date(2026, 9, 28)
    )
    make_transaction(db, user, tax, "300000", date(2025, 12, 20))
    make_transaction(db, user, tax, "999000", date(2026, 12, 1))  # 이번 달은 아직 안 끝나 보지 않는다
    for month in (1, 3, 5, 7, 9):  # 다섯 달에 걸쳐 쓴 것은 평균으로
        make_transaction(db, user, events, "120000", date(2026, month, 5))
    for month in range(1, 12):
        make_transaction(db, user, food, "120000", date(2026, month, 5))

    rows = {r["name"]: r for r in annual_plan_service.seed_preview(db, 2027, "recent_year_average", TODAY)["items"]}
    assert rows["명절비"]["year_months"] == ["2027-02", "2027-09"]
    assert (rows["명절비"]["months"], rows["명절비"]["year_total"]) == (2, D("850000"))

    annual_plan_service.seed_year(db, 2027, "recent_year_average", user.id, TODAY)
    assert _targets(db, 2027, "명절비") == {"2027-02": D("500000"), "2027-09": D("350000")}
    assert _targets(db, 2027, "자동차세/보험료") == {"2027-12": D("300000")}
    assert set(_targets(db, 2027, events.name).values()) == {D("50000")}  # 60만 ÷ 12
    assert len(_targets(db, 2027, events.name)) == 12
    assert len(_targets(db, 2027, food.name)) == 12


def test_three_month_average_seed_stays_even(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    make_transaction(db, user, events, "300000", date(2026, 10, 5))
    annual_plan_service.seed_year(db, 2027, "recent_average", user.id, TODAY)
    assert len(_targets(db, 2027, events.name)) == 12


def test_plan_months_moves_holidays_only_from_the_year_before(seeded_db):
    """2027년 추석은 9월 15일, 2028년은 10월 3일 — 작년(2027) 것은 10월로 옮기고 올해 이미 쓴 것은 그대로 둔다."""
    db, user = seeded_db["db"], seeded_db["user"]
    holiday = _category(db, "명절비")
    make_transaction(db, user, holiday, "500000", date(2027, 9, 14))
    for month in (1, 2):
        make_transaction(db, user, seeded_db["food"], "1000", date(2027, month, 5))
    period = date(2027, 1, 1), date(2027, 12, 31)
    assert irregular_spending_service.plan_months(db, *period, 2028) == {holiday.id: {"2028-10": D("500000")}}
    assert irregular_spending_service.plan_months(db, *period, 2027) == {holiday.id: {"2027-09": D("500000")}}


def test_plan_months_averages_when_records_are_short(seeded_db):
    """가계부를 석 달만 썼고 매달 나갔으면 목돈이 아니라 매달 쓰는 돈이다."""
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    for month, amount in ((9, "100000"), (10, "50000"), (11, "60000")):
        make_transaction(db, user, events, amount, date(2026, month, 5))
    months = irregular_spending_service.plan_months(db, date(2025, 12, 1), date(2026, 11, 30), 2027)[events.id]
    assert (len(months), set(months.values())) == (12, {D("70000")})


def test_year_average_seed_skips_project_only_category(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    wedding = _category(db, "결혼")
    project = expense_project_service.create_project(db, name="결혼 준비", items=[ExpenseProjectItemIn(name="식장")])
    make_transaction(db, user, wedding, "5000000", date(2026, 5, 1), expense_project_item_id=project["items"][0]["id"])
    assert annual_plan_service.seed_preview(db, 2027, "recent_year_average", TODAY)["items"] == []


def test_plan_months_ignores_projects_and_fully_refunded(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    project = expense_project_service.create_project(db, name="결혼 준비", items=[ExpenseProjectItemIn(name="식장")])
    make_transaction(db, user, events, "5000000", date(2026, 5, 1), expense_project_item_id=project["items"][0]["id"])
    back = make_transaction(db, user, events, "80000", date(2026, 6, 1))
    transaction_refund_service.create_refund(
        db, back.id, user_id=user.id, amount=D("80000"), transaction_date=date(2026, 6, 3)
    )
    make_transaction(db, user, events, "100000", date(2026, 7, 1))
    assert irregular_spending_service.plan_months(db, date(2026, 1, 1), date(2026, 12, 31), 2027) == {
        events.id: {"2027-07": D("100000")}
    }
