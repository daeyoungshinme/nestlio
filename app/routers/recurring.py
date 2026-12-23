from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_bearer_token, get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.recurring import (
    RecurringAmountSuggestionOut,
    RecurringCandidateOut,
    RecurringCreateIn,
    RecurringListOut,
    RecurringOut,
    RecurringRecordIn,
    RecurringSkipIn,
    RecurringUpdateIn,
)
from app.schemas.transaction import TransactionOut
from app.services import (
    notification_inbox_service,
    notification_service,
    recurring_candidate_service,
    recurring_service,
)
from app.utils.dates import today_kst

# 자동 생성은 app/scheduler/jobs.py의 daily_due_date_check가 recurring_service를 직접
# 호출해서 처리한다. 규칙 등록/수정/비활성화는 가계부 페이지의 "반복 거래 관리"
# (frontend/src/components/transactions/RecurringManageSheet.tsx)가 이 라우터를 호출한다.
router = APIRouter(prefix="/recurring", tags=["recurring"])


@router.get("", response_model=RecurringListOut)
def list_recurring(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return {
        "items": recurring_service.list_recurring(db, active_only=not include_inactive),
        "upcoming": recurring_service.upcoming(db, within_days=14, today=today_kst()),
    }


@router.get("/amount-suggestions", response_model=list[RecurringAmountSuggestionOut])
def amount_suggestions(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """금액이 매번 다른 반복거래 중 최근 실제 금액 평균이 예상 금액과 다른 것 — 반복 내역 관리가 "예상 금액으로" 버튼을 띄운다."""
    return recurring_service.amount_suggestions(db)


@router.get("/candidates", response_model=list[RecurringCandidateOut])
def candidates(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """매달 손으로 적고 있는데 반복거래로 등록하지 않은 것 — 반복 내역 관리가 채워진 등록 폼을 연다."""
    return recurring_candidate_service.list_candidates(db, today_kst())


@router.post("", response_model=RecurringOut, status_code=status.HTTP_201_CREATED)
def create_recurring(
    payload: RecurringCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return recurring_service.create_recurring(
        db,
        name=payload.name,
        category_id=payload.category_id,
        amount=payload.amount,
        amount_varies=payload.amount_varies,
        frequency=payload.frequency,
        start_date=payload.start_date,
        created_by=current_user.id,
        end_date=payload.end_date,
        reminder_days_before=payload.reminder_days_before,
        type_=payload.type,
        days_of_month=payload.days_of_month,
        savings_product_id=payload.savings_product_id,
        loan_id=payload.loan_id,
        account_id=payload.account_id,
        card_id=payload.card_id,
        owner_user_id=payload.owner_user_id,
        payment_method=payload.payment_method,
        tags=payload.tags,
        holiday_rule=payload.holiday_rule,
        first_due_from=None if payload.backfill else today_kst(),
    )


@router.put("/{recurring_id}", response_model=RecurringOut)
def update_recurring(
    recurring_id: DbIntPath,
    payload: RecurringUpdateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    fields = payload.model_dump(exclude_unset=True)
    recurring = recurring_service.update_recurring(db, recurring_id, today=today_kst(), **fields)
    if recurring is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")
    return recurring


@router.post("/{recurring_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def deactivate(recurring_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not recurring_service.deactivate_recurring(db, recurring_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")


@router.post("/{recurring_id}/reactivate", response_model=RecurringOut)
def reactivate(recurring_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    recurring = recurring_service.reactivate_recurring(db, recurring_id, today=today_kst())
    if recurring is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")
    return recurring


@router.post("/{recurring_id}/skip-next", response_model=RecurringOut)
def skip_next(
    recurring_id: DbIntPath,
    payload: RecurringSkipIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """다음 회차 하나를 거래 없이 건너뛴다(이번 달 통신비를 다른 방법으로 냈을 때 등). 마지막 회차였으면 꺼진다."""
    recurring = recurring_service.skip_next(db, recurring_id, payload.due_date)
    if recurring is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")
    return recurring


@router.post("/{recurring_id}/unskip", response_model=RecurringOut)
def unskip(
    recurring_id: DbIntPath,
    payload: RecurringSkipIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """마지막으로 건너뛴 회차를 되살린다. 그 뒤 다음 회차가 기록됐거나 일정이 바뀌었으면 409."""
    recurring = recurring_service.unskip(db, recurring_id, payload.due_date)
    if recurring is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")
    return recurring


@router.post("/{recurring_id}/record", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def record_early(
    recurring_id: DbIntPath,
    payload: RecurringRecordIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    """다음 회차를 예정일 전에 낸 날짜·금액으로 적는다 — 예정일에는 또 적지 않는다."""
    tx = recurring_service.record_early(
        db,
        recurring_id,
        payload.due_date,
        user_id=current_user.id,
        amount=payload.amount,
        transaction_date=payload.transaction_date,
        today=today_kst(),
        bearer_token=bearer_token,
    )
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고정지출을 찾을 수 없습니다.")
    notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    notification_inbox_service.log_partner_saving_best_effort(db, current_user, tx)
    return tx
