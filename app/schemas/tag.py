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


class TagRenameIn(BaseModel):
    name: TagName


class TagMergeIn(BaseModel):
    # 이 태그로 합친다 — 원래 태그는 지워진다
    target_id: DbInt
