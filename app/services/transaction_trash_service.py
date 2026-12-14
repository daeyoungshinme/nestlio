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
from app.models.expense_project import ExpenseProjectItem
from app.models.loan import Loan
from app.models.recurring_expense import RecurringExpense
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import (
    growlio_push_service,
    loan_repayment_service,
    savings_product_service,
    tag_service,
    transaction_refund_service,
)
from app.services.transaction_validation import lock_transactions, project_item_allowed, savings_link_allowed
from app.utils.dates import now_kst

# 지운 거래는 이 기간 동안 되돌릴 수 있다(스냅샷은 daily-due-date-check가 지운다 — purge_deleted).
DELETED_RETENTION_DAYS = 30
DELETED_LIST_LIMIT = 100


class TransactionNotRestorableError(ConflictError):
    pass


# 스냅샷에 담지 않는 칸 — id는 스냅샷 행의 id 자체이고, updated_at은 되돌린 시각으로 새로 찍힌다.
_SNAPSHOT_SKIP = frozenset({"id", "updated_at"})


def _snapshot_columns():
    """스냅샷 대상 칸 — `Transaction` 테이블의 모든 칸(손으로 적은 목록이면 새 칸이 스냅샷에서 빠져 되돌릴 때
    기본값으로 바뀐다)."""
    return [c for c in Transaction.__table__.columns if c.key not in _SNAPSHOT_SKIP]


def _to_json(value):
    if value is None:
        return None
    if isinstance(value, date | datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    return value


def _from_json(column, raw):
    if raw is None:
        return None
    python_type = column.type.python_type
    if python_type is datetime:
        return datetime.fromisoformat(raw)
    if python_type is date:
        return date.fromisoformat(raw)
    if python_type is uuid.UUID:
        return uuid.UUID(raw)
    if python_type is Decimal:
        return Decimal(raw)
    return raw


def snapshot_of(db: Session, tx: Transaction) -> dict:
    """거래 칸 값(JSON으로 바꾼 값) + 목록 표시용 `category_name` + 연결된 환불 id `refund_ids`(지우면 FK가 환불의
    연결을 비우므로, 되살릴 때 다시 잇는다 — `_relink_refunds`) + 태그 이름 `tag_names`(연결 표는 거래와 함께
    지워지므로 이름으로 남겨 되살릴 때 다시 붙인다 — 그 사이 지운 태그는 다시 만든다)."""
    snap = {c.key: _to_json(getattr(tx, c.key)) for c in _snapshot_columns()}
    snap["category_name"] = tx.category.name if tx.category is not None else None
    snap["tag_names"] = [tag.name for tag in tx.tags]
    snap["refund_ids"] = list(
        db.scalars(select(Transaction.id).where(Transaction.refund_of_id == tx.id).order_by(Transaction.id))
    )
    return snap


def _lock_snapshot_stmt(tx_id: int, cutoff: datetime):
    """복원할 스냅샷 행 잠금 — **id만** 고른다. `DeletedTransaction.deleted_by`가 `lazy="joined"`(nullable FK)라
    엔티티째 FOR UPDATE를 걸면 OUTER JOIN에 잠금이 붙어 Postgres가 거부한다(`transaction_validation.lock_transactions`와
    같은 이유). SQLite 테스트는 FOR UPDATE를 무시하므로 conftest의 가드(`_guard_for_update_outer_join`)가 잡는다.
    보관 기간(`cutoff`)이 지난 스냅샷은 고르지 않는다 — 목록(`list_deleted`)엔 없는데 정리 잡이 실패해 남은 행을
    API로 되살리지 못하게."""
    return (
        select(DeletedTransaction.id)
        .where(DeletedTransaction.id == tx_id, DeletedTransaction.deleted_at >= cutoff)
        .with_for_update()
    )


def stage_snapshot(db: Session, tx: Transaction, deleted_by_id: uuid.UUID | None) -> None:
    """삭제와 같은 커밋으로 스냅샷을 세션에 올린다(커밋은 호출자). 같은 id의 옛 스냅샷이 남아 있으면(되돌린 뒤 다시
    지움 — 보통은 되돌릴 때 지워져 없다) 덮어쓴다."""
    existing = db.get(DeletedTransaction, tx.id)
    if existing is not None:
        db.delete(existing)
        db.flush()
    db.add(DeletedTransaction(id=tx.id, snapshot=snapshot_of(db, tx), deleted_by_id=deleted_by_id))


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


def _related_snapshot_ids(s: dict) -> set[int]:
    """되살리면서 고칠 수 있는 다른 스냅샷 — 원 거래(`refund_of_id`)와 환불(`refund_ids`)."""
    related = set(s.get("refund_ids") or [])
    if s.get("refund_of_id") is not None:
        related.add(s["refund_of_id"])
    return related


def _lock_snapshots(db: Session, ids: set[int]) -> None:
    """스냅샷 행 여러 개를 id 순으로 잠근다(id만 — `_lock_snapshot_stmt`와 같은 이유). 원 거래와 환불을 동시에
    되살리면 서로 자기 스냅샷을 먼저 잡고 상대 스냅샷을 고치러 가 교착되므로, 되살리기 전에 관련 스냅샷을 한꺼번에
    잠근다."""
    if ids:
        db.execute(
            select(DeletedTransaction.id)
            .where(DeletedTransaction.id.in_(sorted(ids)))
            .order_by(DeletedTransaction.id)
            .with_for_update()
        ).all()


def _patch_deleted_snapshot(db: Session, tx_id: int, change) -> bool:
    """아직 휴지통에 있는 다른 거래의 스냅샷을 고친다(환불 연결 보존용). 없으면 False. 잠근 뒤 읽는다 — 환불 둘을
    동시에 되살리면 둘 다 같은 원 거래 스냅샷의 `refund_ids`를 고치므로, 잠그지 않으면 나중에 쓴 쪽이 앞의 것을
    지운다. JSON 칸이라 dict를 새로 만들어 문장 단위 UPDATE로 쓴다."""
    _lock_snapshots(db, {tx_id})
    row = db.get(DeletedTransaction, tx_id, populate_existing=True)
    if row is None:
        return False
    db.query(DeletedTransaction).filter(DeletedTransaction.id == tx_id).update(
        {DeletedTransaction.snapshot: change(dict(row.snapshot))}, synchronize_session=False
    )
    return True


def _with_refund_id(snap: dict, refund_id: int) -> dict:
    snap["refund_ids"] = sorted({*snap.get("refund_ids", []), refund_id})
    return snap


def _with_refund_of(snap: dict, original_id: int) -> dict:
    snap["refund_of_id"] = original_id
    return snap


def _restorable_refund_of(
    db: Session, tx_id: int, s: dict, category: Category, warnings: list[str]
) -> Transaction | None:
    """지운 환불을 되살릴 때 다시 이을 원 거래(잠근 뒤 돌려준다). 원 거래가 없어졌거나, 그 사이 바뀌어 더 이상 이을
    수 없으면(수입·저축으로 바뀜, 날짜가 환불 뒤로 감) 연결 없이 되살리고 경고한다 — 원 거래를 되살릴 때
    `_relink_refunds`와 같은 기준. 이을 때 그 사이 다른 환불을 적어 원 금액을 넘게 되면 409. 잇지 못한 환불의 카테고리가
    저축으로 바뀌었어도 409 — 되살리면 쓴 돈이 실제보다 줄어든다."""
    amount = Decimal(s["amount"])
    if amount >= 0 or s["type"] != "expense":
        return None
    refund_of_id = s.get("refund_of_id")
    if refund_of_id is not None:
        lock_transactions(db, [refund_of_id])
        original = db.get(Transaction, refund_of_id)
        if original is None:
            if _patch_deleted_snapshot(db, refund_of_id, lambda snap: _with_refund_id(snap, tx_id)):
                # 원 거래도 지운 거래 목록에 있다 — 그것을 되살리면 이 환불을 다시 잇는다(`_relink_refunds`).
                warnings.append("원래 지출도 지워져 있어요. 그 지출을 되돌리면 이 환불이 다시 이어져요.")
            else:
                warnings.append("원래 지출이 없어져서 연결 없이 환불만 되돌렸어요.")
        elif not transaction_refund_service.accepts_refunds(original, original.category) or (
            date.fromisoformat(s["transaction_date"]) < original.transaction_date
        ):
            warnings.append("원래 지출이 바뀌어서 이 환불은 원래 지출과 다시 잇지 못했어요.")
        else:
            transaction_refund_service.ensure_within_original(db, original, -amount)
            return original
    if category.is_savings:
        raise TransactionNotRestorableError("카테고리가 저축으로 바뀌어서 환불을 되돌릴 수 없습니다.")
    return None


def _relink_refunds(
    db: Session, original: Transaction, category: Category, s: dict, warnings: list[str]
) -> None:
    """되살린 원 거래에 지울 때 달려 있던 환불을 다시 잇는다 — 안 이으면 환불 합이 0으로 보여 같은 지출을 또 환불할
    수 있다. 연결이 비어 있는 환불만 작은 금액부터 원 금액 안에서 잇는다(넘치는 것은 경고). 원 거래가 더 이상 환불을
    받을 수 없는 지출(저축 등)이면 잇지 않고 경고한다. 이은 환불의 따라가는 칸은 원 거래를 되살리며 비운 칸(비활성
    계좌·카드 등)을 같이 따라간다. 그 사이 지운 환불은 아직 휴지통에 있으면 그 스냅샷을 원 거래에 이어 두어, 나중에
    되살릴 때 한도를 보고 다시 잇게 한다(`_restorable_refund_of`)."""
    refund_ids = s["refund_ids"]
    lock_transactions(db, refund_ids)
    live = {
        r.id: r
        for r in db.query(Transaction).filter(Transaction.id.in_(refund_ids)).populate_existing().all()
    }
    linkable = transaction_refund_service.accepts_refunds(original, category)
    if linkable:
        for refund_id in refund_ids:
            if refund_id not in live:
                _patch_deleted_snapshot(db, refund_id, lambda snap: _with_refund_of(snap, original.id))
    refunds = sorted(
        (r for r in live.values() if r.refund_of_id is None and transaction_refund_service.is_refund(r)),
        key=lambda r: (-r.amount, r.id),
    )
    if not refunds:
        return
    available = original.amount if linkable else Decimal("0")
    skipped = 0
    for refund in refunds:
        # 연결이 빈 사이 환불 날짜를 원 거래보다 앞으로 고쳤을 수 있다 — 이으면 환불이 쓰기 전 날(달)의 지출을 줄인다
        # (`ensure_not_before_original`). 지운 환불을 되살릴 때(`_restorable_refund_of`)와 같은 기준.
        if -refund.amount <= available and refund.transaction_date >= original.transaction_date:
            refund.refund_of_id = original.id
            available += refund.amount
            for field in transaction_refund_service.FOLLOWED_FIELDS:
                was = _from_json(Transaction.__table__.columns[field], s.get(field))
                if getattr(refund, field) == was and getattr(original, field) != was:
                    setattr(refund, field, getattr(original, field))
        else:
            skipped += 1
    if skipped:
        warnings.append(f"환불 {skipped}건은 원래 지출과 다시 잇지 못했어요.")


def restore_deleted(
    db: Session,
    tx_id: int,
    *,
    bearer_token: str | None = None,
    caller_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> tuple[Transaction, list[str]] | None:
    """지운 거래를 같은 id로 다시 만든다 — 저축상품·대출 잔액·growlio 입금 큐도 생성과 같은 커밋으로 다시 반영한다.
    없어졌거나 비활성인 계좌·저축상품·카드는 비우고 경고로 알린다. 저축상품 연결은 생성 때와 같은 규칙(저축 카테고리
    지출에만 — `transaction_validation.savings_link_allowed`)을 다시 보고, 그 사이 카테고리가 저축이 아니게 바뀌었으면
    연결만 비운다(상품 잔액에 다시 더하지 않는다). 카테고리가 없어졌거나 구분이 어긋나면 409.
    스냅샷이 없으면(보관 기간이 지났거나 이미 되돌림) None → 404. 예산·용돈 알림은 라우터가 생성과 같이 부른다."""
    cutoff = (now or now_kst()) - timedelta(days=DELETED_RETENTION_DAYS)
    peek = db.get(DeletedTransaction, tx_id)
    if peek is not None:
        # 고칠 수 있는 상대 스냅샷까지 id 순으로 먼저 잠근다(교착 방지 — `_lock_snapshots`). 잠그기 전에 읽은 값이라
        # 그 사이 늘어난 상대는 `_patch_deleted_snapshot`이 따로 잠근다.
        _lock_snapshots(db, {tx_id, *_related_snapshot_ids(peek.snapshot)})
    if db.execute(_lock_snapshot_stmt(tx_id, cutoff)).scalar_one_or_none() is None:
        return None
    snap_row = db.get(DeletedTransaction, tx_id, populate_existing=True)
    s = snap_row.snapshot
    category = db.get(Category, s["category_id"])
    if category is None or category.kind != s["type"]:
        raise TransactionNotRestorableError("카테고리가 없어져서 되돌릴 수 없습니다.")
    warnings: list[str] = []
    original = _restorable_refund_of(db, tx_id, s, category, warnings)
    # 다시 잇는 환불은 따라가는 칸을 원 거래의 지금 값으로 — 환불을 만들 때처럼 활성 여부를 다시 보지 않는다.
    followed = (
        {field: getattr(original, field) for field in transaction_refund_service.FOLLOWED_FIELDS}
        if original is not None
        else {}
    )
    if original is not None:
        category = original.category
    account_id = followed["account_id"] if followed else _restorable_ref(db, Account, s.get("account_id"), "계좌", warnings)
    savings_product_id = _restorable_ref(db, SavingsProduct, s.get("savings_product_id"), "저축상품", warnings)
    if savings_product_id is not None and not savings_link_allowed(category, s["type"]):
        warnings.append("카테고리가 더 이상 저축 카테고리가 아니라 저축상품 연결을 비워 두고 되돌렸어요.")
        savings_product_id = None
    card_id = followed["card_id"] if followed else _restorable_ref(db, Card, s.get("card_id"), "결제카드", warnings)
    expense_project_item_id = s.get("expense_project_item_id")
    if followed:
        expense_project_item_id = followed["expense_project_item_id"]
    elif expense_project_item_id is not None:
        item = db.get(ExpenseProjectItem, expense_project_item_id)
        if item is None or not item.project.is_active or not project_item_allowed(category, s["type"]):
            warnings.append("지출 묶음에 더 이상 넣을 수 없어 묶음 없이 되돌렸어요.")
            expense_project_item_id = None
    loan_id = _restorable_ref(db, Loan, s.get("loan_id"), "대출", warnings)
    if loan_id is not None and not loan_repayment_service.link_allowed(category, s["type"]):
        warnings.append("카테고리가 바뀌어 대출 연결 없이 되돌렸어요.")
        loan_id = None
    recurring_expense_id = s.get("recurring_expense_id")
    if recurring_expense_id is not None and db.get(RecurringExpense, recurring_expense_id) is None:
        recurring_expense_id = None
    split_of_id = s.get("split_of_id")
    if split_of_id is not None and db.get(Transaction, split_of_id) is None:
        split_of_id = None
    columns = {c.key: c for c in _snapshot_columns()}
    # 빈 값이 NOT NULL 칸이면 넣지 않는다 — 모델 기본값(예: created_at=now_kst)이 채운다.
    values = {
        key: _from_json(columns[key], raw)
        for key, raw in s.items()
        if key in columns and (raw is not None or columns[key].nullable)
    }
    values.update(
        category_id=category.id,
        recurring_expense_id=recurring_expense_id,
        account_id=account_id,
        savings_product_id=savings_product_id,
        card_id=card_id,
        expense_project_item_id=expense_project_item_id,
        loan_id=loan_id,
        refund_of_id=original.id if original is not None else None,
        split_of_id=split_of_id,
        source=s.get("source") or "manual",  # 이 칸이 생기기 전 스냅샷은 손 입력으로
    )
    values.update(followed)
    if loan_id is None:
        values["loan_principal"] = None
    # 다시 잇는 환불은 원 거래의 지금 태그로(다른 따라가는 칸과 같다), 아니면 지울 때 이름으로 — 지운 태그는 다시 만든다.
    tx = Transaction(
        id=tx_id,
        tags=list(original.tags) if original is not None else tag_service.resolve_tags(db, s.get("tag_names") or []),
        **values,
    )
    amount, transaction_date = tx.amount, tx.transaction_date
    db.add(tx)
    db.delete(snap_row)
    if s.get("refund_ids"):
        db.flush()  # 환불이 FK로 가리키려면 원 거래 행이 있어야 한다
        _relink_refunds(db, tx, category, s, warnings)
    pushes = []
    if savings_product_id is not None:
        db.flush()
        savings_product_service.adjust_balance(db, savings_product_id, amount)
        pushes.append(
            growlio_push_service.stage(db, savings_product_id, "DEPOSIT", amount, transaction_date, transaction_id=tx.id)
        )
    if loan_id is not None:
        loan_repayment_service.reapply(db, tx)
    db.commit()
    db.refresh(tx)
    growlio_push_service.send_staged_for(db, tx, pushes, bearer_token, caller_id=caller_id)
    return tx, warnings
