"""지난 거래 여러 건에 태그 하나를 한꺼번에 붙이거나 뗀다(설정 › 태그의 "거래 골라 붙이기").

거래를 하나씩 열지 않고 지난 여행 지출에 `#제주여행`을 붙이는 용도다. 지출 묶음 일괄 묶기
(`expense_project_service.assign_transactions`)와 같은 규칙을 따른다 — 하나라도 못 바꾸면 아무것도 바꾸지 않고, 원 거래를
바꾸면 같은 태그이던 연결된 환불도 따라가며, 연결된 환불만 원 거래와 다른 태그로 바꾸는 것은 409.

`tag_service`는 거래·환불 서비스가 부르는 말단이라 잠금·환불 규칙이 필요한 이 흐름을 따로 둔다."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import InvalidInputError, NotFoundError
from app.models.tag import TAG_NAME_MAX, Tag
from app.models.transaction import Transaction
from app.services import tag_service, transaction_refund_service
from app.services.transaction_validation import lock_transactions


class TagAssignTransactionNotFoundError(NotFoundError):
    pass


class TooManyTagsError(InvalidInputError):
    pass


def _lock_with_refunds(db: Session, ids: list[int]) -> None:
    """거래와 따라갈 환불을 id 순으로 한 번에 잠근다. 조회와 잠금 사이에 새로 적힌 환불은 원 거래를 잠근 뒤 다시 찾아
    따로 잠근다(환불 기록은 원 거래부터 잠그므로 그 뒤로는 생기지 않는다) — `assign_transactions`와 같다."""
    refund_ids = list(db.scalars(select(Transaction.id).where(Transaction.refund_of_id.in_(ids))))
    lock_transactions(db, ids + refund_ids)
    late = [rid for rid in db.scalars(select(Transaction.id).where(Transaction.refund_of_id.in_(ids))) if rid not in refund_ids]
    if late:
        lock_transactions(db, late)


def assign_tag(db: Session, transaction_ids: list[int], name: str, *, attach: bool) -> tuple[int, Tag]:
    """`name` 태그를 거래들에 붙이거나(`attach`, 없는 태그면 만든다) 뗀다. 이미 그런 거래는 건너뛴다.
    (실제로 바뀐 거래 수, 태그)를 돌려준다 — 떼려는 태그가 없으면 404, 붙여서 태그가 상한을 넘는 거래가 있으면 400."""
    cleaned = tag_service.normalize_name(name)[:TAG_NAME_MAX].strip()
    if not cleaned:
        raise tag_service.InvalidTagNameError("태그 이름을 입력해 주세요.")
    unique_ids = list(dict.fromkeys(transaction_ids))
    _lock_with_refunds(db, unique_ids)
    transactions = db.query(Transaction).filter(Transaction.id.in_(unique_ids)).populate_existing().all()
    if len(transactions) != len(unique_ids):
        raise TagAssignTransactionNotFoundError("거래 중 일부를 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")

    if attach:
        [tag] = tag_service.resolve_tags(db, [cleaned])
    else:
        tag = db.scalars(select(Tag).where(Tag.name_key == cleaned.casefold())).first()
        if tag is None:
            raise tag_service.TagNotFoundError(f"'{cleaned}' 태그가 없어요.")

    chosen = {tx.id for tx in transactions}
    changes: list[tuple[Transaction, list[Tag], list[Tag]]] = []
    for tx in transactions:
        old = list(tx.tags)
        has = any(t.id == tag.id for t in old)
        if has == attach:
            continue
        new = [*old, tag] if attach else [t for t in old if t.id != tag.id]
        if len(new) > tag_service.MAX_TAGS_PER_TRANSACTION:
            raise TooManyTagsError(
                f"'{tx.description or tx.category.name}'에는 태그가 이미 {len(old)}개라 더 붙일 수 없어요."
            )
        if tx.refund_of_id is not None and tx.refund_of_id not in chosen:
            original = db.get(Transaction, tx.refund_of_id)
            transaction_refund_service.ensure_tags_follow_original(tx, original, new)
        changes.append((tx, old, new))
    # 원 거래를 옮기면 같은 태그이던 환불도 따라간다 — 모두 검사한 뒤에 바꾼다(중간에 실패하면 아무것도 안 바뀌게)
    for tx, old, new in changes:
        transaction_refund_service.follow_original_tags(db, tx.id, old, new)
    for tx, _, new in changes:
        tx.tags = new
    db.commit()
    return len(changes), tag
