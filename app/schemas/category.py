from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.common import BenchmarkGroup, CategoryType, bounded_str


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: Literal["income", "expense"]
    type: CategoryType
    color: str
    is_active: bool
    is_discretionary: bool = False
    is_debt: bool = False
    is_savings: bool = False
    sort_order: int
    benchmark_group: BenchmarkGroup | None = None
    budget_rollover: bool = False


class CategoryCreateIn(BaseModel):
    name: bounded_str(100)
    kind: Literal["income", "expense"] = "expense"
    type: CategoryType
    color: bounded_str(20)
    benchmark_group: BenchmarkGroup | None = None
    # 생략하면 지금 값 유지(옛 화면이 보낸 요청이 이월 설정을 끄지 않게). 지출 카테고리만 켤 수 있다.
    budget_rollover: bool | None = None


class CategoryUpdateIn(BaseModel):
    name: bounded_str(100)
    kind: Literal["income", "expense"]
    type: CategoryType
    color: bounded_str(20)
    benchmark_group: BenchmarkGroup | None = None
    # 생략하면 지금 값 유지(옛 화면이 보낸 요청이 이월 설정을 끄지 않게). 지출 카테고리만 켤 수 있다.
    budget_rollover: bool | None = None
