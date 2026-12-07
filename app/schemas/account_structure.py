import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.constants.account_roles import AccountRole


class AccountRefOut(BaseModel):
    id: int
    name: str


class AccountStructureSlotOut(BaseModel):
    """추천 구성의 칸 하나 — 각자 월급·용돈 통장, 공동 고정비·생활비 통장. `optional`은 용돈을 정하지 않은 사람의
    용돈 통장, `duplicate`는 같은 칸에 통장이 둘 이상(월급통장은 여럿이어도 ok)."""

    role: AccountRole
    label: str
    owner_user_id: uuid.UUID | None
    owner_name: str | None
    accounts: list[AccountRefOut]
    status: Literal["ok", "missing", "optional", "duplicate"]
    hint: str | None


class AccountStructureSharedOut(BaseModel):
    """공동 수입으로 먼저 채우고 남아 두 사람이 나눠 낼 몫."""

    fixed: Decimal
    living: Decimal
    savings: Decimal
    shared_income: Decimal


class AccountStructureMemberOut(BaseModel):
    """한 사람이 그 달 각 통장으로 보낼 금액. `remaining`이 음수면 수입보다 보낼 돈이 많다."""

    user_id: uuid.UUID
    display_name: str
    income: Decimal
    ratio_pct: float
    fixed: Decimal
    living: Decimal
    savings: Decimal
    allowance: Decimal
    shared_total: Decimal
    remaining: Decimal


class EmergencyFundGapOut(BaseModel):
    balance: Decimal
    target: Decimal
    target_months: int
    shortfall: Decimal


class AccountStructureOut(BaseModel):
    """통장 구성 점검과 월 배분표. `basis`는 수입 비율의 근거 — 그 달 수입 계획, 직전 3개월 실제 수입 평균, 똑같이."""

    year_month: str
    basis: Literal["plan", "recent_average", "equal"]
    shared: AccountStructureSharedOut
    members: list[AccountStructureMemberOut]
    slots: list[AccountStructureSlotOut]
    emergency_fund: EmergencyFundGapOut | None
    notes: list[str]
