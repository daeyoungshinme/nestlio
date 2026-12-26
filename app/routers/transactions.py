import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_bearer_token, get_current_user
from app.models.transaction import TRANSACTION_SOURCES
from app.models.user import User
from app.schemas.common import (
    CategoryAmountOut,
    CategoryType,
    DbIntPath,
    OptionalDbIntForm,
    OptionalDbIntQuery,
    OptionalKrwAmountQuery,
)
from app.schemas.transaction import (
    BulkDeleteIn,
    BulkDeleteResultOut,
    BulkEditIn,
    BulkEditOut,
    CategorySuggestionOut,
    ConfirmAmountIn,
    DeletedTransactionOut,
    DuplicateDismissIn,
    DuplicateListOut,
    DuplicatePairOut,
    ImportResultOut,
    MemoSuggestionOut,
    RefundCreateIn,
    SplitIn,
    TransactionCreateIn,
    TransactionListOut,
    TransactionOut,
    TransactionRestoreOut,
    TransactionUpdateIn,
    UpcomingRecurringOut,
)
from app.services import (
    big_expense_service,
    notification_inbox_service,
    notification_service,
    transaction_bulk_edit_service,
    transaction_duplicate_service,
    transaction_import_inference,
    transaction_import_service,
    transaction_refund_service,
    transaction_report_service,
    transaction_service,
    transaction_split_service,
    transaction_trash_service,
)
from app.utils.dates import now_kst, today_kst

router = APIRouter(prefix="/transactions", tags=["transactions"])
# 검색어는 거래 내역·카테고리명 LIKE 검색에만 쓴다 — 무제한이면 긴 문자열이 그대로 쿼리에 실린다.
SEARCH_QUERY_MAX_LENGTH = 100


@router.get("", response_model=TransactionListOut)
def list_transactions(
    date_from: date | None = None,
    date_to: date | None = None,
    category_id: OptionalDbIntQuery = None,
    type: Literal["income", "expense"] | None = None,
    user_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=SEARCH_QUERY_MAX_LENGTH),
    owner: uuid.UUID | Literal["shared"] | None = Query(
        default=None, description='실제로 쓴 사람(owner_user_id) — 사용자 id 또는 "shared"(공통)'
    ),
    account_id: OptionalDbIntQuery = None,
    card_id: OptionalDbIntQuery = None,
    min_amount: OptionalKrwAmountQuery = None,
    max_amount: OptionalKrwAmountQuery = None,
    source: Literal[TRANSACTION_SOURCES] | None = None,
    savings: bool | None = Query(default=None, description="true면 저축·투자 거래만, false면 저축·투자를 뺀다"),
    category_type: CategoryType | None = None,
    tag_id: OptionalDbIntQuery = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """기간 미지정이면 이번 달. 검색어(q)만 주면 전체 기간에서 최근 500건까지(`truncated`). 검색어는 메모·카테고리
    이름·태그 이름에 걸리고, 금액처럼 적으면("35,000원"·"3만5천") 금액이 같은 거래도 찾는다."""
    return transaction_service.list_with_totals(
        db,
        today_kst(),
        date_from,
        date_to,
        category_id=category_id,
        type_=type,
        user_id=user_id,
        q=q,
        owner=owner,
        account_id=account_id,
        card_id=card_id,
        min_amount=min_amount,
        max_amount=max_amount,
        source=source,
        savings=savings,
        category_type=category_type,
        tag_id=tag_id,
    )


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    background_tasks: BackgroundTasks,
    payload: TransactionCreateIn,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    tx = transaction_service.create_transaction(
        db,
        user_id=current_user.id,
        category_id=payload.category_id,
        type_=payload.type,
        amount=payload.amount,
        transaction_date=payload.transaction_date,
        description=payload.description,
        payment_method=payload.payment_method,
        account_id=payload.account_id,
        savings_product_id=payload.savings_product_id,
        card_id=payload.card_id,
        expense_project_item_id=payload.expense_project_item_id,
        loan_id=payload.loan_id,
        owner_user_id=payload.owner_user_id,
        bearer_token=bearer_token,
        tags=payload.tags,
        foreign_currency=payload.foreign_currency,
        foreign_amount=payload.foreign_amount,
    )
    notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    notification_inbox_service.log_partner_saving_best_effort(db, current_user, tx)
    big_expense_service.check_best_effort(db, current_user, tx)
    if tx.growlio_sync_failed:
        response.headers["X-Growlio-Sync-Warning"] = "1"
    return tx


@router.get("/category-breakdown", response_model=list[CategoryAmountOut])
def category_breakdown(
    date_from: date | None = None,
    date_to: date | None = None,
    type: Literal["income", "expense"] = "expense",
    user_id: uuid.UUID | None = None,
    owner: uuid.UUID | Literal["shared"] | None = Query(
        default=None, description='실제로 쓴 사람(owner_user_id) 기준 — 사용자 id 또는 "shared"(공통). user_id(기록자)보다 우선'
    ),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    df, dt = transaction_service.period_or_this_month(date_from, date_to, today_kst())
    if owner is not None:
        return transaction_report_service.category_breakdown_by_owner(db, df, dt, type, owner)
    return transaction_report_service.category_breakdown(db, df, dt, type, user_id)


@router.get("/category-suggestion", response_model=CategorySuggestionOut | None)
def category_suggestion(
    type: Literal["income", "expense"],
    memo: str = Query(max_length=255),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """메모로 고를 만한 카테고리 하나(없으면 null) — 폼은 제안 칩으로만 보여주고 자동 선택하지 않는다."""
    found = transaction_import_inference.suggest_category(db, type, memo, today=today_kst())
    if found is None:
        return None
    category, source = found
    return CategorySuggestionOut(category_id=category.id, category_name=category.name, source=source)


@router.get("/memo-suggestions", response_model=list[MemoSuggestionOut])
def memo_suggestions(
    type: Literal["income", "expense"],
    q: str = Query(min_length=1, max_length=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """메모 칸에 적는 중인 글자가 들어간 예전 메모(최대 5개) — 폼이 칩으로 보여주고, 고르면 메모(카테고리가 비었으면
    카테고리도)를 채운다."""
    return transaction_service.memo_suggestions(db, type, q, today_kst())


@router.get("/recent-items", response_model=list[TransactionOut])
def recent_items(
    type: Literal["income", "expense"],
    is_savings: bool = False,
    limit: int = Query(default=8, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return transaction_service.frequent_unique_transactions(db, type, today_kst(), is_savings, limit)


@router.get("/export.csv")
def export_csv(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """기간(비우면 이번 달)의 거래 전체를 CSV로 — 화면(설정 › 거래 데이터)은 기간만 고른다."""
    df, dt = transaction_service.period_or_this_month(date_from, date_to, today_kst())
    items = transaction_service.list_transactions(db, df, dt)
    csv_text = transaction_import_service.export_csv(items)
    return Response(
        content=csv_text.encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="transactions_{df}_{dt}.csv"'},
    )


@router.post("/import", response_model=ImportResultOut)
def import_csv(
    file: UploadFile = File(...),
    # 메모로도 카테고리를 못 정한 행을 넣을 카테고리(비우면 그 행은 건너뜀)
    fallback_category_id: OptionalDbIntForm = None,
    # 묶음 칸이 비었거나 못 찾은 지출을 넣을 지출 묶음 항목(비우면 묶지 않음)
    project_item_id: OptionalDbIntForm = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # async def가 아니라 def — 가져오기 전체가 동기 DB 작업이라 이벤트 루프를 막지 않게 스레드풀에서 돈다.
    # 상한+1바이트까지만 읽는다(크기 초과 판정과 인코딩 판별은 decode_upload).
    raw = file.file.read(settings.max_upload_bytes + 1)
    text = transaction_import_service.decode_upload(raw)
    return transaction_import_service.import_csv(db, text, current_user.id, fallback_category_id, project_item_id)


@router.post("/bulk-delete", response_model=BulkDeleteResultOut)
def bulk_delete_transactions(
    payload: BulkDeleteIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    # 일괄 삭제는 CSV 가져오기 되돌리기 전용 — 되돌리기 스냅샷은 남기지 않는다(같은 파일을 다시 올리면 돌아온다).
    # 지운 거래에 연결된 환불은 함께 지우되 스냅샷을 남긴다(`refunds_deleted`).
    result = transaction_service.bulk_delete_transactions(
        db, payload.ids, bearer_token=bearer_token, caller_id=current_user.id, keep_snapshots=False
    )
    return result._asdict()


@router.post("/bulk-edit", response_model=BulkEditOut)
def bulk_edit_transactions(payload: BulkEditIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """고른 거래들의 카테고리·쓴 사람·결제를 바꾼다 — 하나라도 못 바꾸면 아무것도 안 바뀐다. 연결된 환불은 원 거래를 따라간다."""
    return {"updated": transaction_bulk_edit_service.bulk_edit(db, payload.transaction_ids, payload.changes())}


@router.get("/estimated", response_model=list[TransactionOut])
def list_estimated(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """예상 금액으로 자동 기록돼 실제 금액을 확인할 거래."""
    return transaction_service.list_estimated(db)


@router.get("/duplicates", response_model=DuplicateListOut)
def list_duplicates(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """최근 1년에서 두 번 적은 것 같은 거래 쌍."""
    pairs, total = transaction_duplicate_service.find_pairs(db, today=today_kst())
    return {"pairs": pairs, "total": total}


@router.post("/duplicates/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_duplicate(payload: DuplicateDismissIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """"둘 다 맞아요" — 이 쌍을 다시 묻지 않는다."""
    transaction_duplicate_service.dismiss(db, payload.first_id, payload.second_id)


@router.get("/deleted", response_model=list[DeletedTransactionOut])
def list_deleted_transactions(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """최근 30일 안에 지운 거래 — 되돌리기 목록."""
    return [
        transaction_trash_service.deleted_out(row) for row in transaction_trash_service.list_deleted(db, now=now_kst())
    ]


@router.post("/deleted/{tx_id}/restore", response_model=TransactionRestoreOut)
def restore_deleted_transaction(
    tx_id: DbIntPath,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    result = transaction_trash_service.restore_deleted(
        db, tx_id, bearer_token=bearer_token, caller_id=current_user.id, now=now_kst()
    )
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="되돌릴 수 있는 삭제 내역이 없습니다.")
    tx, warnings = result
    # 되살린 지출도 새로 적은 지출처럼 그 달 예산·용돈 기준을 다시 본다(best-effort, 지출만).
    notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    if tx.growlio_sync_failed:
        response.headers["X-Growlio-Sync-Warning"] = "1"
    return {"transaction": tx, "warnings": warnings}


@router.get("/{tx_id}", response_model=TransactionOut)
def get_transaction(tx_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """거래 하나 — 알림함 "물어보기"(가계부 `?ask=`)가 그 거래의 질문 창을 열 때 쓴다."""
    tx = transaction_service.get_transaction(db, tx_id)
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
    return tx


@router.get("/{tx_id}/duplicate", response_model=DuplicatePairOut | None)
def transaction_duplicate(tx_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """이 거래와 두 번 적은 것 같은 쌍 하나(없으면 null) — 거래를 추가한 직후 화면이 묻는다."""
    return transaction_duplicate_service.find_for(db, tx_id, today=today_kst())


@router.get("/{tx_id}/upcoming-recurring", response_model=UpcomingRecurringOut | None)
def transaction_upcoming_recurring(
    tx_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    """이 거래와 같은 돈 같은 반복거래의 다음 회차(없으면 null) — 저장 직후 화면이 그 회차를 건너뛸지 묻는다."""
    recurring = transaction_duplicate_service.find_upcoming_recurring(db, tx_id)
    if recurring is None:
        return None
    return {
        "recurring_id": recurring.id,
        "name": recurring.name,
        "due_date": recurring.next_due_date,
        "post_date": recurring.next_post_date,
    }


@router.post("/{tx_id}/refund", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_refund(
    tx_id: DbIntPath,
    payload: RefundCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """지출의 환불·취소 기록 — 카테고리·계좌·카드 등은 원 거래를 따른다."""
    refund = transaction_refund_service.create_refund(
        db,
        tx_id,
        user_id=current_user.id,
        amount=payload.amount,
        transaction_date=payload.transaction_date,
        description=payload.description,
    )
    if refund is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
    return refund


@router.post("/{tx_id}/confirm-amount", response_model=TransactionOut)
def confirm_amount(
    background_tasks: BackgroundTasks,
    tx_id: DbIntPath,
    payload: ConfirmAmountIn,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    """예상 금액으로 적힌 거래의 실제 금액을 적는다."""
    tx = transaction_service.confirm_amount(
        db, tx_id, payload.amount, bearer_token=bearer_token, caller_id=current_user.id
    )
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
    notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    if tx.growlio_sync_failed:
        response.headers["X-Growlio-Sync-Warning"] = "1"
    return tx


@router.post("/{tx_id}/split", response_model=list[TransactionOut], status_code=status.HTTP_201_CREATED)
def split_transaction(
    background_tasks: BackgroundTasks,
    tx_id: DbIntPath,
    payload: SplitIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """지출 하나를 카테고리별로 나눈다 — 줄어든 원 거래와 새로 생긴 조각들."""
    rows = transaction_split_service.split(
        db,
        tx_id,
        expected_amount=payload.original_amount,
        parts=[transaction_split_service.SplitPart(**part.model_dump()) for part in payload.parts],
    )
    if rows is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
    for piece in rows[1:]:  # 원 거래의 카테고리는 줄었을 뿐이다
        notification_service.alert_budget_after_transaction_save(db, piece, background_tasks)
    return rows


@router.put("/{tx_id}", response_model=TransactionOut)
def update_transaction(
    background_tasks: BackgroundTasks,
    tx_id: DbIntPath,
    payload: TransactionUpdateIn,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    # 칸을 모르는 옛 화면(배포 때 열려 있던 탭)의 저장이 묶음 연결·태그를 지우지 않게, 보낸 경우에만 넘긴다.
    optional_fields = {
        key: getattr(payload, key)
        for key in ("expense_project_item_id", "loan_id")
        if key in payload.model_fields_set
    }
    if payload.tags is not None:
        optional_fields["tags"] = payload.tags
    # 외화는 짝이라 하나라도 보냈으면 둘 다 넘긴다(스키마가 짝을 검사한다)
    if payload.model_fields_set & {"foreign_currency", "foreign_amount"}:
        optional_fields["foreign_currency"] = payload.foreign_currency
        optional_fields["foreign_amount"] = payload.foreign_amount
    tx = transaction_service.update_transaction(
        db,
        tx_id,
        bearer_token=bearer_token,
        caller_id=current_user.id,
        amount=payload.amount,
        type=payload.type,
        category_id=payload.category_id,
        transaction_date=payload.transaction_date,
        description=payload.description,
        payment_method=payload.payment_method,
        account_id=payload.account_id,
        savings_product_id=payload.savings_product_id,
        card_id=payload.card_id,
        owner_user_id=payload.owner_user_id,
        **optional_fields,
    )
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
    # 금액을 올리거나 다른 카테고리로 옮기는 수정도 임계치를 넘길 수 있다 — 생성과 같은 즉시 알림.
    notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    if tx.growlio_sync_failed:
        response.headers["X-Growlio-Sync-Warning"] = "1"
    return tx


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    tx_id: DbIntPath,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    bearer_token: str = Depends(get_bearer_token),
):
    deleted = transaction_service.delete_transaction(db, tx_id, bearer_token=bearer_token, caller_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="거래 내역을 찾을 수 없습니다.")
