"""환불·취소 — **금액이 음수인 지출 거래**다. 집계가 거의 다 SUM(amount)라 카테고리·예산·용돈·지출 묶음·계좌 잔액이 따로
손대지 않아도 줄고, 돈이 돌아온 날의 달에서 빠진다. 원 거래가 있으면 `refund_of_id`로 잇는다(CSV로 들어온 환불과 원
거래를 지운 환불은 비어 있다 — 환불인지는 이 칸이 아니라 `is_refund`(금액 부호)로 판단한다).

`transaction_service`와 휴지통이 함께 쓰는 말단 모듈이다 — 둘을 import하지 않는다(순환)."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import ConflictError, InvalidInputError
from app.models.category import Category
from app.models.tag import Tag
from app.models.transaction import Transaction
from app.services import tag_service
from app.services.transaction_validation import lock_transactions
from app.utils.money import format_won


class RefundNotAllowedError(ConflictError):
    pass


class RefundExceedsOriginalError(ConflictError):
    pass


class InvalidRefundAmountError(InvalidInputError):
    pass


class InvalidRefundDateError(InvalidInputError):
    pass


# 원 거래와 같아야 하는 칸 — 환불을 만들 때 그대로 가져오고(비활성 계좌·카드·보관한 묶음이어도 원 거래와 같은 곳에서
# 빠져야 해서 다시 검사하지 않는다), 원 거래를 고치면(수정·일괄 묶기) 같은 값이던 환불도 따라간다 — 안 그러면 옛
# 카테고리·묶음 항목에 환불만 남아 마이너스가 되고, 옛 계좌·카드에서 돈이 돌아온 것으로 남는다. 연결된 환불은 이 칸을
# 원 거래와 다르게 바꿀 수 없다. 반복거래 연결은 넣지 않는다(그 회차가 또 생긴 것으로 보인다).
FOLLOWED_FIELDS = (
    "category_id", "owner_user_id", "account_id", "card_id", "payment_method", "expense_project_item_id",
)
_FOLLOWED_LABEL = "환불의 카테고리·쓴 사람·결제수단·지출 묶음·태그는 원래 지출을 따라가요. 원래 지출을 고쳐 주세요."


def is_refund(tx: Transaction) -> bool:
    return tx.type == "expense" and tx.amount < 0


def accepts_refunds(original: Transaction, category: Category) -> bool:
    """환불을 이을 수 있는 원 거래인지 — 금액이 양수인 저축 아닌 지출(`category`는 원 거래의 카테고리. 되살리는 중이면
    관계가 아직 안 채워져 있어 따로 받는다)."""
    return original.type == "expense" and original.amount > 0 and not category.is_savings


def follow_original(db: Session, original_id: int, field: str, old, new) -> None:
    """원 거래의 `field`가 `old` → `new`로 바뀔 때, 같은 값이던 연결된 환불도 옮긴다(따로 바꿔 둔 환불은 그대로)."""
    if new == old:
        return
    column = getattr(Transaction, field)
    db.query(Transaction).filter(
        Transaction.refund_of_id == original_id, column.is_(None) if old is None else column == old
    ).update({column: new}, synchronize_session=False)


def ensure_follows_original(refund: Transaction, original: Transaction, fields: dict) -> None:
    """연결된 환불의 따라가는 칸을 원 거래와 다른 새 값으로 바꾸려 하면 409. 지금 값을 그대로 보내는 것은 허용한다 —
    수정 화면은 모든 칸을 보내고, 이 규칙 전에 따로 바꿔 둔 환불도 메모는 고칠 수 있어야 한다."""
    for field in FOLLOWED_FIELDS:
        if field not in fields:
            continue
        new = fields[field]
        if new != getattr(refund, field) and new != getattr(original, field):
            raise RefundNotAllowedError(_FOLLOWED_LABEL)


def follow_original_tags(db: Session, original_id: int, old: list[Tag], new: list[Tag]) -> None:
    """태그도 따라가는 칸이다(`FOLLOWED_FIELDS`는 칼럼만 담는다) — 원 거래의 태그가 바뀌면 같은 태그였던 환불도 옮긴다."""
    if tag_service.same_tags(old, new):
        return
    for refund in db.query(Transaction).filter(Transaction.refund_of_id == original_id):
        if tag_service.same_tags(refund.tags, old):
            refund.tags = list(new)


def ensure_tags_follow_original(refund: Transaction, original: Transaction, new: list[Tag]) -> None:
    """연결된 환불의 태그를 원 거래와 다른 새 태그로 바꾸려 하면 409(`ensure_follows_original`과 같은 규칙)."""
    if not tag_service.same_tags(new, refund.tags) and not tag_service.same_tags(new, original.tags):
        raise RefundNotAllowedError(_FOLLOWED_LABEL)


def ensure_not_before_original(original: Transaction, refund_date: date) -> None:
    """환불 날짜는 원 거래 날짜와 같거나 뒤여야 한다(400) — 앞이면 쓰기 전에 돌려받은 것이 되어 그 달 지출이 줄어든다."""
    if refund_date < original.transaction_date:
        raise InvalidRefundDateError(
            f"환불 날짜는 원래 지출 날짜({original.transaction_date.isoformat()})보다 앞일 수 없습니다."
        )


def ensure_not_after_refunds(db: Session, original_id: int, new_date: date) -> None:
    """원 거래 날짜는 연결된 환불 중 가장 이른 날짜보다 뒤로 갈 수 없다(400) — `ensure_not_before_original`의 짝."""
    earliest = db.query(func.min(Transaction.transaction_date)).filter(Transaction.refund_of_id == original_id).scalar()
    if earliest is not None and new_date > earliest:
        raise InvalidRefundDateError(
            f"이 지출의 환불 날짜({earliest.isoformat()})보다 뒤로 옮길 수 없습니다. 환불 날짜를 먼저 바꿔 주세요."
        )


def refunded_total(db: Session, original_id: int, *, exclude_id: int | None = None) -> Decimal:
    """원 거래의 환불 합(양수)."""
    query = db.query(func.sum(Transaction.amount)).filter(Transaction.refund_of_id == original_id)
    if exclude_id is not None:
        query = query.filter(Transaction.id != exclude_id)
    return -(query.scalar() or Decimal("0"))


def ensure_within_original(db: Session, original: Transaction, amount: Decimal, *, exclude_id: int | None = None) -> None:
    """환불 합이 원 금액을 넘지 않게. 호출자가 원 거래를 먼저 잠근다 — 두 사람이 동시에 환불하면 둘 다 통과한다."""
    available = original.amount - refunded_total(db, original.id, exclude_id=exclude_id)
    if amount > available:
        raise RefundExceedsOriginalError(f"환불할 수 있는 금액은 {format_won(max(available, Decimal('0')))}까지예요.")


def create_refund(
    db: Session, tx_id: int, *, user_id: uuid.UUID, amount: Decimal, transaction_date: date, description: str | None = None
) -> Transaction | None:
    """저축이 아닌 지출 `tx_id`의 환불 거래를 만든다(`amount`는 양수로 받는다). 원 거래가 없으면 None(404)."""
    lock_transactions(db, [tx_id])
    original = db.get(Transaction, tx_id)
    if original is None:
        return None
    if amount <= 0:
        raise InvalidRefundAmountError("환불 금액은 0원보다 커야 합니다.")
    if original.type != "expense" or is_refund(original):
        raise RefundNotAllowedError("지출 내역에만 환불을 기록할 수 있습니다.")
    if original.category.is_savings or original.savings_product_id is not None:
        raise RefundNotAllowedError("저축·투자 내역에는 환불을 기록할 수 없습니다.")
    ensure_not_before_original(original, transaction_date)
    ensure_within_original(db, original, amount)
    refund = Transaction(
        **{field: getattr(original, field) for field in FOLLOWED_FIELDS},
        user_id=user_id,
        type="expense",
        amount=-amount,
        transaction_date=transaction_date,
        description=description or original.description,
        refund_of_id=original.id,
        source="manual",
        tags=list(original.tags),
    )
    db.add(refund)
    db.commit()
    db.refresh(refund)
    return refund
