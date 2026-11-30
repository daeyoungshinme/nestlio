"""거래 입력 규칙 — 유형·카테고리 구분 일치, 저축상품 연결 조건.

거래(`transaction_service`)·반복거래(`recurring_service`)·지운 거래 되돌리기(`transaction_trash_service`)가 공유하는
말단 모듈이다(모델만 import). 휴지통은 `transaction_service`를 import하면 순환이 되므로 규칙을 여기 둔다."""

from sqlalchemy.orm import Session

from app.errors import InvalidInputError
from app.models.category import Category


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


def savings_link_allowed(category: Category | None, type_: str) -> bool:
    """저축상품은 저축 카테고리 지출에만 연결할 수 있다(`validate_savings_link`와 되돌리기가 같은 기준을 쓴다)."""
    return type_ == "expense" and category is not None and category.is_savings


def validate_savings_link(db: Session, category_id: int, type_: str, savings_product_id: int | None) -> None:
    """저축상품은 저축 카테고리 지출에만 연결한다."""
    if savings_product_id is None:
        return
    if type_ != "expense":
        raise InvalidSavingsLinkError("저축상품은 지출 내역에만 연결할 수 있습니다.")
    if not savings_link_allowed(db.get(Category, category_id), type_):
        raise InvalidSavingsLinkError("저축상품은 저축 전용 카테고리에서만 연결할 수 있습니다.")
