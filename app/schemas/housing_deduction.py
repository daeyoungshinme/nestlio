import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class HousingDeductionEstimateOut(BaseModel):
    """`deduction`은 돌려받는 세금이 아니라 소득에서 빼 주는 금액. `subscription_eligible`은 총급여를 모르면 null."""

    model_config = ConfigDict(from_attributes=True)

    subscription_eligible: bool | None
    deduction: Decimal
    limit: Decimal
    subscription_room: Decimal
    extra_deduction: Decimal


class HousingDeductionPersonOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    subscription_paid: Decimal
    jeonse_repaid: Decimal
    estimate: HousingDeductionEstimateOut | None


class HousingDeductionOut(BaseModel):
    """`can_still_pay`는 그 해가 아직 끝나지 않았는지, `unassigned`는 소유자가 공통인 청약저축·전세대출에 낸 돈."""

    year: int
    rule_registered: bool
    can_still_pay: bool
    has_subscription: bool
    has_jeonse: bool
    people: list[HousingDeductionPersonOut]
    unassigned: Decimal
