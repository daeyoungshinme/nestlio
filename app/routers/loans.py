from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath, OptionalKrwAmountQuery
from app.schemas.loan import LoanCreateIn, LoanLinkPastIn, LoanLinkPastOut, LoanOut, LoanProjectionOut, LoanUpdateIn
from app.services import loan_projection_service, loan_repayment_service, loan_service
from app.utils.dates import today_kst

router = APIRouter(prefix="/loans", tags=["loans"])


@router.get("", response_model=list[LoanOut])
def list_loans(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return loan_service.list_loans(db)


@router.post("", response_model=LoanOut, status_code=status.HTTP_201_CREATED)
def create_loan(payload: LoanCreateIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return loan_service.create_loan(
        db,
        payload.name,
        payload.balance,
        payload.monthly_payment,
        payload.origination_year_month,
        payload.term_months,
        payload.interest_rate,
        payload.repayment_method,
        payload.owner_user_id,
        payload.grace_months,
        payload.is_jeonse,
    )


@router.get("/{loan_id}/projection", response_model=LoanProjectionOut)
def get_projection(
    loan_id: DbIntPath,
    extra_monthly: OptionalKrwAmountQuery = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    projection = loan_projection_service.get_projection(db, loan_id, today_kst(), extra_monthly or Decimal("0"))
    if projection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="대출을 찾을 수 없습니다.")
    return projection


@router.post("/{loan_id}/link-past", response_model=LoanLinkPastOut)
def link_past_repayments(
    loan_id: DbIntPath, payload: LoanLinkPastIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    """지난 상환 거래를 대출에 연결만 한다 — 잔액은 바뀌지 않는다."""
    return {"updated": loan_repayment_service.link_past(db, loan_id, payload.transaction_ids)}


@router.put("/{loan_id}", response_model=LoanOut)
def update_loan(
    loan_id: DbIntPath, payload: LoanUpdateIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    loan = loan_service.update_loan(
        db,
        loan_id,
        payload.name,
        payload.balance,
        payload.monthly_payment,
        payload.origination_year_month,
        payload.term_months,
        payload.interest_rate,
        payload.repayment_method,
        payload.owner_user_id,
        payload.grace_months,
        payload.is_jeonse,
    )
    if loan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="대출을 찾을 수 없습니다.")
    return loan


@router.post("/{loan_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_loan(loan_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not loan_service.deactivate_loan(db, loan_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="대출을 찾을 수 없습니다.")
