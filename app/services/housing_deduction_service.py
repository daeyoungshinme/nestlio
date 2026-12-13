"""청약저축·전세대출 소득공제 점검 — 올해 넣은 청약저축과 갚은 전세대출 원리금으로 소득에서 빼 줄 금액을 추정한다.

청약저축은 표시한 상품(`SavingsProduct.is_housing_subscription`)에, 전세대출은 표시한 대출(`Loan.is_jeonse`)에 연결된 거래의
합이고, 사람은 쓴 사람이 아니라 **명의자** 기준이다(연금 세액공제와 같다). 무주택·세대주 요건은 앱이 알 수 없어 계산에
넣지 않고 화면이 조건을 알린다. 계산(`estimate`)은 순수 함수다."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants.housing_deduction import HOUSING_DEDUCTION_RULES, HousingDeductionRule
from app.models.loan import Loan
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import card_deduction_service
from app.utils.dates import year_bounds
from app.utils.money import whole_won

_ZERO = Decimal("0")


@dataclass(frozen=True)
class HousingEstimate:
    subscription_eligible: bool | None  # 총급여가 청약저축 기준 이하인지. 총급여를 모르면 None(되는 것으로 보고 계산)
    deduction: Decimal  # 소득에서 빼 주는 금액(돌려받는 세금이 아니다)
    limit: Decimal
    subscription_room: Decimal  # 공제가 늘어나는 청약저축 추가 납입액
    extra_deduction: Decimal  # 그만큼 더 넣으면 늘어나는 공제액


def estimate(
    rule: HousingDeductionRule, salary: Decimal, subscription: Decimal, jeonse: Decimal
) -> HousingEstimate:
    eligible = salary <= rule.subscription_salary_limit if salary > 0 else None
    paid_limit = _ZERO if eligible is False else rule.subscription_paid_limit
    credited = min(max(subscription, _ZERO), paid_limit)
    deduction = min(whole_won((credited + max(jeonse, _ZERO)) * rule.rate), rule.total_limit)
    left = rule.total_limit - deduction
    room = min(paid_limit - credited, (left / rule.rate).to_integral_value(ROUND_CEILING))
    return HousingEstimate(
        subscription_eligible=eligible,
        deduction=deduction,
        limit=rule.total_limit,
        subscription_room=room,
        extra_deduction=min(whole_won(room * rule.rate), left),
    )


def _paid_by_holder(db: Session, model, link, flag, start: date, end: date) -> dict[uuid.UUID | None, Decimal]:
    """비활성 상품·대출도 센다 — 자산에서 내렸어도 올해 넣거나 갚은 돈은 공제 대상이다."""
    rows = (
        db.query(model.owner_user_id, func.sum(Transaction.amount))
        .join(Transaction, link == model.id)
        .filter(flag.is_(True), Transaction.transaction_date.between(start, end))
        .group_by(model.owner_user_id)
        .all()
    )
    return dict(tuple(row) for row in rows)


def build(db: Session, year: int, today: date) -> dict:
    """`year` 귀속 점검(1월 1일~오늘, 지난해면 연말까지). 기준 미등록 해면 estimate가 None이다."""
    start, year_end = year_bounds(year)
    end = min(year_end, today)
    rule = HOUSING_DEDUCTION_RULES.get(year)
    subscription = _paid_by_holder(
        db, SavingsProduct, Transaction.savings_product_id, SavingsProduct.is_housing_subscription, start, end
    )
    jeonse = _paid_by_holder(db, Loan, Transaction.loan_id, Loan.is_jeonse, start, end)
    people = []
    for profile in card_deduction_service.list_profiles(db):
        paid = subscription.get(profile["user_id"], _ZERO)
        repaid = jeonse.get(profile["user_id"], _ZERO)
        people.append(
            {
                "user_id": profile["user_id"],
                "display_name": profile["display_name"],
                "subscription_paid": paid,
                "jeonse_repaid": repaid,
                "estimate": estimate(rule, profile["salary"], paid, repaid) if rule is not None else None,
            }
        )
    return {
        "year": year,
        "rule_registered": rule is not None,
        "can_still_pay": today <= year_end,
        "has_subscription": db.query(SavingsProduct.id).filter(SavingsProduct.is_housing_subscription.is_(True)).first()
        is not None,
        "has_jeonse": db.query(Loan.id).filter(Loan.is_jeonse.is_(True)).first() is not None,
        "people": people,
        "unassigned": subscription.get(None, _ZERO) + jeonse.get(None, _ZERO),
    }
