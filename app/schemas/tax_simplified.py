import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.common import KrwAmount, PlanYear
from app.services.tax_simplified_service import Direction, TaxSimplifiedField


class TaxSimplifiedIn(BaseModel):
    """한 사람·한 해의 홈택스 간소화 금액. 빈 칸(null)은 아직 안 적은 항목."""

    year: PlanYear
    user_id: uuid.UUID
    credit: KrwAmount | None = None
    debit_cash: KrwAmount | None = None
    medical: KrwAmount | None = None
    pension: KrwAmount | None = None


class TaxSimplifiedItemOut(BaseModel):
    """항목 하나. `debit_cash`의 앱 값은 현금·이체를 모두 더한 최대치다(현금영수증 여부를 몰라서)."""

    key: TaxSimplifiedField
    simplified: Decimal | None
    app: Decimal
    # 간소화 − 앱(간소화를 안 적었으면 null)
    diff: Decimal | None
    direction: Direction | None


class TaxSimplifiedCardOut(BaseModel):
    card_id: int
    name: str
    spent: Decimal


class TaxSimplifiedPersonOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    entered: bool
    items: list[TaxSimplifiedItemOut]
    cards: list[TaxSimplifiedCardOut]


class TaxSimplifiedOut(BaseModel):
    """연말정산 간소화 대조 — `GET /dashboard/tax-simplified`."""

    year: int
    as_of: date
    people: list[TaxSimplifiedPersonOut]
    # 명의자 없는 카드로 쓴 돈(어느 쪽 대조에도 안 들어감)
    unassigned_card_spent: Decimal
