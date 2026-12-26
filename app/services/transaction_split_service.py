"""거래 나누기 — 마트에서 한 번에 낸 돈을 식비와 생활용품처럼 카테고리별 거래로 가른다.

원 거래는 남은 금액으로 줄고, 조각마다 새 거래가 생겨 `split_of_id`로 원 거래를 가리킨다. 합계·예산·정산·잔액은 거래를
그대로 더하므로 따로 손대지 않는다. 연결은 조각들이 **한 번에 낸 돈**임을 알아야 하는 곳에서만 쓴다 — CSV 재업로드(나눈
금액의 합으로도 같은 거래로 본다), 두 번 적은 내역 찾기, 가게별 지출의 건수, 메모로 카테고리 추론."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.errors import ConflictError, InvalidInputError
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import transaction_refund_service
from app.services.transaction_validation import lock_transactions, validate_category_kind
from app.utils.money import format_won


class SplitNotAllowedError(ConflictError):
    pass


class InvalidSplitError(InvalidInputError):
    pass


# 조각이 원 거래에서 그대로 가져오는 칸 — 같은 날 같은 카드로 한 번에 낸 돈이다. 기록한 사람·시각도 같아야 배우자에게 새
# 지출로 또 알리지 않는다. 반복거래 연결은 넣지 않는다(그 회차가 또 생긴 것으로 보인다).
_COPIED_FIELDS = (
    "user_id", "owner_user_id", "transaction_date", "account_id", "card_id", "payment_method",
    "expense_project_item_id", "source", "created_at",
)


@dataclass(frozen=True)
class SplitPart:
    category_id: int
    amount: Decimal
    description: str | None = None


def root_id(tx: Transaction) -> int:
    """함께 나뉜 거래들이 공유하는 값 — 나누기 전의 거래 id."""
    return tx.split_of_id if tx.split_of_id is not None else tx.id


def split(db: Session, tx_id: int, *, expected_amount: Decimal, parts: list[SplitPart]) -> list[Transaction] | None:
    """저축이 아닌 지출 `tx_id`에서 `parts`를 떼어 새 거래로 만든다. 줄어든 원 거래와 조각들을 돌려주고, 거래가 없으면
    None(404). `expected_amount`는 화면이 본 금액 — 그 사이 배우자가 고쳤거나 이미 나눴으면 409."""
    lock_transactions(db, [tx_id])
    original = db.get(Transaction, tx_id)
    if original is None:
        return None
    if original.type != "expense" or original.amount <= 0:
        raise SplitNotAllowedError("지출 내역만 나눌 수 있습니다.")
    if original.category.is_savings or original.savings_product_id is not None:
        raise SplitNotAllowedError("저축·투자 내역은 나눌 수 없습니다.")
    if original.loan_id is not None:
        raise SplitNotAllowedError("대출 상환 내역은 나눌 수 없습니다.")
    if original.amount != expected_amount:
        raise SplitNotAllowedError("그 사이 금액이 바뀌었어요. 새로고침한 뒤 다시 나눠 주세요.")
    for part in parts:
        if part.amount <= 0:
            raise InvalidSplitError("나눌 금액은 0원보다 커야 합니다.")
        validate_category_kind(db, part.category_id, "expense")
        if db.get(Category, part.category_id).is_savings:
            raise InvalidSplitError("저축·투자 카테고리로는 나눌 수 없습니다.")
    remaining = original.amount - sum((part.amount for part in parts), Decimal("0"))
    if remaining <= 0:
        raise InvalidSplitError(f"나눌 금액의 합은 {format_won(original.amount)}보다 작아야 합니다.")
    refunded = transaction_refund_service.refunded_total(db, original.id)
    if remaining < refunded:
        raise SplitNotAllowedError(f"이미 {format_won(refunded)}을 환불로 기록해서 그만큼은 원래 내역에 남겨야 합니다.")

    original.amount = remaining
    original.amount_estimated = False  # 실제 금액을 보고 나눈 것이다
    # 외화 금액은 나눈 원화와 맞지 않는다 — 원 거래도 조각도 외화를 비운다(조각은 `_COPIED_FIELDS`에 없다)
    original.foreign_currency = None
    original.foreign_amount = None
    pieces = [
        Transaction(
            **{field: getattr(original, field) for field in _COPIED_FIELDS},
            type="expense",
            category_id=part.category_id,
            amount=part.amount,
            description=part.description or original.description,
            split_of_id=root_id(original),
            tags=list(original.tags),
        )
        for part in parts
    ]
    db.add_all(pieces)
    db.commit()
    return [original, *pieces]
