import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.constants.payment_methods import PaymentMethod
from app.schemas.category import CategoryOut
from app.schemas.common import DbInt, KrwAmount, bounded_str, reject_explicit_nulls
from app.schemas.tag import TagName, TagNames, TagOut
from app.schemas.transaction import PaymentMethodOut

# 회차가 주말·공휴일일 때 — 그대로 / 다음 평일(자동이체) / 전 평일(월급)
HolidayRule = Literal["none", "next", "prev"]
ReminderDays = Annotated[int, Field(ge=0, le=365)]


def _validate_days_of_month(days: list[int] | None) -> list[int] | None:
    if days is None:
        return None
    if not days:
        raise ValueError("매달 적을 날짜를 하나 이상 골라 주세요.")
    if any(d < 1 or d > 31 for d in days):
        raise ValueError("매달 적을 날짜는 1~31일 중에서 골라 주세요.")
    if len(set(days)) != len(days):
        raise ValueError("매달 적을 날짜가 두 번 들어 있어요.")
    return days


class RecurringOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category_id: int
    amount: Decimal
    # 금액이 매번 다르면 amount는 예상 금액이다
    amount_varies: bool = False
    type: Literal["income", "expense"] = "expense"
    frequency: Literal["weekly", "monthly", "yearly"]
    day_of_month: int | None = None
    days_of_month: list[int] | None = None
    start_date: date
    end_date: date | None = None
    reminder_days_before: int
    next_due_date: date
    # 회차가 주말·공휴일이면 옮겨 적는 규칙과, 그래서 다음 회차가 실제로 적히는 날(옮기지 않으면 next_due_date와 같다)
    holiday_rule: HolidayRule = "none"
    next_post_date: date
    # 되살릴 수 있는 건너뛴 회차(없으면 null)
    skipped_due_date: date | None = None
    is_active: bool
    savings_product_id: int | None = None
    loan_id: int | None = None
    account_id: int | None = None
    card_id: int | None = None
    owner_user_id: uuid.UUID | None = None
    payment_method: PaymentMethodOut | None = None
    tags: list[TagOut] = []
    category: CategoryOut


class RecurringListOut(BaseModel):
    items: list[RecurringOut]
    upcoming: list[RecurringOut]


class RecurringAmountSuggestionOut(BaseModel):
    """금액이 매번 다른 반복거래의 예상 금액을 최근 실제 금액 평균으로 바꾸자는 제안."""

    recurring_id: int
    name: str
    amount: Decimal  # 지금 예상 금액
    suggested_amount: Decimal  # 최근 확인된 실제 금액 평균(원 단위)
    sample_count: int  # 평균에 쓴 건수


class RecurringCandidateOut(BaseModel):
    """매달 손으로 적고 있어 반복거래로 등록할 만한 것 — 등록 폼을 이 값으로 채운다."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    type: Literal["income", "expense"]
    category_id: int
    category_name: str
    amount: Decimal  # amount_varies면 최근 세 번 평균
    amount_varies: bool
    day_of_month: int  # 보통 적히는 날
    month_count: int  # 최근 몇 달에 적혔는지
    start_date: date  # 등록하면 처음 기록될 날(이번 달 것을 이미 적었으면 다음 달)
    card_id: int | None = None
    account_id: int | None = None
    payment_method: PaymentMethodOut | None = None
    owner_user_id: uuid.UUID | None = None
    savings_product_id: int | None = None
    loan_id: int | None = None
    tags: list[TagOut] = []


class RecurringCreateIn(BaseModel):
    name: bounded_str(150)
    category_id: DbInt
    amount: KrwAmount
    # 관리비·공과금처럼 금액이 매번 다르면 — 예상 금액으로 적고 실제 금액을 확인받는다
    amount_varies: bool = False
    type: Literal["income", "expense"] = "expense"
    frequency: Literal["weekly", "monthly", "yearly"]
    days_of_month: list[DbInt] | None = None
    start_date: date
    end_date: date | None = None
    # 0이면 끔. 알림은 31일 전까지만 보지만(RECURRING_REMINDER_MAX_DAYS) 그보다 크게 저장된 옛 값도 고칠 수 있게 넉넉히 받는다.
    reminder_days_before: ReminderDays = 3
    savings_product_id: DbInt | None = None
    loan_id: DbInt | None = None
    # 자동 생성 거래에 넘긴다. 카드를 고르면 계좌·결제수단은 카드의 결제계좌·종류로 저장한다(거래 입력과 같음).
    account_id: DbInt | None = None
    card_id: DbInt | None = None
    owner_user_id: uuid.UUID | None = None  # 쓴 사람(비우면 공통)
    payment_method: PaymentMethod | None = None
    # 자동 생성 거래에 붙일 태그 이름 — 없는 이름은 저장할 때 만든다
    tags: list[TagName] | None = TagNames
    # 시작일이 지났을 때 지난 회차도 적을지 — 기본은 오늘 이후 첫 회차부터(손으로 적어 둔 내역과 겹치지 않게)
    backfill: bool = False

    holiday_rule: HolidayRule = "none"

    _validate_days_of_month = field_validator("days_of_month")(_validate_days_of_month)


class RecurringSkipIn(BaseModel):
    # 화면이 본 회차 — 건너뛸 때는 서버의 다음 기한, 되살릴 때는 마지막으로 건너뛴 회차와 다르면 409
    due_date: date


class RecurringRecordIn(RecurringSkipIn):
    """다음 회차를 예정일 전에 실제 낸 날짜·금액으로 적는다."""

    amount: KrwAmount
    transaction_date: date


class RecurringUpdateIn(BaseModel):
    name: bounded_str(150) | None = None
    category_id: DbInt | None = None
    amount: KrwAmount | None = None
    amount_varies: bool | None = None
    type: Literal["income", "expense"] | None = None
    frequency: Literal["weekly", "monthly", "yearly"] | None = None
    days_of_month: list[DbInt] | None = None
    start_date: date | None = None
    end_date: date | None = None
    reminder_days_before: ReminderDays | None = None
    savings_product_id: DbInt | None = None
    loan_id: DbInt | None = None
    account_id: DbInt | None = None
    card_id: DbInt | None = None
    owner_user_id: uuid.UUID | None = None
    payment_method: PaymentMethod | None = None
    # 생략하거나 null이면 기존 태그 유지, []이면 모두 뗀다(칸을 모르는 옛 화면의 저장이 태그를 지우지 않게)
    tags: list[TagName] | None = TagNames
    holiday_rule: HolidayRule | None = None

    _validate_days_of_month = field_validator("days_of_month")(_validate_days_of_month)

    @model_validator(mode="before")
    @classmethod
    def _reject_nulls(cls, data):
        # null로 비울 수 있는 건 종료일·지정일(→ 시작일 기준)·저축상품·대출·결제 칸(계좌·카드·쓴 사람·결제수단)뿐
        return reject_explicit_nulls(
            data,
            {
                "name": "이름",
                "category_id": "카테고리",
                "amount": "금액",
                "amount_varies": "금액이 매번 다른지",
                "type": "수입·지출",
                "frequency": "반복 주기",
                "start_date": "시작일",
                "reminder_days_before": "미리 알림",
                "holiday_rule": "주말·공휴일 처리",
            },
        )
