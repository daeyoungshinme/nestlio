import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.constants.account_roles import AccountRole
from app.schemas.common import DbInt, SignedKrwBalance, bounded_str
from app.schemas.growlio import GrowlioImportIn, GrowlioSyncAllOut


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    account_type: Literal["bank", "cash"]
    initial_balance: Decimal
    is_active: bool
    sort_order: int
    growlio_account_id: str | None = None
    last_synced_at: datetime | None = None
    owner_user_id: uuid.UUID | None = None
    role: AccountRole | None = None


class AccountWithBalanceOut(BaseModel):
    account: AccountOut
    balance: Decimal  # 미래 날짜로 미리 적은 거래까지 든 잔액
    today_balance: Decimal  # 오늘까지의 거래만 본 잔액 — 은행 앱에 보이는 값과 견줄 때


class AccountCreateIn(BaseModel):
    name: bounded_str(100)
    account_type: Literal["bank", "cash"]
    initial_balance: SignedKrwBalance = Decimal("0")
    owner_user_id: uuid.UUID | None = None
    role: AccountRole | None = None


class AccountUpdateIn(BaseModel):
    name: bounded_str(100)
    account_type: Literal["bank", "cash"]
    # **오늘** 잔액(미래 날짜로 적은 거래 제외). 생략·null이면 그대로 — 수정 폼을 연 사이 기록된 거래를 옛 잔액으로 지우지 않게
    current_balance: SignedKrwBalance | None = None
    owner_user_id: uuid.UUID | None = None
    # 생략하면 기존 용도를 유지한다(라우터가 model_fields_set으로 판단) — 용도 칸이 없는 구버전 화면이 지우지 않게.
    role: AccountRole | None = None


class BalanceCheckOut(BaseModel):
    """"잔액 맞추기" 한 줄."""

    account_id: int
    account_name: str
    balance: Decimal  # 오늘까지의 거래로 계산한 잔액(미래 날짜로 적은 거래 제외)
    checked_at: datetime | None  # 실제 잔액과 마지막으로 맞춘 시각, 없으면 null


class BalanceCheckItemIn(BaseModel):
    account_id: DbInt
    actual_balance: SignedKrwBalance


class BalanceCheckIn(BaseModel):
    items: list[BalanceCheckItemIn] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def _unique_accounts(cls, items: list[BalanceCheckItemIn]) -> list[BalanceCheckItemIn]:
        if len({i.account_id for i in items}) != len(items):
            raise ValueError("같은 계좌가 두 번 들어 있습니다.")
        return items


AccountGrowlioImportIn = GrowlioImportIn
AccountSyncAllOut = GrowlioSyncAllOut
