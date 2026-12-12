"""예적금 만기 — 만기까지 남은 날과 만기에 받을 금액 추정.

추정은 단리·일반과세(15.4%) 기준이다. 비과세·우대금리·복리는 상품마다 달라 다루지 않고 화면에 "추정"으로 적는다.
앞으로 넣을 돈은 저축 계획의 원본(savings_product_plan_service)을 그대로 쓴다. 계산(`estimate`)은 순수 함수다."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.savings_product import SavingsProduct
from app.services import request_cache, savings_product_plan_service, savings_product_service
from app.utils.dates import month_bounds, months_between, shift_month, year_month_str
from app.utils.money import whole_won

INTEREST_TAX_RATE = Decimal("0.154")  # 이자소득세 14% + 지방소득세 1.4%

_ZERO = Decimal("0")


@dataclass(frozen=True)
class MaturityEstimate:
    principal: Decimal
    interest: Decimal
    interest_after_tax: Decimal
    total_after_tax: Decimal


def estimate(kind: str, principal: Decimal, annual_rate_pct: Decimal, term_months: int) -> MaturityEstimate:
    """`principal`은 만기까지 넣은 원금 전부. 예금(`lump`)은 전액이 전 기간, 적금(`installment`)은 매달 고르게 넣어 첫 달
    몫은 전 기간, 마지막 달 몫은 한 달만 이자가 붙는다 → 평균 (n+1)/2개월."""
    months = Decimal(term_months) if kind == "lump" else Decimal(term_months + 1) / 2
    interest = whole_won(principal * annual_rate_pct / 100 * months / 12)
    after_tax = interest - whole_won(interest * INTEREST_TAX_RATE)
    return MaturityEstimate(principal, interest, after_tax, principal + after_tax)


def _remaining_deposits(db: Session, product: SavingsProduct, today: date) -> Decimal:
    """이번 달부터 만기 전달까지 더 넣을 계획액. 이번 달은 이미 넣은 만큼 뺀다(잔액에 들어 있다)."""
    total = _ZERO
    month = month_bounds(today)[0]
    last = month_bounds(product.maturity_date)[0]
    paid = savings_product_plan_service.actuals_for_month(db, year_month_str(today)).get(product.id, _ZERO)
    while month < last:
        planned = savings_product_plan_service.planned_by_product_for_month(db, year_month_str(month), [product])
        total += max(planned[product.id] - paid, _ZERO)
        paid = _ZERO
        month = shift_month(month, 1)
    return total


def _estimate_for(db: Session, product: SavingsProduct, today: date) -> MaturityEstimate | None:
    """가입일·이율·종류 중 하나라도 없으면 None — 만기일만 넣은 상품은 남은 날만 보여준다."""
    if product.opened_on is None or product.interest_rate is None or product.deposit_kind is None:
        return None
    term_months = months_between(product.opened_on, product.maturity_date)
    if term_months < 1:
        return None
    principal = product.current_balance
    if product.deposit_kind == "installment" and product.maturity_date > today:
        principal += _remaining_deposits(db, product, today)
    return estimate(product.deposit_kind, principal, product.interest_rate, term_months)


@request_cache.scoped
def list_maturities(db: Session, today: date) -> list[dict]:
    """만기일이 있는 활성 저축 상품, 만기 빠른 순."""
    products = [
        p
        for p in savings_product_service.list_products(db)
        if p.product_type == "savings" and p.maturity_date is not None
    ]
    result = []
    for product in sorted(products, key=lambda p: (p.maturity_date, p.id)):
        result.append(
            {
                "product_id": product.id,
                "name": product.name,
                "maturity_date": product.maturity_date,
                "days_left": (product.maturity_date - today).days,
                "estimate": _estimate_for(db, product, today),
            }
        )
    return result
