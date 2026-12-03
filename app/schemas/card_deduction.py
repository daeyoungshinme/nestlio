import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.constants.card_deduction import MAX_CHILDREN
from app.schemas.common import KrwAmount


class CardDeductionProfileOut(BaseModel):
    """연말정산 점검용 사람별 총급여(0 = 미입력)·자녀 수."""

    user_id: uuid.UUID
    display_name: str
    salary: Decimal
    children: int


class CardDeductionProfileItemIn(BaseModel):
    user_id: uuid.UUID
    salary: KrwAmount
    children: Annotated[int, Field(ge=0, le=MAX_CHILDREN)]


class CardDeductionProfilesIn(BaseModel):
    items: list[CardDeductionProfileItemIn] = Field(max_length=2)


class CardDeductionExcludedOut(BaseModel):
    category_name: str
    amount: Decimal


class CardDeductionUsageOut(BaseModel):
    """명의자별 사용 누계. `cash`(현금·이체 등)와 `excluded`(공제 제외로 추정한 카드 결제)는 예상액에 안 들어간다."""

    credit: Decimal
    debit: Decimal
    cash: Decimal
    excluded_total: Decimal
    excluded: list[CardDeductionExcludedOut]


class CardDeductionEstimateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    threshold: Decimal
    remaining_to_threshold: Decimal
    limit: Decimal
    deduction: Decimal
    next_method: Literal["credit", "debit", "any"]
    credit_room: Decimal


class CardDeductionPersonOut(CardDeductionProfileOut):
    usage: CardDeductionUsageOut
    estimate: CardDeductionEstimateOut | None


class CardDeductionOut(BaseModel):
    """`rule_registered`가 false면 그 귀속연도의 세법 기준이 앱에 없어 사용액만 보여준다."""

    year: int
    rule_registered: bool
    as_of: date
    people: list[CardDeductionPersonOut]
    unassigned: CardDeductionUsageOut
