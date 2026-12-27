import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from app.models.gift_record import GIFT_MEMO_MAX_LENGTH, PERSON_NAME_MAX_LENGTH, RELATION_MAX_LENGTH
from app.schemas.common import DbInt, KrwAmount

GiftDirection = Literal["given", "received"]
GiftEventKind = Literal["wedding", "funeral", "first_birthday", "other"]


def _blank_to_none(v: object) -> object:
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PERSON_NAME_MAX_LENGTH)]
# 빈 칸(공백만)은 null — 길이 검사는 문자열일 때만
Relation = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=RELATION_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
]
GiftMemo = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=GIFT_MEMO_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
]
GiftAmount = Annotated[KrwAmount, Field(gt=0)]


class GiftBaseIn(BaseModel):
    direction: GiftDirection
    person_name: PersonName
    relation: Relation = None
    event_kind: GiftEventKind
    event_date: date
    amount: GiftAmount
    side_user_id: uuid.UUID | None = None
    memo: GiftMemo = None


class GiftCreateIn(GiftBaseIn):
    # 낸 돈만: 이미 적은 지출과 잇거나(transaction_id) 지출을 새로 적어 잇는다(record_transaction — category_id를 비우면 경조사비)
    transaction_id: DbInt | None = None
    record_transaction: bool = False
    category_id: DbInt | None = None


class GiftUpdateIn(GiftBaseIn):
    # 생략하면 연결 유지, null이면 연결 해제(라우터가 model_fields_set으로 가른다)
    transaction_id: DbInt | None = None


# 받은 명단 한꺼번에 넣기 — 화면(utils/giftPaste.ts의 GIFT_BULK_MAX)과 같은 값
GIFT_BULK_MAX = 500


class GiftBulkRowIn(BaseModel):
    person_name: PersonName
    amount: GiftAmount
    relation: Relation = None
    memo: GiftMemo = None


class GiftBulkIn(BaseModel):
    """결혼식 뒤 축의금 명단처럼 받은 돈 여러 건 — 행사·날짜·누구 쪽 손님은 모든 줄에 같다."""

    event_kind: GiftEventKind
    event_date: date
    side_user_id: uuid.UUID | None = None
    rows: list[GiftBulkRowIn] = Field(min_length=1, max_length=GIFT_BULK_MAX)


class GiftBulkOut(BaseModel):
    created: int
    total_amount: Decimal


class GiftOut(BaseModel):
    id: int
    direction: GiftDirection
    person_name: str
    relation: str | None
    event_kind: GiftEventKind
    event_date: date
    amount: Decimal
    side_user_id: uuid.UUID | None
    memo: str | None
    transaction_id: int | None
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class GiftPersonOut(BaseModel):
    """사람별 합 — `balance`는 받은 합 − 낸 합(양수면 받은 만큼 아직 덜 돌려드림)."""

    name: str
    relation: str | None
    given_total: Decimal
    received_total: Decimal
    given_count: int
    received_count: int
    balance: Decimal
    last_event_date: date


class GiftPendingEventOut(BaseModel):
    """지난 경조사 일정 중 장부에 낸 돈이 아직 없는 것 — 합계는 그 사람의 지금까지 기록 전부."""

    event_id: int
    title: str
    date: date
    person_name: str
    event_kind: GiftEventKind
    given_total: Decimal
    received_total: Decimal
    # 그 사람에게 마지막으로 받은 금액(없으면 null) — 낸 돈 폼이 "지난번 받은 만큼"으로 미리 채운다
    last_received_amount: Decimal | None = None


class GiftHistoryOut(BaseModel):
    name: str
    given_total: Decimal
    received_total: Decimal
    records: list[GiftOut]
