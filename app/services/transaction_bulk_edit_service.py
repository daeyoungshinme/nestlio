"""거래 여러 건의 카테고리·쓴 사람·결제(카드 또는 계좌)를 한꺼번에 고친다(가계부 "한꺼번에 고치기").

CSV로 들어온 거래는 이 칸들이 틀리거나 비기 쉬운데, 부부 정산·용돈·예산·연말정산 점검이 모두 여기에 기댄다. 검증 규칙은
거래 수정(`transaction_service.update_transaction`)과 같고, 일괄 처리 규칙은 지출 묶음 일괄 묶기와 같다 — 하나라도 못
바꾸면 아무것도 바꾸지 않고, 원 거래를 바꾸면 같은 값이던 연결된 환불도 따라가며, 연결된 환불만 원 거래와 다르게 바꾸는
것은 409.

금액·날짜·저축상품·대출 연결은 건드리지 않으므로 저축상품·대출 잔액과 growlio 반영은 바뀌지 않는다. 예산·용돈 알림은
여기서 보내지 않는다 — 지난 내역 정리라 지난달 알림이 쏟아지고, 이번 달은 매일 도는 안전망이 본다(CSV 가져오기와 같음)."""

from typing import Any

from sqlalchemy.orm import Session

from app.errors import InvalidInputError, NotFoundError
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import loan_repayment_service, transaction_refund_service, transaction_service
from app.services.transaction_validation import (
    lock_with_refunds,
    validate_category_kind,
    validate_project_item,
    validate_savings_link,
)


class BulkEditTransactionNotFoundError(NotFoundError):
    pass


class InvalidBulkEditError(InvalidInputError):
    pass


# 바꿀 수 있는 칸 — 카드와 계좌는 하나만 고른다(카드를 고르면 계좌는 카드의 결제계좌)
EDITABLE_FIELDS = ("category_id", "owner_user_id", "card_id", "account_id")


def bulk_edit(db: Session, transaction_ids: list[int], changes: dict[str, Any]) -> int:
    """`changes`에 든 칸만 바꾸고 실제로 바뀐 거래 수를 돌려준다(따라간 환불은 세지 않는다). `owner_user_id=None`은 공통."""
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown or not changes or ("card_id" in changes and "account_id" in changes):
        raise InvalidBulkEditError("바꿀 항목을 골라 주세요. 카드와 계좌는 하나만 고를 수 있습니다.")
    unique_ids = list(dict.fromkeys(transaction_ids))
    lock_with_refunds(db, unique_ids)
    transactions = db.query(Transaction).filter(Transaction.id.in_(unique_ids)).populate_existing().all()
    if len(transactions) != len(unique_ids):
        raise BulkEditTransactionNotFoundError("거래 중 일부를 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")

    # 일괄 변경은 모두 새로 지정하는 값이라 활성 계좌·카드·구성원만 받는다
    transaction_service.validate_references(db, changes.get("account_id"), None, changes.get("owner_user_id"))
    card_payment = transaction_service.apply_card(db, changes["card_id"]) if "card_id" in changes else None

    by_id = {tx.id: tx for tx in transactions}
    refunds = (
        db.query(Transaction).filter(Transaction.refund_of_id.in_(unique_ids)).populate_existing().all()
        if unique_ids
        else []
    )
    has_refunds = {refund.refund_of_id for refund in refunds}

    edits: list[tuple[Transaction, dict[str, Any], dict[str, Any]]] = []
    for tx in transactions:
        wanted = _fields_for(tx, changes, card_payment)
        fields = {key: value for key, value in wanted.items() if getattr(tx, key) != value}
        if not fields:
            continue
        if "category_id" in fields:
            _validate_category(db, tx, fields["category_id"], has_refunds=tx.id in has_refunds)
        if "card_id" in fields and fields["card_id"] is not None and tx.type != "expense":
            raise InvalidBulkEditError("수입 내역에는 결제카드를 지정할 수 없습니다.")
        if tx.refund_of_id is not None and tx.refund_of_id not in by_id:
            original = db.get(Transaction, tx.refund_of_id)
            transaction_refund_service.ensure_follows_original(tx, original, fields)
        edits.append((tx, fields, {key: getattr(tx, key) for key in fields}))

    # 모두 검사한 뒤에 바꾼다. 고르지 않은 환불은 원 거래와 같은 값이던 칸만 따라간다(`follow_original`과 같은 규칙 —
    # 거래마다 UPDATE를 보내지 않게 위에서 한 번에 읽은 행에 바로 적는다).
    followers: dict[int, list[Transaction]] = {}
    for refund in refunds:
        if refund.id not in by_id:
            followers.setdefault(refund.refund_of_id, []).append(refund)
    for tx, fields, old in edits:
        for target in [tx, *followers.get(tx.id, [])]:
            for key, value in fields.items():
                if getattr(target, key) == old[key]:
                    setattr(target, key, value)
    db.commit()
    return len(edits)


def _fields_for(tx: Transaction, changes: dict[str, Any], card_payment: tuple[int | None, str] | None) -> dict[str, Any]:
    """이 거래에 저장할 칸. 이미 그 카드로 낸 거래는 저장된 계좌를 유지한다(거래 수정과 같은 규칙 — 카드의 결제계좌를
    바꿨어도 지난 거래는 실제로 나간 계좌에 남는다)."""
    fields = {key: changes[key] for key in ("category_id", "owner_user_id") if key in changes}
    if card_payment is not None and tx.card_id != changes["card_id"]:
        fields["card_id"] = changes["card_id"]
        fields["account_id"], fields["payment_method"] = card_payment
    if "account_id" in changes:
        fields["account_id"] = changes["account_id"]
        if tx.card_id is not None:
            # 카드를 떼면 카드에서 복사한 결제수단(신용·체크)도 맞지 않다 — 계좌에서 바로 나간 것으로 적는다
            fields["card_id"], fields["payment_method"] = None, "transfer"
    return fields


def _validate_category(db: Session, tx: Transaction, category_id: int, *, has_refunds: bool) -> None:
    """거래 수정과 같은 카테고리 규칙 — 구분 일치, 저축상품은 저축 카테고리에만, 묶음·대출·환불은 저축이 아닌 지출에만."""
    validate_category_kind(db, category_id, tx.type)
    validate_savings_link(db, category_id, tx.type, tx.savings_product_id)
    validate_project_item(db, category_id, tx.type, tx.expense_project_item_id, new_item=False)
    loan_repayment_service.validate_link(db, category_id, tx.type, tx.loan_id, new_link=False)
    if (has_refunds or transaction_refund_service.is_refund(tx)) and db.get(Category, category_id).is_savings:
        raise transaction_refund_service.RefundNotAllowedError("환불 내역과 환불이 기록된 지출은 저축으로 바꿀 수 없습니다.")
