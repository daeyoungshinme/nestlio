import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.account import AccountOut
from app.schemas.common import DbInt, KrwAmount, bounded_str

CardType = Literal["credit", "debit"]


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    card_type: CardType
    payment_account_id: int | None = None
    payment_account: AccountOut | None = None
    owner_user_id: uuid.UUID | None = None
    # 한 달에 채울 실적 금액(없으면 null)
    monthly_target: Decimal | None = None
    is_active: bool
    sort_order: int


class CardWithUsageOut(BaseModel):
    card: CardOut
    # 결제계좌 없이 기록된 이 카드의 거래 수 — 수정 폼의 "지난 거래에도 적용" 안내용
    unlinked_transaction_count: int
    # 이 카드로 쓴 돈(환불 차감) — 이번 달은 오늘까지, 지난달은 한 달
    spent_this_month: Decimal
    spent_last_month: Decimal


class CardCreateIn(BaseModel):
    name: bounded_str(100)
    card_type: CardType
    payment_account_id: DbInt | None = None
    owner_user_id: uuid.UUID | None = None
    # 한 달에 채울 실적 금액(0·null이면 없음). 수정에서 생략하면 그대로
    monthly_target: KrwAmount | None = None


class CardUpdateIn(CardCreateIn):
    # 결제계좌 없이 기록된 이 카드의 지난 거래에도 결제계좌를 채운다(채우면 그 계좌 잔액이 그만큼 줄어든다)
    apply_to_unlinked: bool = False
