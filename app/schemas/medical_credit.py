import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MedicalCreditEstimateOut(BaseModel):
    """`refund`는 지방소득세를 포함해 줄어드는 세금(추정)."""

    model_config = ConfigDict(from_attributes=True)

    threshold: Decimal
    remaining_to_threshold: Decimal
    refund: Decimal


class MedicalCreditPersonOut(BaseModel):
    """이 사람이 **낸** 의료비 — `own_paid`는 본인 것, `family_paid`는 배우자·공통 것. 총급여를 모르면 estimate가 null."""

    user_id: uuid.UUID
    display_name: str
    own_paid: Decimal
    family_paid: Decimal
    estimate: MedicalCreditEstimateOut | None


class MedicalCreditCategoryOut(BaseModel):
    category_name: str
    amount: Decimal


class MedicalCreditOut(BaseModel):
    """`unassigned`는 명의자 없는 카드·공동 계좌 등 누가 냈는지 모르는 의료비, `categories`는 의료비로 센 카테고리."""

    year: int
    rule_registered: bool
    can_still_pay: bool
    people: list[MedicalCreditPersonOut]
    unassigned: Decimal
    categories: list[MedicalCreditCategoryOut]
