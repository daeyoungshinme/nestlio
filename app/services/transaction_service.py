import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.constants.payment_methods import PAYMENT_METHOD_BY_CARD_TYPE
from app.errors import ConflictError, InvalidInputError
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.deleted_transaction import DeletedTransaction
from app.models.growlio_push_queue import GrowlioPushQueue
from app.models.recurring_expense import RecurringExpense
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.models.user import User
from app.services import card_service, growlio_push_service, savings_product_service, transaction_report_service
from app.utils.dates import month_bounds

# 검색(q)만 주고 기간을 안 주면 "전체 기간" 합계를 낸다 — 하한을 이 앱에 거래가 있을 리 없는
# 먼 과거로 잡아 사실상 무한 하한처럼 쓴다.
_ALL_TIME_START = date(2000, 1, 1)
# 검색 모드(기간 미지정)의 목록엔 미래 날짜 거래도 포함되므로 합계도 상한을 두지 않는다.
_ALL_TIME_END = date(9999, 12, 31)


class InvalidSavingsLinkError(InvalidInputError):
    pass


class InvalidCategoryKindError(InvalidInputError):
    pass


def validate_category_kind(db: Session, category_id: int, type_: str) -> None:
    """거래·반복거래의 유형은 카테고리 구분과 같아야 한다. 어긋나면 수입이 지출 집계의 카테고리로 잡힌다."""
    category = db.get(Category, category_id)
    if category is None:
        raise InvalidCategoryKindError("카테고리를 찾을 수 없습니다.")
    if category.kind != type_:
        label = "수입" if type_ == "income" else "지출"
        raise InvalidCategoryKindError(f"{label} 내역에는 {label} 카테고리만 쓸 수 있습니다.")


class InvalidTransactionReferenceError(InvalidInputError):
    pass


def validate_savings_link(db: Session, category_id: int, type_: str, savings_product_id: int | None) -> None:
    """저축상품은 저축 카테고리 지출에만 연결한다 — 거래와 반복거래(recurring_service)가 공유한다."""
    if savings_product_id is None:
        return
    if type_ != "expense":
        raise InvalidSavingsLinkError("저축상품은 지출 내역에만 연결할 수 있습니다.")
    category = db.get(Category, category_id)
    if category is None or not category.is_savings:
        raise InvalidSavingsLinkError("저축상품은 저축 전용 카테고리에서만 연결할 수 있습니다.")


def _validate_references(
    db: Session,
    account_id: int | None,
    savings_product_id: int | None,
    owner_user_id: uuid.UUID | None,
    *,
    new_account: bool = True,
    new_product: bool = True,
) -> None:
    """없는 id를 거른다(Postgres는 FK 위반으로 500을 낸다). **새로 지정하는** 계좌·저축상품은 활성이어야 한다 —
    비활성 항목은 잔액·순자산 집계에서 빠져 그 돈이 사라진다. 지난 거래를 고칠 때 그대로 돌아오는 값(`new_*=False`)과
    제거된 소유자는 통과시킨다."""
    if account_id is not None:
        account = db.get(Account, account_id)
        if account is None or (new_account and not account.is_active):
            raise InvalidTransactionReferenceError("계좌를 찾을 수 없습니다.")
    if savings_product_id is not None:
        product = db.get(SavingsProduct, savings_product_id)
        if product is None or (new_product and not product.is_active):
            raise InvalidTransactionReferenceError("저축상품을 찾을 수 없습니다.")
    if owner_user_id is not None and db.get(User, owner_user_id) is None:
        raise InvalidTransactionReferenceError("소유자를 찾을 수 없습니다.")


def _apply_card(db: Session, card_id: int) -> tuple[int | None, str]:
    """새로 지정한 결제카드 → 거래에 저장할 (account_id, payment_method). 클라이언트가 보낸 계좌·결제수단보다
    우선한다 — 가계부 화면·CSV 가져오기 어디서 넣든 카드의 결제계좌로 잔액이 빠지게."""
    card = card_service.get_active_card(db, card_id)
    return card.payment_account_id, PAYMENT_METHOD_BY_CARD_TYPE[card.card_type]


def _send_staged_pushes(
    db: Session,
    tx: Transaction,
    rows: list[GrowlioPushQueue | None],
    bearer_token: str | None,
    caller_id: uuid.UUID | None = None,
) -> None:
    """커밋 뒤에 호출 — 거래와 같은 커밋으로 남긴 growlio 큐 행(`growlio_push_service.stage`)을 바로 보내 본다.

    growlio가 잠들어있거나 응답하지 않아도 가계부 저장 자체는 이미 끝난 뒤이므로 절대 raise하지 않는다 — 보내지
    못한 동작은 큐에 남아 다음 화면 로드 때 재전송되고, 이번 응답에는 tx의 비영속 플래그
    `Transaction.growlio_sync_failed`(모델에 선언된 클래스 속성, DB 컬럼 아님)를 True로 세팅해 라우터가 응답 헤더로
    알린다(TransactionOut 스키마 변경 없이 소비). 토큰이 없으면(예약 작업 등) 큐에만 남긴다. 배우자 소유 상품의 행은
    호출자 토큰으로 보내지 않는다(`caller_id`, growlio_push_service.send_staged).
    """
    for row in rows:
        if row is None:
            continue
        if not growlio_push_service.send_staged(db, row, bearer_token, caller_id=caller_id) and bearer_token:
            tx.growlio_sync_failed = True


def create_transaction(
    db: Session,
    *,
    user_id: uuid.UUID,
    category_id: int,
    type_: str,
    amount: Decimal,
    transaction_date: date,
    description: str | None = None,
    payment_method: str | None = None,
    recurring_expense_id: int | None = None,
    account_id: int | None = None,
    savings_product_id: int | None = None,
    card_id: int | None = None,
    owner_user_id: uuid.UUID | None = None,
    bearer_token: str | None = None,
    source: str = "manual",
) -> Transaction:
    validate_category_kind(db, category_id, type_)
    validate_savings_link(db, category_id, type_, savings_product_id)
    _validate_references(db, account_id, savings_product_id, owner_user_id)
    if card_id is not None:
        account_id, payment_method = _apply_card(db, card_id)
    tx = Transaction(
        user_id=user_id,
        category_id=category_id,
        type=type_,
        amount=amount,
        transaction_date=transaction_date,
        description=description,
        payment_method=payment_method,
        recurring_expense_id=recurring_expense_id,
        account_id=account_id,
        savings_product_id=savings_product_id,
        card_id=card_id,
        owner_user_id=owner_user_id,
        source=source,
    )
    db.add(tx)
    # 거래 저장·저축상품 잔액 조정·growlio 큐 행은 한 커밋으로 묶는다 — 따로 커밋하면 뒤쪽이 실패했을 때
    # 거래만 남고 current_balance가 어긋나거나 growlio 반영이 빠진다. 실제 전송은 되돌릴 수 없는 외부 호출이라 커밋 뒤에.
    pushes = []
    if savings_product_id is not None:
        db.flush()  # 큐 행에 transaction_id를 남기려면 id가 필요하다
        savings_product_service.adjust_balance(db, savings_product_id, amount)
        pushes.append(
            growlio_push_service.stage(db, savings_product_id, "DEPOSIT", amount, transaction_date, transaction_id=tx.id)
        )
    db.commit()
    db.refresh(tx)
    _send_staged_pushes(db, tx, pushes, bearer_token, caller_id=user_id)
    return tx


def _lock_transactions(db: Session, tx_ids: list[int]) -> None:
    """수정·삭제할 거래 행을 읽기 전에 잠근다(Postgres, SQLite는 무시). 두 사람이 같은 저축 거래를 동시에 고치면
    둘 다 옛 금액을 빼고 새 금액을 더해 상품 잔액이 틀어지고 growlio에도 같은 입출금이 두 번 간다. id만 잠그는
    이유: Transaction의 lazy="joined" 관계가 outer join이라 엔티티째 FOR UPDATE를 걸면 Postgres가 거부한다."""
    if tx_ids:
        db.execute(select(Transaction.id).where(Transaction.id.in_(tx_ids)).with_for_update())


def update_transaction(
    db: Session, tx_id: int, bearer_token: str | None = None, caller_id: uuid.UUID | None = None, **fields
) -> Transaction | None:
    _lock_transactions(db, [tx_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        return None
    new_type = fields.get("type", tx.type)
    new_category_id = fields.get("category_id", tx.category_id)
    new_savings_product_id = fields.get("savings_product_id", tx.savings_product_id)
    validate_category_kind(db, new_category_id, new_type)
    validate_savings_link(db, new_category_id, new_type, new_savings_product_id)
    new_account_id = fields.get("account_id", tx.account_id)
    _validate_references(
        db,
        new_account_id,
        new_savings_product_id,
        fields.get("owner_user_id", tx.owner_user_id),
        new_account=new_account_id != tx.account_id,
        new_product=new_savings_product_id != tx.savings_product_id,
    )
    new_card_id = fields.get("card_id", tx.card_id)
    if new_card_id is not None and new_card_id != tx.card_id:
        fields["account_id"], fields["payment_method"] = _apply_card(db, new_card_id)
    elif new_card_id is not None:
        # 카드가 그대로면 저장된 계좌·결제수단을 유지한다 — 그 뒤 카드의 결제계좌를 바꿨어도 지난 거래는
        # 실제로 나간 계좌에 남아야 하고, 비활성화한 카드의 거래도 메모 등은 고칠 수 있어야 한다.
        fields["account_id"], fields["payment_method"] = tx.account_id, tx.payment_method

    old_amount = tx.amount
    old_savings_product_id = tx.savings_product_id
    old_transaction_date = tx.transaction_date
    for key, value in fields.items():
        setattr(tx, key, value)

    # 라우터는 수정 폼의 모든 필드를 보내므로, 메모만 고쳐도 아래 -old/+new 잔액조정과 growlio
    # 출금+입금 한 쌍이 나간다(growlio 원장에 의미 없는 내역이 쌓이고, 반쪽 실패 시 잔액이 어긋남).
    # 저축 연동에 영향을 주는 값이 그대로면 건너뛴다.
    savings_changed = (tx.savings_product_id, tx.amount, tx.transaction_date) != (
        old_savings_product_id,
        old_amount,
        old_transaction_date,
    )
    # 잔액 조정·growlio 큐 행도 거래 수정과 같은 커밋에 넣는다(create_transaction 주석 참고).
    pushes = []
    if savings_changed:
        if old_savings_product_id is not None:
            savings_product_service.adjust_balance(db, old_savings_product_id, -old_amount)
            pushes.append(
                growlio_push_service.stage(
                    db, old_savings_product_id, "WITHDRAWAL", old_amount, old_transaction_date, transaction_id=tx.id
                )
            )
        if new_savings_product_id is not None:
            savings_product_service.adjust_balance(db, new_savings_product_id, tx.amount)
            pushes.append(
                growlio_push_service.stage(
                    db, new_savings_product_id, "DEPOSIT", tx.amount, tx.transaction_date, transaction_id=tx.id
                )
            )
    db.commit()
    db.refresh(tx)
    _send_staged_pushes(db, tx, pushes, bearer_token, caller_id)
    return tx


# 지운 거래는 이 기간 동안 되돌릴 수 있다(스냅샷은 daily-due-date-check가 지운다 — purge_deleted).
DELETED_RETENTION_DAYS = 30


class TransactionNotRestorableError(ConflictError):
    pass


def _snapshot_of(tx: Transaction) -> dict:
    def iso(value: date | datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    def uid(value: uuid.UUID | None) -> str | None:
        return str(value) if value is not None else None

    return {
        "user_id": str(tx.user_id),
        "owner_user_id": uid(tx.owner_user_id),
        "category_id": tx.category_id,
        "category_name": tx.category.name if tx.category is not None else None,
        "type": tx.type,
        "amount": str(tx.amount),
        "transaction_date": iso(tx.transaction_date),
        "description": tx.description,
        "payment_method": tx.payment_method,
        "recurring_expense_id": tx.recurring_expense_id,
        "account_id": tx.account_id,
        "savings_product_id": tx.savings_product_id,
        "card_id": tx.card_id,
        "source": tx.source,
        "created_at": iso(tx.created_at),
    }


def _keep_snapshot(db: Session, tx: Transaction, deleted_by_id: uuid.UUID | None) -> None:
    """삭제와 같은 커밋으로 스냅샷을 남긴다. 같은 id의 옛 스냅샷이 남아 있으면(되돌린 뒤 다시 지움) 덮어쓴다."""
    existing = db.get(DeletedTransaction, tx.id)
    if existing is not None:
        db.delete(existing)
        db.flush()
    db.add(DeletedTransaction(id=tx.id, snapshot=_snapshot_of(tx), deleted_by_id=deleted_by_id))


def _stage_delete(db: Session, tx: Transaction, deleted_by_id: uuid.UUID | None = None) -> GrowlioPushQueue | None:
    """커밋하지 않고 삭제·저축잔액 롤백·growlio 출금 큐 행·되돌리기 스냅샷만 세션에 올린다. 큐 행은 삭제와 같은
    커밋으로 남고 전송은 커밋 뒤에 한다 — 먼저 보내고 삭제가 실패하면 growlio만 빠진다. 큐 행은 거래와 FK로 묶이지
    않아 거래가 지워져도 남는다."""
    _keep_snapshot(db, tx, deleted_by_id)
    row = None
    if tx.savings_product_id is not None:
        savings_product_service.adjust_balance(db, tx.savings_product_id, -tx.amount)
        row = growlio_push_service.stage(
            db, tx.savings_product_id, "WITHDRAWAL", tx.amount, tx.transaction_date, transaction_id=tx.id
        )
    db.delete(tx)
    return row


def delete_transaction(
    db: Session, tx_id: int, bearer_token: str | None = None, caller_id: uuid.UUID | None = None
) -> bool:
    _lock_transactions(db, [tx_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        return False
    pushes = [_stage_delete(db, tx, caller_id)]
    db.commit()
    _send_staged_pushes(db, tx, pushes, bearer_token, caller_id)
    return True


def bulk_delete_transactions(
    db: Session, tx_ids: list[int], bearer_token: str | None = None, caller_id: uuid.UUID | None = None
) -> tuple[int, list[int]]:
    """가져오기 되돌리기 등에서 여러 건을 한 번에 지울 때 쓴다. 단건 삭제와 같은 저축잔액 롤백·growlio 큐 행을
    전부 세션에 올린 뒤 **한 번에 커밋**한다 — 중간에 DB 오류가 나면 아무것도 지워지지 않는다(행마다
    커밋하던 시절엔 앞쪽 일부만 지워진 채 남았다). 존재하지 않는 id만 실패 목록으로 돌려주고 나머지는
    지운다(그 경우의 부분 성공은 의도된 동작). growlio 출금은 커밋 후 best-effort로 보내고, 한 건이라도 실패하면
    나머지는 큐에 남긴다."""
    unique_ids = list(dict.fromkeys(tx_ids))
    _lock_transactions(db, unique_ids)
    found = {tx.id: tx for tx in db.query(Transaction).filter(Transaction.id.in_(unique_ids))} if unique_ids else {}
    deleted = [found[tx_id] for tx_id in unique_ids if tx_id in found]
    try:
        pushes = [(tx, _stage_delete(db, tx, caller_id)) for tx in deleted]
        db.commit()
    except Exception:
        db.rollback()
        raise
    # growlio가 응답하지 않으면 행마다 타임아웃을 기다리지 않게 첫 실패 뒤로는 보내지 않고 큐에 맡긴다 —
    # 남은 행은 다음 화면 로드 때 flush_pending이 보낸다.
    gave_up = False
    for tx, row in pushes:
        if row is None:
            continue
        if gave_up:
            tx.growlio_sync_failed = bool(bearer_token)
            continue
        _send_staged_pushes(db, tx, [row], bearer_token, caller_id)
        gave_up = tx.growlio_sync_failed
    return len(deleted), [tx_id for tx_id in unique_ids if tx_id not in found]


def list_deleted(db: Session, *, now: datetime, limit: int = 100) -> list[DeletedTransaction]:
    """되돌릴 수 있는(보관 기간 안) 지운 거래 — 최근에 지운 순."""
    cutoff = now - timedelta(days=DELETED_RETENTION_DAYS)
    return list(
        db.scalars(
            select(DeletedTransaction)
            .where(DeletedTransaction.deleted_at >= cutoff)
            .order_by(DeletedTransaction.deleted_at.desc(), DeletedTransaction.id.desc())
            .limit(limit)
        )
    )


def deleted_out(row: DeletedTransaction) -> dict:
    s = row.snapshot
    return {
        "id": row.id,
        "deleted_at": row.deleted_at,
        "deleted_by_name": row.deleted_by.display_name if row.deleted_by is not None else None,
        "transaction_date": s["transaction_date"],
        "type": s["type"],
        "amount": s["amount"],
        "description": s.get("description"),
        "category_name": s.get("category_name"),
    }


def purge_deleted(db: Session, *, now: datetime) -> int:
    """보관 기간이 지난 스냅샷을 지운다(멱등)."""
    cutoff = now - timedelta(days=DELETED_RETENTION_DAYS)
    count = db.query(DeletedTransaction).filter(DeletedTransaction.deleted_at < cutoff).delete(synchronize_session=False)
    db.commit()
    return count


def _restorable_ref(db: Session, model, ref_id: int | None, label: str, warnings: list[str]) -> int | None:
    """스냅샷의 참조가 그 사이 없어졌거나 비활성이면 비우고 경고를 남긴다 — 비활성 계좌·상품에 되살리면 그 돈이
    잔액·순자산 집계에서 빠진다(새로 지정할 때 활성 검사와 같은 기준)."""
    if ref_id is None:
        return None
    item = db.get(model, ref_id)
    if item is None or not getattr(item, "is_active", True):
        warnings.append(f"{label}이(가) 더 이상 없어서 비워 두고 되돌렸어요.")
        return None
    return ref_id


def restore_deleted(
    db: Session, tx_id: int, *, bearer_token: str | None = None, caller_id: uuid.UUID | None = None
) -> tuple[Transaction, list[str]] | None:
    """지운 거래를 같은 id로 다시 만든다 — 저축상품 잔액·growlio 입금 큐도 생성과 같은 커밋으로 다시 반영한다.
    없어졌거나 비활성인 계좌·저축상품·카드는 비우고 경고로 알린다. 카테고리가 없어졌으면 409.
    스냅샷이 없으면(보관 기간이 지났거나 이미 되돌림) None → 404."""
    snap_row = db.execute(
        select(DeletedTransaction).where(DeletedTransaction.id == tx_id).with_for_update()
    ).scalar_one_or_none()
    if snap_row is None:
        return None
    s = snap_row.snapshot
    category = db.get(Category, s["category_id"])
    if category is None or category.kind != s["type"]:
        raise TransactionNotRestorableError("카테고리가 없어져서 되돌릴 수 없습니다.")
    warnings: list[str] = []
    account_id = _restorable_ref(db, Account, s.get("account_id"), "계좌", warnings)
    savings_product_id = _restorable_ref(db, SavingsProduct, s.get("savings_product_id"), "저축상품", warnings)
    card_id = _restorable_ref(db, Card, s.get("card_id"), "결제카드", warnings)
    recurring_expense_id = s.get("recurring_expense_id")
    if recurring_expense_id is not None and db.get(RecurringExpense, recurring_expense_id) is None:
        recurring_expense_id = None
    owner = s.get("owner_user_id")
    amount = Decimal(s["amount"])
    transaction_date = date.fromisoformat(s["transaction_date"])
    tx = Transaction(
        id=tx_id,
        user_id=uuid.UUID(s["user_id"]),
        owner_user_id=uuid.UUID(owner) if owner else None,
        category_id=category.id,
        type=s["type"],
        amount=amount,
        transaction_date=transaction_date,
        description=s.get("description"),
        payment_method=s.get("payment_method"),
        recurring_expense_id=recurring_expense_id,
        account_id=account_id,
        savings_product_id=savings_product_id,
        card_id=card_id,
        source=s.get("source") or "manual",  # 이 칸이 생기기 전 스냅샷은 손 입력으로
    )
    if s.get("created_at"):
        tx.created_at = datetime.fromisoformat(s["created_at"])
    db.add(tx)
    db.delete(snap_row)
    pushes = []
    if savings_product_id is not None:
        db.flush()
        savings_product_service.adjust_balance(db, savings_product_id, amount)
        pushes.append(
            growlio_push_service.stage(db, savings_product_id, "DEPOSIT", amount, transaction_date, transaction_id=tx.id)
        )
    db.commit()
    db.refresh(tx)
    _send_staged_pushes(db, tx, pushes, bearer_token, caller_id=caller_id)
    return tx, warnings


def period_or_this_month(date_from: date | None, date_to: date | None, today: date) -> tuple[date, date]:
    """조회 기간 기본값 — 지정하지 않은 쪽은 이번 달 경계로 채운다."""
    default_from, default_to = month_bounds(today)
    return date_from or default_from, date_to or default_to


def list_with_totals(
    db: Session,
    today: date,
    date_from: date | None = None,
    date_to: date | None = None,
    category_id: int | None = None,
    type_: str | None = None,
    user_id: uuid.UUID | None = None,
    q: str | None = None,
) -> dict:
    """가계부 목록(TransactionListOut). 기간 미지정이면 이번 달, 단 검색어(q)가 있으면 기간 제한 없이 전체에서
    찾는다 — 그때 합계도 같은 범위(전체 기간)로 낸다."""
    if q:
        df, dt = date_from, date_to
    else:
        df, dt = period_or_this_month(date_from, date_to, today)
    items = list_transactions(db, df, dt, category_id, type_, user_id, q=q)
    totals = transaction_report_service.period_totals(
        db, df or _ALL_TIME_START, dt or _ALL_TIME_END, category_id=category_id, type_=type_, user_id=user_id, q=q
    )
    return {"items": items, "totals": totals}


def list_transactions(
    db: Session,
    date_from: date | None = None,
    date_to: date | None = None,
    category_id: int | None = None,
    type_: str | None = None,
    user_id: uuid.UUID | None = None,
    q: str | None = None,
) -> list[Transaction]:
    query = db.query(Transaction)
    if date_from is not None:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to is not None:
        query = query.filter(Transaction.transaction_date <= date_to)
    if category_id is not None:
        query = query.filter(Transaction.category_id == category_id)
    if type_ is not None:
        query = query.filter(Transaction.type == type_)
    if user_id is not None:
        query = query.filter(Transaction.user_id == user_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.join(Category, Transaction.category_id == Category.id).filter(
            or_(Transaction.description.ilike(like), Category.name.ilike(like))
        )
    return query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()


def frequent_unique_transactions(
    db: Session,
    type_: str,
    today: date,
    is_savings: bool = False,
    limit: int = 8,
    since_days: int = 90,
    scan_limit: int = 300,
) -> list[Transaction]:
    """Transactions grouped by (category, description, amount, account, savings product) within
    the last `since_days` days, ranked by how many times that exact combo was registered (ties
    broken by most recent). Used to let the user one-tap re-register a frequently repeated entry."""
    cutoff = today - timedelta(days=since_days)
    rows = (
        db.query(Transaction)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            Category.is_savings.is_(is_savings),
            Transaction.transaction_date >= cutoff,
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(scan_limit)
        .all()
    )
    groups: dict[tuple, dict] = {}
    for tx in rows:
        key = (tx.category_id, tx.description, tx.amount, tx.account_id, tx.savings_product_id, tx.card_id)
        group = groups.setdefault(key, {"count": 0, "tx": tx})
        group["count"] += 1
    ranked = sorted(
        groups.values(),
        key=lambda g: (-g["count"], -g["tx"].transaction_date.toordinal(), -g["tx"].id),
    )
    return [g["tx"] for g in ranked[:limit]]
