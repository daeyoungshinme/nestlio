"""월말 정리 — 한 달을 닫을 때 부부가 차례로 확인할 다섯 가지가 얼마나 남았는지(안내 전용, DB 쓰기 없음).

단계마다 이미 있는 화면으로 잇는다: 예상 금액 확인(가계부), 두 번 적은 내역(가계부), 통장 잔액 맞추기(자산), 부부 정산(가계부),
다음 달 계획(계획 — 지난달 복사 또는 새해 계획 마법사). 여기서는 상태만 세고 판정 기준은 각 서비스의 것을 그대로 쓴다.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.models.annual_plan_item import AnnualPlanItem
from app.services import (
    account_service,
    annual_plan_service,
    request_cache,
    settlement_service,
    transaction_duplicate_service,
    transaction_service,
)
from app.utils.dates import month_bounds, parse_year_month, shift_month, year_month_str

StepKey = Literal["estimated", "duplicates", "balances", "settlement", "next_plan"]
StepStatus = Literal["todo", "done", "skip"]
# 다음 달 계획을 채우는 방법 — 이번 달 계획을 그대로 옮기기 / 새해 계획 마법사(이듬해 계획이 비었을 때) / 계획 화면에서 직접
PlanAction = Literal["copy_previous_month", "new_year_wizard", "open_plan"]

# 이 날까지는 지난달을 닫는 때로 본다(월초 회고 카드와 같은 기간)
CLOSE_PREVIOUS_MONTH_UNTIL_DAY = 7


def default_month(today: date) -> str:
    """기본으로 정리할 달 — 1~7일이면 지난달, 그 뒤엔 이번 달."""
    if today.day <= CLOSE_PREVIOUS_MONTH_UNTIL_DAY:
        return year_month_str(shift_month(today, -1))
    return year_month_str(today)


def _step(key: StepKey, status: StepStatus, count: int = 0, amount: Decimal | None = None, action=None) -> dict:
    return {"key": key, "status": status, "count": count, "amount": amount, "action": action}


def _estimated(db: Session, start: date, end: date) -> dict:
    count = sum(1 for tx in transaction_service.list_estimated(db) if start <= tx.transaction_date <= end)
    return _step("estimated", "todo" if count else "done", count)


def _duplicates(db: Session, start: date, end: date, today: date) -> dict:
    """그 달 거래가 하나라도 든 쌍 — 목록은 최근 날짜부터 `MAX_PAIRS`개라 정리하는 최근 달은 빠지지 않는다."""
    pairs, _ = transaction_duplicate_service.find_pairs(db, today=today)
    count = sum(
        1 for p in pairs if any(start <= tx.transaction_date <= end for tx in (p.first, p.second))
    )
    return _step("duplicates", "todo" if count else "done", count)


def _balances(db: Session, start: date, today: date) -> dict:
    """그 달 1일부터 실제 잔액과 맞춘 적 없는 통장(은행 계좌만 — 현금은 맞출 곳이 없다). 직접 맞춤·growlio 동기화 모두 센다."""
    bank_ids = {a.id for a in account_service.list_accounts(db) if a.account_type == "bank"}
    if not bank_ids:
        return _step("balances", "skip")
    stale = sum(
        1
        for row in account_service.list_balance_checks(db, today)
        if row["account_id"] in bank_ids and (row["checked_at"] is None or row["checked_at"].date() < start)
    )
    return _step("balances", "todo" if stale else "done", stale)


def _settlement(db: Session, year_month: str) -> dict:
    """정산 전이면 보낼 돈, 정산한 뒤 거래가 바뀌었으면 그 차액(`settlement_service.pending_message`와 같은 기준)."""
    result = settlement_service.build(db, year_month)
    if not result["available"]:
        return _step("settlement", "skip")
    pending = result["remaining"] if result["settled"] is not None else result["transfer"]
    if pending is None:
        return _step("settlement", "done")
    return _step("settlement", "todo", 1, pending.amount)


def _next_plan(db: Session, year_month: str) -> dict:
    """다음 달 계획이 비었는지. 비었으면 채울 방법을 고른다 — 이듬해 계획이 통째로 비었으면 새해 마법사, 이번 달 계획이
    있으면 그대로 옮기기, 둘 다 아니면 계획 화면."""
    next_month = shift_month(parse_year_month(year_month), 1)
    if annual_plan_service.monthly_targets_for_month(db, year_month_str(next_month)):
        return _step("next_plan", "done")
    if next_month.month == 1 and db.query(AnnualPlanItem.id).filter(AnnualPlanItem.year == next_month.year).first() is None:
        return _step("next_plan", "todo", action="new_year_wizard")
    if annual_plan_service.monthly_targets_for_month(db, year_month):
        return _step("next_plan", "todo", action="copy_previous_month")
    return _step("next_plan", "todo", action="open_plan")


@request_cache.scoped
def build(db: Session, year_month: str, today: date) -> dict:
    start, end = month_bounds(parse_year_month(year_month))
    steps = [
        _estimated(db, start, end),
        _duplicates(db, start, end, today),
        _balances(db, start, today),
        _settlement(db, year_month),
        _next_plan(db, year_month),
    ]
    return {
        "year_month": year_month,
        "next_year_month": year_month_str(shift_month(start, 1)),
        "steps": steps,
        "remaining": sum(1 for s in steps if s["status"] == "todo"),
    }
