import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.schemas.common import DbInt, KrwAmount
from app.schemas.transaction import BULK_DELETE_MAX, ForeignCurrency, TransactionOut

MAX_PROJECT_ITEMS = 50
# String(100) 컬럼 — 공백만 있는 이름은 화면에서 빈 줄로 보이므로 다듬고 1자 이상을 요구한다.
ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ExpenseProjectItemIn(BaseModel):
    # 있으면 그 항목을 고치고, 없으면 새로 만든다
    id: DbInt | None = None
    name: ProjectName
    budget_amount: KrwAmount = Decimal("0")


def _unique_items(items: list[ExpenseProjectItemIn]) -> list[ExpenseProjectItemIn]:
    names = [item.name for item in items]
    if len(set(names)) != len(names):
        raise ValueError("같은 이름의 항목이 두 번 들어 있습니다.")
    ids = [item.id for item in items if item.id is not None]
    if len(set(ids)) != len(ids):
        raise ValueError("같은 항목이 두 번 들어 있습니다.")
    return items


class ExpenseProjectIn(BaseModel):
    """생성·수정 공용. 항목은 목록 순서대로 저장하고, 수정에서 빠진 항목은 지운다."""

    name: ProjectName
    items: Annotated[
        list[ExpenseProjectItemIn], Field(min_length=1, max_length=MAX_PROJECT_ITEMS), AfterValidator(_unique_items)
    ]


class ExpenseProjectAssignIn(BaseModel):
    transaction_ids: list[DbInt] = Field(min_length=1, max_length=BULK_DELETE_MAX)
    # null이면 묶음에서 푼다
    item_id: DbInt | None


class ExpenseProjectAssignOut(BaseModel):
    updated: int


class ExpenseProjectItemOut(BaseModel):
    id: int
    name: str
    budget_amount: Decimal
    spent: Decimal
    transaction_count: int
    has_transactions: bool  # 환불만 묶여 건수가 0이어도 true — 이 항목·묶음 삭제는 409


class ExpenseProjectOut(BaseModel):
    id: int
    name: str
    is_active: bool
    total_budget: Decimal
    total_spent: Decimal
    transaction_count: int
    has_transactions: bool
    items: list[ExpenseProjectItemOut]


class ExpenseProjectOwnerOut(BaseModel):
    # 실제로 쓴 사람(거래의 owner_user_id), None = 공통
    owner_user_id: uuid.UUID | None
    display_name: str
    amount: Decimal


class ExpenseProjectForeignTotalOut(BaseModel):
    currency: ForeignCurrency
    amount: Decimal


class ExpenseProjectDetailOut(ExpenseProjectOut):
    owners: list[ExpenseProjectOwnerOut]
    # 외화로 낸 지출의 통화별 합(없으면 빈 목록)
    foreign_totals: list[ExpenseProjectForeignTotalOut] = []
    transactions: list[TransactionOut]
