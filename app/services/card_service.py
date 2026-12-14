import uuid
from datetime import date
from decimal import Decimal
from types import EllipsisType

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.constants.sort_order import DEFAULT_SORT_ORDER
from app.errors import InvalidInputError
from app.models.account import Account
from app.models.card import Card
from app.models.transaction import Transaction
from app.services import user_service
from app.utils.dates import month_bounds, shift_month, today_kst


class InvalidCardAccountError(InvalidInputError):
    pass


class CardNotFoundError(InvalidInputError):
    pass


def list_cards(db: Session, active_only: bool = True) -> list[Card]:
    query = db.query(Card)
    if active_only:
        query = query.filter(Card.is_active.is_(True))
    return query.order_by(Card.sort_order, Card.name).all()


def _spent_by_card(db: Session, card_ids: list[int], today: date) -> dict[int, tuple[Decimal, Decimal]]:
    """카드별 (이번 달 1일~오늘, 지난달) 지출 — 환불은 음수라 저절로 빠진다. 카드사가 실적에서 빼는 항목(세금 등)은
    카드마다 달라 거르지 않는다."""
    this_month = month_bounds(today)[0]
    recent = Transaction.transaction_date >= this_month
    rows = (
        db.query(
            Transaction.card_id,
            func.sum(case((recent, Transaction.amount), else_=0)),
            func.sum(case((recent, 0), else_=Transaction.amount)),
        )
        .filter(
            Transaction.card_id.in_(card_ids),
            Transaction.type == "expense",
            Transaction.transaction_date >= shift_month(this_month, -1),
            Transaction.transaction_date <= today,
        )
        .group_by(Transaction.card_id)
    )
    return {card_id: (this or Decimal("0"), last or Decimal("0")) for card_id, this, last in rows}


def list_with_usage(db: Session, today: date | None = None) -> list[dict]:
    cards = list_cards(db)
    spent = _spent_by_card(db, [c.id for c in cards], today or today_kst()) if cards else {}
    counts = dict(
        db.query(Transaction.card_id, func.count(Transaction.id))
        .filter(Transaction.card_id.in_([c.id for c in cards]), Transaction.account_id.is_(None))
        .group_by(Transaction.card_id)
        .all()
    ) if cards else {}
    none = (Decimal("0"), Decimal("0"))
    return [
        {
            "card": card,
            "unlinked_transaction_count": counts.get(card.id, 0),
            "spent_this_month": spent.get(card.id, none)[0],
            "spent_last_month": spent.get(card.id, none)[1],
        }
        for card in cards
    ]


def _validate_payment_account(db: Session, payment_account_id: int | None) -> None:
    if payment_account_id is None:
        return
    account = db.get(Account, payment_account_id)
    if account is None or not account.is_active:
        raise InvalidCardAccountError("결제계좌를 찾을 수 없습니다.")


def create_card(
    db: Session,
    name: str,
    card_type: str,
    payment_account_id: int | None,
    owner_user_id: uuid.UUID | None = None,
    monthly_target: Decimal | None = None,
) -> Card:
    _validate_payment_account(db, payment_account_id)
    user_service.validate_owner(db, owner_user_id)
    card = Card(
        name=name,
        card_type=card_type,
        payment_account_id=payment_account_id,
        owner_user_id=owner_user_id,
        monthly_target=monthly_target or None,
        sort_order=DEFAULT_SORT_ORDER,
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return card


def update_card(
    db: Session,
    card_id: int,
    name: str,
    card_type: str,
    payment_account_id: int | None,
    owner_user_id: uuid.UUID | None = None,
    apply_to_unlinked: bool = False,
    monthly_target: Decimal | None | EllipsisType = ...,
) -> Card | None:
    """카드 정보를 바꾼다. 결제계좌·종류를 바꿔도 지난 거래의 계좌·결제수단은 그대로다(그 돈은 실제로 예전
    계좌에서 나갔다). apply_to_unlinked면 결제계좌 없이 기록된 이 카드의 거래(예전 카드 계좌에서 옮겨 온 것)에만
    결제계좌를 채운다. monthly_target을 생략하면 그대로 둔다(칸을 모르는 옛 화면)."""
    card = db.get(Card, card_id)
    if card is None:
        return None
    _validate_payment_account(db, payment_account_id)
    # 이미 지정돼 있던 소유자는 제거됐어도 카드의 다른 칸을 고칠 수 있게 둔다.
    user_service.validate_owner(db, owner_user_id, current=card.owner_user_id)
    card.name = name
    card.card_type = card_type
    card.payment_account_id = payment_account_id
    card.owner_user_id = owner_user_id
    if monthly_target is not ...:
        card.monthly_target = monthly_target or None
    if apply_to_unlinked and payment_account_id is not None:
        db.query(Transaction).filter(Transaction.card_id == card.id, Transaction.account_id.is_(None)).update(
            {Transaction.account_id: payment_account_id}, synchronize_session=False
        )
    db.commit()
    db.refresh(card)
    return card


def deactivate_card(db: Session, card_id: int) -> bool:
    """대상이 있으면 비활성화하고 True, 없으면 False (라우터가 404로 변환). 지난 거래의 카드 표시는 남는다."""
    card = db.get(Card, card_id)
    if card is None:
        return False
    card.is_active = False
    db.commit()
    return True


def get_active_card(db: Session, card_id: int) -> Card:
    """거래에 새로 지정할 카드. 없거나 비활성이면 CardNotFoundError."""
    card = db.get(Card, card_id)
    if card is None or not card.is_active:
        raise CardNotFoundError("결제카드를 찾을 수 없습니다.")
    return card
