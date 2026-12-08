import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.schemas.common import KrwAmount, YearMonth


class SettlementTransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # from이 to에게 amount를 보내면 그 달 정산이 끝난다
    from_user_id: uuid.UUID
    to_user_id: uuid.UUID
    amount: Decimal


class SettlementSettledOut(SettlementTransferOut):
    """"정산했어요"를 누를 때의 금액(그 뒤 거래가 바뀌면 `SettlementOut.remaining`에 차액)."""

    settled_at: datetime
    settled_by_user_id: uuid.UUID | None = None


class SettlementItemOut(BaseModel):
    """정산 근거 거래 하나 — 누가 냈고(payer) 누가 얼마를 갚을지(owed_by)."""

    transaction_id: int
    transaction_date: date
    description: str | None = None
    category_name: str
    # 거래 금액(환불이면 음수)
    amount: Decimal
    # 쓴 사람(비면 공통 — 반반)
    owner_user_id: uuid.UUID | None = None
    payer_user_id: uuid.UUID
    owed_by_user_id: uuid.UUID
    # 갚을 몫(공통이면 절반, 개인 지출이면 전액 — 환불이면 음수)
    owed_amount: Decimal


class SettlementOut(BaseModel):
    year_month: str
    # 가구가 두 사람일 때만 — 아니면 나머지는 비어 있다
    available: bool
    transfer: SettlementTransferOut | None = None
    items: list[SettlementItemOut]
    # 카드·계좌를 안 적어 누가 냈는지 모르는 공통 지출(정산에서 빠진다)
    unknown_count: int
    unknown_amount: Decimal
    settled: SettlementSettledOut | None = None
    # 정산한 뒤 그 달 거래가 바뀌어 더 보낼 돈(없으면 null)
    remaining: SettlementTransferOut | None = None


class SettlementSettleIn(BaseModel):
    year_month: YearMonth
    # 화면이 본 금액 — 지금 계산과 다르면 409(그 사이 거래가 바뀌었다)
    from_user_id: uuid.UUID
    to_user_id: uuid.UUID
    amount: KrwAmount
