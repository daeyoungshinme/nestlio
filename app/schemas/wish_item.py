import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.constants.payment_methods import PaymentMethod
from app.models.wish_item import WISH_MEMO_MAX_LENGTH, WISH_NAME_MAX_LENGTH, WISH_URL_MAX_LENGTH
from app.schemas.common import DbInt, KrwAmount

WishPriority = Literal["high", "normal", "low"]
WishStatus = Literal["open", "bought", "dropped"]
WishVote = Literal["like", "rethink"]


def _blank_to_none(v: object) -> object:
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


WishName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=WISH_NAME_MAX_LENGTH)]


def _web_url(v: str | None) -> str | None:
    # 화면이 링크(<a href>)로 그린다 — javascript: 같은 값을 막는다
    if v is not None and not v.lower().startswith(("http://", "https://")):
        raise ValueError("링크는 http:// 또는 https://로 시작해야 해요.")
    return v


# 빈 칸(공백만)은 null — 길이 검사는 문자열일 때만
WishUrl = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=WISH_URL_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
    AfterValidator(_web_url),
]
WishMemo = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=WISH_MEMO_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
]
WishPrice = Annotated[KrwAmount, Field(gt=0)]


class WishItemIn(BaseModel):
    name: WishName
    price: WishPrice
    priority: WishPriority = "normal"
    url: WishUrl = None
    memo: WishMemo = None


class WishVoteIn(BaseModel):
    # 지금 남긴 의견과 같으면 지운다(다시 누르면 취소)
    vote: WishVote


class WishBuyIn(BaseModel):
    """샀어요 — 가계부에도 적으면(기본) 지출 거래를 만들어 잇는다. 적지 않으면 산 날만 남긴다."""

    record_transaction: bool = True
    amount: WishPrice
    bought_at: date
    category_id: DbInt | None = None
    account_id: DbInt | None = None
    card_id: DbInt | None = None
    payment_method: PaymentMethod | None = None
    # 쓴 사람 — null이면 공통 지출
    owner_user_id: uuid.UUID | None = None


class WishVoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    vote: WishVote
    updated_at: datetime


class WishItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    priority: WishPriority
    url: str | None
    memo: str | None
    status: WishStatus
    bought_at: date | None
    transaction_id: int | None
    goal_id: int | None
    created_by_id: uuid.UUID
    created_at: datetime
    votes: list[WishVoteOut]


class WishListOut(BaseModel):
    """열린 것(우선순위 → 올린 순), 산 것(최근 산 순), 접은 것(최근 접은 순)과 열린 것을 모두 살 때 드는 돈."""

    open: list[WishItemOut]
    bought: list[WishItemOut]
    dropped: list[WishItemOut]
    open_total: Decimal
