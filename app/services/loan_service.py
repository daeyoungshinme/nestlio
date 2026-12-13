import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.constants.sort_order import DEFAULT_SORT_ORDER
from app.models.loan import Loan
from app.services import user_service


def list_loans(db: Session, active_only: bool = True) -> list[Loan]:
    query = db.query(Loan)
    if active_only:
        query = query.filter(Loan.is_active.is_(True))
    return query.order_by(Loan.sort_order, Loan.name).all()


def create_loan(
    db: Session,
    name: str,
    balance: Decimal,
    monthly_payment: Decimal,
    origination_year_month: str | None,
    term_months: int | None,
    interest_rate: Decimal | None,
    repayment_method: str | None,
    owner_user_id: uuid.UUID | None = None,
    grace_months: int | None = None,
    is_jeonse: bool = False,
) -> Loan:
    user_service.validate_owner(db, owner_user_id)
    loan = Loan(
        name=name,
        balance=balance,
        monthly_payment=monthly_payment,
        origination_year_month=origination_year_month,
        term_months=term_months,
        grace_months=grace_months,
        interest_rate=interest_rate,
        repayment_method=repayment_method,
        is_jeonse=is_jeonse,
        sort_order=DEFAULT_SORT_ORDER,
        owner_user_id=owner_user_id,
    )
    db.add(loan)
    db.commit()
    db.refresh(loan)
    return loan


def update_loan(
    db: Session,
    loan_id: int,
    name: str,
    balance: Decimal | None,
    monthly_payment: Decimal,
    origination_year_month: str | None,
    term_months: int | None,
    interest_rate: Decimal | None,
    repayment_method: str | None,
    owner_user_id: uuid.UUID | None = None,
    grace_months: int | None = None,
    is_jeonse: bool = False,
) -> Loan | None:
    """`balance=None`이면 잔액은 그대로 — 수정 폼을 연 사이 상환 거래(loan_repayment_service)가 줄인 값을 지킨다."""
    loan = db.get(Loan, loan_id)
    if loan is None:
        return None
    user_service.validate_owner(db, owner_user_id, current=loan.owner_user_id)
    loan.name = name
    if balance is not None:
        loan.balance = balance
    loan.monthly_payment = monthly_payment
    loan.origination_year_month = origination_year_month
    loan.term_months = term_months
    loan.grace_months = grace_months
    loan.interest_rate = interest_rate
    loan.repayment_method = repayment_method
    loan.is_jeonse = is_jeonse
    loan.owner_user_id = owner_user_id
    db.commit()
    db.refresh(loan)
    return loan


def deactivate_loan(db: Session, loan_id: int) -> bool:
    """대상이 있으면 비활성화하고 True, 없으면 False (라우터가 404로 변환)."""
    loan = db.get(Loan, loan_id)
    if loan is None:
        return False
    loan.is_active = False
    db.commit()
    return True
