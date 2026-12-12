"""연금저축·IRP 세액공제 점검 — 올해 넣은 돈이 한도의 어디쯤이고, 더 넣으면 얼마를 더 돌려받는지 추정한다.

납입액은 연금으로 표시한 상품(`SavingsProduct.pension_type`)에 연결된 거래의 합이고, 사람은 쓴 사람이 아니라 **상품
명의자** 기준이다. 총급여는 카드 공제 점검과 같은 설정(card_deduction_service.list_profiles)을 쓴다 — 없으면 한도까지
남은 금액만 답한다. 계산(`estimate`)은 순수 함수다."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants.pension_credit import LOCAL_TAX_MULTIPLIER, PENSION_CREDIT_RULES, PensionCreditRule
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import card_deduction_service
from app.utils.dates import year_bounds
from app.utils.money import whole_won

_ZERO = Decimal("0")


@dataclass(frozen=True)
class PensionEstimate:
    credited: Decimal  # 공제 대상으로 인정되는 납입액
    room: Decimal  # 한도까지 더 넣을 수 있는 금액
    pension_room: Decimal  # 그중 연금저축에 넣어도 되는 금액(나머지는 IRP라야 공제된다)
    refund: Decimal | None  # 지금까지 넣은 돈으로 줄어드는 세금(지방소득세 포함). 총급여를 모르면 None
    extra_refund: Decimal | None  # 한도까지 채우면 더 줄어드는 세금


def estimate(rule: PensionCreditRule, salary: Decimal, pension: Decimal, irp: Decimal) -> PensionEstimate:
    pension, irp = max(pension, _ZERO), max(irp, _ZERO)
    pension_credited = min(pension, rule.pension_limit)
    credited = min(pension_credited + irp, rule.total_limit)
    room = rule.total_limit - credited
    refund = extra_refund = None
    if salary > 0:
        rate = (rule.rate_low if salary <= rule.salary_boundary else rule.rate_high) * LOCAL_TAX_MULTIPLIER
        refund, extra_refund = whole_won(credited * rate), whole_won(room * rate)
    return PensionEstimate(
        credited=credited,
        room=room,
        pension_room=min(rule.pension_limit - pension_credited, room),
        refund=refund,
        extra_refund=extra_refund,
    )


def _paid_by_holder(db: Session, start: date, end: date) -> dict[uuid.UUID | None, dict[str, Decimal]]:
    """비활성 상품도 센다 — 자산에서 내렸어도 올해 넣은 돈은 공제 대상이다."""
    rows = (
        db.query(SavingsProduct.owner_user_id, SavingsProduct.pension_type, func.sum(Transaction.amount))
        .join(Transaction, Transaction.savings_product_id == SavingsProduct.id)
        .filter(SavingsProduct.pension_type.isnot(None), Transaction.transaction_date.between(start, end))
        .group_by(SavingsProduct.owner_user_id, SavingsProduct.pension_type)
        .all()
    )
    paid: dict[uuid.UUID | None, dict[str, Decimal]] = defaultdict(lambda: {"pension": _ZERO, "irp": _ZERO})
    for holder_id, pension_type, amount in rows:
        paid[holder_id][pension_type] = amount
    return paid


def build(db: Session, year: int, today: date) -> dict:
    """`year` 귀속 점검(1월 1일~오늘, 지난해면 연말까지). 기준 미등록 해면 estimate가 None이다."""
    start, year_end = year_bounds(year)
    rule = PENSION_CREDIT_RULES.get(year)
    paid = _paid_by_holder(db, start, min(year_end, today))
    people = []
    for profile in card_deduction_service.list_profiles(db):
        amounts = paid[profile["user_id"]]
        people.append(
            {
                "user_id": profile["user_id"],
                "display_name": profile["display_name"],
                "pension_paid": amounts["pension"],
                "irp_paid": amounts["irp"],
                "estimate": (
                    estimate(rule, profile["salary"], amounts["pension"], amounts["irp"]) if rule is not None else None
                ),
            }
        )
    return {
        "year": year,
        "rule_registered": rule is not None,
        "can_still_pay": today <= year_end,
        "has_products": db.query(SavingsProduct.id).filter(SavingsProduct.pension_type.isnot(None)).first() is not None,
        "people": people,
        "unassigned": sum(paid[None].values(), _ZERO),
    }
