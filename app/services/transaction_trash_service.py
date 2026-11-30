"""지운 거래 되돌리기(휴지통) — 삭제 스냅샷·목록·복원·정리.

단건 삭제(`transaction_service.delete_transaction`)가 삭제와 같은 커밋으로 `DeletedTransaction`(id = 거래 id, 컬럼 값
JSON 스냅샷)을 남기고(`stage_snapshot`), 30일(`DELETED_RETENTION_DAYS`) 안에는 같은 id로 되살린다(`restore_deleted`).
`transaction_service` → 이 모듈 단방향 — 여기서 `transaction_service`를 import하지 않는다(순환)."""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.deleted_transaction import DeletedTransaction
from app.models.recurring_expense import RecurringExpense
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import growlio_push_service, savings_product_service

# 지운 거래는 이 기간 동안 되돌릴 수 있다(스냅샷은 daily-due-date-check가 지운다 — purge_deleted).
DELETED_RETENTION_DAYS = 30
DELETED_LIST_LIMIT = 100


class TransactionNotRestorableError(ConflictError):
    pass


def snapshot_of(tx: Transaction) -> dict:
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


def stage_snapshot(db: Session, tx: Transaction, deleted_by_id: uuid.UUID | None) -> None:
    """삭제와 같은 커밋으로 스냅샷을 세션에 올린다(커밋은 호출자). 같은 id의 옛 스냅샷이 남아 있으면(되돌린 뒤 다시
    지움 — 보통은 되돌릴 때 지워져 없다) 덮어쓴다."""
    existing = db.get(DeletedTransaction, tx.id)
    if existing is not None:
        db.delete(existing)
        db.flush()
    db.add(DeletedTransaction(id=tx.id, snapshot=snapshot_of(tx), deleted_by_id=deleted_by_id))


def list_deleted(db: Session, *, now: datetime, limit: int = DELETED_LIST_LIMIT) -> list[DeletedTransaction]:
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
    없어졌거나 비활성인 계좌·저축상품·카드는 비우고 경고로 알린다. 저축상품 연결은 생성 때와 같은 규칙(저축 카테고리
    지출에만 — `transaction_service.validate_savings_link`)을 다시 보고, 그 사이 카테고리가 저축이 아니게 바뀌었으면
    연결만 비운다(상품 잔액에 다시 더하지 않는다). 카테고리가 없어졌거나 구분이 어긋나면 409.
    스냅샷이 없으면(보관 기간이 지났거나 이미 되돌림) None → 404. 예산·용돈 알림은 라우터가 생성과 같이 부른다."""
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
    if savings_product_id is not None and (s["type"] != "expense" or not category.is_savings):
        warnings.append("카테고리가 더 이상 저축 카테고리가 아니라 저축상품 연결을 비워 두고 되돌렸어요.")
        savings_product_id = None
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
    growlio_push_service.send_staged_for(db, tx, pushes, bearer_token, caller_id=caller_id)
    return tx, warnings
