import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class PensionCreditEstimateOut(BaseModel):
    """`refund`·`extra_refund`는 지방소득세를 포함해 줄어드는 세금(추정) — 총급여를 모르면 null."""

    model_config = ConfigDict(from_attributes=True)

    credited: Decimal
    room: Decimal
    pension_room: Decimal
    refund: Decimal | None
    extra_refund: Decimal | None


class PensionCreditPersonOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    pension_paid: Decimal
    irp_paid: Decimal
    estimate: PensionCreditEstimateOut | None


class PensionCreditOut(BaseModel):
    """`can_still_pay`는 그 해가 아직 끝나지 않았는지, `unassigned`는 소유자가 공통인 연금 상품에 넣은 돈."""

    year: int
    rule_registered: bool
    can_still_pay: bool
    has_products: bool
    people: list[PensionCreditPersonOut]
    unassigned: Decimal
