from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_bearer_token, get_current_user
from app.models.user import User
from app.schemas.account import (
    AccountCreateIn,
    AccountGrowlioImportIn,
    AccountOut,
    AccountSyncAllOut,
    AccountUpdateIn,
    AccountWithBalanceOut,
    BalanceCheckIn,
    BalanceCheckOut,
)
from app.schemas.common import DbIntPath
from app.schemas.savings_product import GrowlioAccountOut
from app.services import account_service
from app.utils.dates import now_kst, today_kst

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountWithBalanceOut])
def list_accounts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return account_service.list_with_balances(db, today_kst())


@router.get("/growlio-accounts", response_model=list[GrowlioAccountOut])
def list_growlio_accounts(bearer_token: str = Depends(get_bearer_token), _: User = Depends(get_current_user)):
    """계좌 가져오기 대상 선택을 위해 growlio 은행 계좌 목록을 프록시로 조회한다.

    GrowlioNotConfiguredError(501)/GrowlioRequestError(502)는 앱 전역 handler가 처리한다
    (app/exception_handlers.py 전역 핸들러).
    """
    return account_service.list_growlio_bank_accounts(bearer_token)


@router.get("/balance-check", response_model=list[BalanceCheckOut])
def list_balance_checks(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """활성 계좌의 오늘 잔액과 마지막으로 맞춘 시각."""
    return account_service.list_balance_checks(db, today_kst())


@router.post("/balance-check", response_model=list[BalanceCheckOut])
def reconcile_balances(
    payload: BalanceCheckIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    """적은 계좌의 잔액을 오늘 실제 잔액에 맞춘다."""
    now = now_kst()
    account_service.reconcile_balances(db, {i.account_id: i.actual_balance for i in payload.items}, now=now)
    return account_service.list_balance_checks(db, now.date())


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return account_service.create_account(
        db, payload.name, payload.account_type, payload.initial_balance, payload.owner_user_id, payload.role
    )


@router.post("/growlio-import", response_model=list[AccountOut])
def import_growlio_accounts(
    payload: AccountGrowlioImportIn,
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    current_user: User = Depends(get_current_user),
):
    """선택한 growlio 은행 계좌들을 각각 새 계좌로 일괄 가져온다 ('전체 선택' 가져오기)."""
    return account_service.import_from_growlio(db, payload.growlio_account_ids, bearer_token, current_user.id)


@router.put("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: DbIntPath,
    payload: AccountUpdateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    account = account_service.update_account(
        db,
        account_id,
        payload.name,
        payload.account_type,
        payload.current_balance,
        payload.owner_user_id,
        role=payload.role if "role" in payload.model_fields_set else ...,
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="계좌를 찾을 수 없습니다.")
    return account


@router.post("/{account_id}/sync", response_model=AccountOut)
def sync_account(
    account_id: DbIntPath,
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    _: User = Depends(get_current_user),
):
    account = account_service.sync_account(db, account_id, bearer_token, now=now_kst())
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="계좌를 찾을 수 없습니다.")
    return account


@router.post("/sync-all", response_model=AccountSyncAllOut)
def sync_all_accounts(
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    _: User = Depends(get_current_user),
):
    synced_count, failed = account_service.sync_all_accounts(db, bearer_token, now=now_kst())
    return AccountSyncAllOut(synced_count=synced_count, failed=failed)


@router.post("/{account_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def deactivate(account_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not account_service.deactivate_account(db, account_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="계좌를 찾을 수 없습니다.")
