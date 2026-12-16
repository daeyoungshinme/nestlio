import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.constants.account_roles import AccountRole
from app.schemas.common import SignedKrwBalance, bounded_str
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
    balance: Decimal


class AccountCreateIn(BaseModel):
    name: bounded_str(100)
    account_type: Literal["bank", "cash"]
    initial_balance: SignedKrwBalance = Decimal("0")
    owner_user_id: uuid.UUID | None = None
    role: AccountRole | None = None


class AccountUpdateIn(BaseModel):
    name: bounded_str(100)
    account_type: Literal["bank", "cash"]
    # 생략·null이면 그대로 — 수정 폼을 연 사이 기록된 거래를 옛 잔액으로 지우지 않게
    current_balance: SignedKrwBalance | None = None
    owner_user_id: uuid.UUID | None = None
    # 생략하면 기존 용도를 유지한다(라우터가 model_fields_set으로 판단) — 용도 칸이 없는 구버전 화면이 지우지 않게.
    role: AccountRole | None = None


AccountGrowlioImportIn = GrowlioImportIn
AccountSyncAllOut = GrowlioSyncAllOut
