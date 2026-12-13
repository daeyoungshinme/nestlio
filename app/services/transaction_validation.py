"""거래 입력 규칙과 행 잠금 — 유형·카테고리 구분 일치, 저축상품·지출 묶음 연결 조건.

거래(`transaction_service`)·반복거래(`recurring_service`)·지운 거래 되돌리기(`transaction_trash_service`)·환불(`transaction_refund_service`)이 공유하는
말단 모듈이다(모델만 import). 휴지통은 `transaction_service`를 import하면 순환이 되므로 규칙을 여기 둔다."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import InvalidInputError
from app.models.category import Category
from app.models.expense_project import ExpenseProjectItem
from app.models.transaction import Transaction


class InvalidSavingsLinkError(InvalidInputError):
    pass


class InvalidProjectItemError(InvalidInputError):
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


def project_item_allowed(category: Category | None, type_: str) -> bool:
    """지출 묶음에는 저축이 아닌 지출만 — 저축은 쓴 돈이 아니라 묶음 합계에서도 빠진다."""
    return type_ == "expense" and category is not None and not category.is_savings


def validate_project_item(
    db: Session, category_id: int, type_: str, item_id: int | None, *, new_item: bool = True
) -> None:
    """거래를 묶음 항목에 연결할 수 있는지. 보관한 묶음에는 **새로** 연결할 수 없다 — 이미 연결된 거래를 고치는 것
    (`new_item=False`)은 된다(카드·계좌와 같은 규칙)."""
    if item_id is None:
        return
    if not project_item_allowed(db.get(Category, category_id), type_):
        raise InvalidProjectItemError("지출 묶음에는 저축이 아닌 지출만 넣을 수 있습니다.")
    item = db.get(ExpenseProjectItem, item_id)
    if item is None:
        raise InvalidProjectItemError("지출 묶음 항목을 찾을 수 없습니다.")
    if new_item and not item.project.is_active:
        raise InvalidProjectItemError("보관한 지출 묶음에는 새로 넣을 수 없습니다.")


def lock_transactions(db: Session, tx_ids: list[int]) -> None:
    """수정·삭제·일괄 묶기할 거래 행을 읽기 전에 잠근다(Postgres, SQLite는 무시). 항상 id 순으로 — 여러 행을 잠그는 두 요청이
    서로 다른 순서로 잡으면 교착된다. 두 사람이 같은 저축 거래를 동시에 고치면
    둘 다 옛 금액을 빼고 새 금액을 더해 상품 잔액이 틀어지고 growlio에도 같은 입출금이 두 번 간다. id만 잠그는
    이유: Transaction의 lazy="joined" 관계가 outer join이라 엔티티째 FOR UPDATE를 걸면 Postgres가 거부한다."""
    if tx_ids:
        db.execute(select(Transaction.id).where(Transaction.id.in_(tx_ids)).order_by(Transaction.id).with_for_update())


def lock_with_refunds(db: Session, tx_ids: list[int]) -> None:
    """거래와 그 거래에 연결된(따라 바뀔) 환불을 id 순으로 한 번에 잠근다 — 일괄 처리(묶기·태그·한꺼번에 고치기) 공용.
    조회와 잠금 사이에 새로 적힌 환불은 원 거래를 잠근 뒤 다시 찾아 따로 잠근다(환불 기록은 원 거래부터 잠그므로 그
    뒤로는 생기지 않는다)."""
    linked = select(Transaction.id).where(Transaction.refund_of_id.in_(tx_ids))
    refund_ids = list(db.scalars(linked))
    lock_transactions(db, tx_ids + refund_ids)
    lock_transactions(db, [rid for rid in db.scalars(linked) if rid not in refund_ids])
