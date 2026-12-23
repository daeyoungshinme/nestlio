"""홈 화면 요청의 DB 쿼리 수 상한 — 응답 헤더 `Server-Timing`(app/utils/query_stats.py)으로 센다.

홈은 한 요청에 여러 서비스가 같은 달·같은 거래를 다시 읽기 쉬워 회귀가 눈에 안 띈다. 상한은 지금 값으로 고정하고,
쿼리를 줄이면 낮춘다(늘리는 PR은 이유를 적고 올린다). SQLite 기준이라 운영 Postgres와 수가 조금 다를 수 있다 —
절대값보다 변화를 본다."""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services import account_service, cashflow_plan_service, recurring_service, savings_product_service
from tests.factories import make_transaction, make_user

# 2026-12-07 측정값. PR H 30·20 → 요청 단위 캐시(`request_cache`)로 21·13. 2026-12-15 홈 마지막 기록일 +1 → 22.
BUDGETS = {
    "/api/v1/dashboard": 22,
    "/api/v1/dashboard/bootstrap": 13,
    # 2026-12-23 석 달 치를 한 번에 읽게 고쳐 17 → 9(달마다 반복거래 회차·작년 지출·보험을 다시 읽었다). 홈 월말 카드·계획 화면
    "/api/v1/dashboard/upcoming-expenses": 9,
}


def _query_count(response) -> int:
    match = re.search(r'desc="(\d+) queries"', response.headers["Server-Timing"])
    assert match, response.headers.get("Server-Timing")
    return int(match.group(1))


@pytest.fixture
def household(seeded_db, frozen_today):
    """홈이 그리는 거의 모든 카드에 데이터가 있는 가구 — 빈 가구는 조기 반환이 많아 쿼리가 적게 잡힌다."""
    db, me, food, rent, salary = (seeded_db[k] for k in ("db", "user", "food", "rent", "salary"))
    spouse = make_user(db)
    account = account_service.create_account(db, name="생활비", account_type="checking", initial_balance=Decimal("0"))
    savings_product_service.create_product(
        db, name="적금", current_balance=Decimal("1000000"), monthly_saving_amount=Decimal("300000"), owner_user_id=me.id
    )
    today = frozen_today
    for months_back in range(6):
        day = (today.replace(day=1) - timedelta(days=31 * months_back)).replace(day=10)
        make_transaction(db, me, salary, "3000000", day, type_="income", owner_user_id=me.id)
        make_transaction(db, me, food, "120000", day, owner_user_id=me.id, account_id=account.id)
        make_transaction(db, spouse, food, "80000", day, owner_user_id=spouse.id)
        make_transaction(db, me, rent, "700000", day)
    ym = today.strftime("%Y-%m")
    cashflow_plan_service.upsert_item(db, None, food.type, None, food.name, Decimal("300000"), 0, ym, me.id, category_id=food.id)
    recurring_service.create_recurring(
        db,
        name="통신비",
        category_id=rent.id,
        amount=Decimal("55000"),
        frequency="monthly",
        start_date=date(today.year, today.month, 25),
        created_by=me.id,
    )
    return seeded_db


@pytest.mark.parametrize("path", sorted(BUDGETS))
def test_home_requests_stay_within_query_budget(client, household, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    count = _query_count(response)
    assert count <= BUDGETS[path], f"{path}: {count} queries > {BUDGETS[path]}"
