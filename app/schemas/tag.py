from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.tag import TAG_NAME_MAX
from app.schemas.common import DbInt, bounded_str
from app.services.tag_service import MAX_TAGS_PER_TRANSACTION

TagName = bounded_str(TAG_NAME_MAX)
# 거래·반복거래 입력의 태그 이름 목록 — 없는 이름은 저장할 때 만든다(`tag_service.resolve_tags`)
TagNames = Field(default=None, max_length=MAX_TAGS_PER_TRANSACTION)


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TagListItemOut(TagOut):
    # 붙은 거래 수(환불 제외)
    transaction_count: int
    # 붙은 반복거래 수(끈 것 포함) — 삭제·합치기가 함께 떼고 옮긴다
    recurring_count: int = 0


class TagRenameIn(BaseModel):
    name: TagName


# 한 번에 붙이거나 뗄 수 있는 거래 수 — 일괄 삭제·지출 묶음 일괄 묶기와 같은 상한
TAG_ASSIGN_MAX = 500


class TagAssignIn(BaseModel):
    transaction_ids: list[DbInt] = Field(min_length=1, max_length=TAG_ASSIGN_MAX)
    # 이 이름의 태그를 붙인다(없으면 만든다) / 뗀다(없으면 404)
    name: TagName
    action: Literal["add", "remove"]


class TagAssignOut(BaseModel):
    # 실제로 바뀐 거래 수(이미 붙어 있거나 없던 거래는 세지 않는다 — 따라간 환불도 세지 않는다)
    updated: int
    tag: TagOut


class TagMergeIn(BaseModel):
    # 이 태그로 합친다 — 원래 태그는 지워진다
    target_id: DbInt


class TagSummaryOut(TagOut):
    """기간 안 태그별 합. 한 거래에 태그가 여럿이면 각 태그에 모두 더한다(태그끼리 더하면 겹친다)."""

    # 지출 순액(환불 차감, 저축·투자 제외 — 음수일 수 있다)
    expense: Decimal
    # 저축·투자
    savings: Decimal
    income: Decimal
    # 붙은 거래 수(환불 제외)
    transaction_count: int
