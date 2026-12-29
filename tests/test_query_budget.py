"""홈·자주 여는 화면 요청의 DB 쿼리 수 상한 — 응답 헤더 `Server-Timing`(app/utils/query_stats.py)으로 센다.

홈은 한 요청에 여러 서비스가 같은 달·같은 거래를 다시 읽기 쉬워 회귀가 눈에 안 띈다. 상한은 지금 값으로 고정하고,
쿼리를 줄이면 낮춘다(늘리는 PR은 이유를 적고 올린다). SQLite 기준이라 운영 Postgres와 수가 조금 다를 수 있다 —
절대값보다 변화를 본다."""

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.services import (
    account_service,
    cashflow_plan_service,
    event_service,
    gift_ledger_service,
    goal_service,
    recurring_service,
    savings_product_service,
)
from tests.factories import make_transaction, make_user

# 2026-12-07 측정값. PR H 30·20 → 요청 단위 캐시(`request_cache`)로 21·13. 2026-12-15 홈 마지막 기록일 +1 → 22.
# 2026-12-24 가구에 목표를 넣어 다시 잼(29·20) → 목표 관계가 되돌아오며 컬렉션을 다시 읽던 것(`goal_service.LIST_GOAL_OPTIONS`)과
# 코칭·계획 요약이 같은 달 합계·예산·평균을 두 번 읽던 것을 요청 캐시로 줄여 25·16.
BUDGETS = {
    "/api/v1/dashboard": 25,
    "/api/v1/dashboard/bootstrap": 16,
    # 2026-12-23 석 달 치를 한 번에 읽게 고쳐 17 → 9(달마다 반복거래 회차·작년 지출·보험을 다시 읽었다). 홈 월말 카드·계획 화면
    "/api/v1/dashboard/upcoming-expenses": 9,
    # 2026-12-24 아래는 같은 날 처음 넣은 상한(괄호는 고치기 전). 월초 회고 카드·월간 메일 30 → 21
    "/api/v1/dashboard/monthly-retrospective": 21,
    # 목표 화면 10 → 6
    "/api/v1/financial-goals": 6,
    # 홈 이번 달 흐름 17 → 13
    "/api/v1/dashboard/month-outlook": 13,
    # 자산 › 통장 구성 14 → 9
    "/api/v1/account-structure": 9,
    # 2026-12-25 월말 정리(처음 넣은 상한) — 정산·중복·잔액·계획을 한 번에 센다
    "/api/v1/dashboard/month-close": 11,
    # 2026-12-26 경조사 장부(처음 넣은 상한) — 기록 수와 상관없이 같아야 한다(가계부와 이은 기록 포함)
    "/api/v1/gifts": 1,
    "/api/v1/gifts/people": 1,
    "/api/v1/gifts/history?name=김민준": 1,
    # 홈 "장부에 적기" — 경조사 일정 한 번 + 그 사람들의 기록 한 번(일정 수와 상관없이)
    "/api/v1/gifts/pending-events": 2,
    # 2026-12-26 홈 무지출 한 줄·가계부 달력 — 첫 거래 날 + 두 달의 쓴 날짜
    "/api/v1/dashboard/no-spend": 2,
    # 2026-12-29 이번 주 생활비(처음 넣은 상한) — 그 달 계획 + 이번 주 전·이번 주 변동 지출(평균 폴백이면 +1)
    "/api/v1/dashboard/week-budget": 4,
    # 큰 지출 알림의 "물어보기"가 여는 거래 하나
    "/api/v1/transactions/1": 2,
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
    account = account_service.create_account(db, name="생활비", account_type="bank", initial_balance=Decimal("0"))
    product = savings_product_service.create_product(
        db, name="적금", current_balance=Decimal("1000000"), monthly_saving_amount=Decimal("300000"), owner_user_id=me.id
    )
    # 목표 → 자금원 → 상품 → 목표로 관계가 되돌아오는 경로가 쿼리를 늘리지 않는지 보려면 상품을 자금원으로 쓰는 목표가 있어야 한다.
    goal_service.create_goal(
        db,
        priority=1,
        name="내 집 마련",
        target_age=None,
        required_amount=Decimal("50000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2030, 1, 1),
        funding_sources=[{"type": "savings_product", "id": product.id}],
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
    # 경조사 기록 — 사람 셋, 낸 돈 일부는 가계부에 함께 적어 거래와 잇는다
    for index, name in enumerate(["김민준", "이서연", "박지훈"] * 3):
        gift_ledger_service.create_gift(
            db,
            direction="given" if index % 2 == 0 else "received",
            person_name=name,
            relation="친구",
            event_kind="wedding",
            event_date=today - timedelta(days=30 * index),
            amount=Decimal("100000"),
            side_user_id=me.id,
            memo=None,
            transaction_id=None,
            record_transaction=index % 4 == 0,
            category_id=food.id,
            created_by=me.id,
        )
    # 지난 경조사 일정 — 장부에 낸 돈이 있는 사람(이서연)·없는 사람
    for days_ago, name in [(1, "최유나"), (3, "이서연"), (5, "정하준")]:
        event_service.create_event(
            db,
            created_by=me.id,
            title=f"{name} 결혼식",
            start_at=datetime.combine(today - timedelta(days=days_ago), time(12)),
            gift_person_name=name,
            gift_event_kind="wedding",
        )
    return seeded_db


@pytest.mark.parametrize("path", sorted(BUDGETS))
def test_home_requests_stay_within_query_budget(client, household, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    count = _query_count(response)
    assert count <= BUDGETS[path], f"{path}: {count} queries > {BUDGETS[path]}"
