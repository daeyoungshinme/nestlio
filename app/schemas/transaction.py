import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.constants.currencies import FOREIGN_CURRENCIES
from app.constants.payment_methods import PAYMENT_METHODS, PaymentMethod
from app.models.transaction import TRANSACTION_SOURCES
from app.schemas.account import AccountOut
from app.schemas.card import CardOut
from app.schemas.category import CategoryOut
from app.schemas.common import NUMERIC_14_2_MAX, DbInt, KrwAmount, TotalsOut, bounded_str
from app.schemas.savings_product import SavingsProductOut
from app.schemas.tag import TagName, TagNames, TagOut
from app.schemas.user import UserOut
from app.services.transaction_duplicate_service import DuplicateReason


def _unknown_payment_method_to_other(v: object) -> object:
    if isinstance(v, str) and v not in PAYMENT_METHODS:
        return "other"
    return v


# DB의 payment_method 컬럼은 여전히 자유텍스트 String(50)이라, 이 필드를 Literal로 좁히기 전에
# 다른 값으로 저장된 기존 거래가 있으면 응답 직렬화가 실패한다(422가 아니라 500) — 출력 전용으로
# 미지 값을 "other"로 폴백한다. 입력 검증(TransactionCreateIn 등)은 여전히 PaymentMethod로
# 엄격하게 막는다.
PaymentMethodOut = Annotated[PaymentMethod, BeforeValidator(_unknown_payment_method_to_other)]


class TransactionProjectItemOut(BaseModel):
    """거래에 붙은 지출 묶음 항목 — 배지와 폼 초기값용(합계는 `/expense-projects`)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    project_id: int
    project_name: str


ForeignCurrency = Literal[FOREIGN_CURRENCIES]
# 외화 금액 — Numeric(14,2), 0보다 커야 한다(원화 금액이 정본이라 0이면 적을 이유가 없다).
ForeignAmount = Annotated[Decimal, Field(gt=0, lt=NUMERIC_14_2_MAX, decimal_places=2)]


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: Literal["income", "expense"]
    amount: Decimal
    transaction_date: date
    description: str | None = None
    payment_method: PaymentMethodOut | None = None
    account_id: int | None = None
    savings_product_id: int | None = None
    card_id: int | None = None
    category: CategoryOut
    account: AccountOut | None = None
    card: CardOut | None = None
    savings_product: SavingsProductOut | None = None
    expense_project_item: TransactionProjectItemOut | None = None
    # 상환한 대출과 이 거래로 줄어든 원금
    loan_id: int | None = None
    loan_principal: Decimal | None = None
    user: UserOut
    owner_user_id: uuid.UUID | None = None
    # 환불은 amount가 음수인 지출이다. refund_of_id는 원 거래(CSV 환불·원 거래를 지운 환불은 null)
    refund_of_id: int | None = None
    # 이 거래에 기록된 환불 합(양수)
    refunded_amount: Decimal = Decimal("0")
    # 금액이 매번 다른 반복거래가 예상 금액으로 적었고 아직 확인하지 않음
    amount_estimated: bool = False
    # 외화로 냈으면 통화와 외화 금액(둘 다 있거나 둘 다 null). 합계는 원화 amount만 본다
    foreign_currency: ForeignCurrency | None = None
    foreign_amount: Decimal | None = None
    # 어디서 생겼나 — manual(화면 입력)·import(CSV)·recurring(반복거래 자동 생성). 가계부 "출처" 필터
    source: Literal[TRANSACTION_SOURCES] = "manual"
    # 이 거래를 적은 반복거래(자동 기록·미리 적기). 그 반복거래를 지웠으면 null
    recurring_expense_id: int | None = None
    # 이름순
    tags: list[TagOut] = []
    created_at: datetime
    updated_at: datetime


class TransactionCreateIn(BaseModel):
    # 빈 문자열("")도 0으로 받는다 — 다른 *In 스키마와 동일 (app/schemas/common.py)
    amount: KrwAmount
    type: Literal["income", "expense"]
    category_id: DbInt
    transaction_date: date
    description: bounded_str(255) | None = None
    payment_method: PaymentMethod | None = None
    account_id: DbInt | None = None
    savings_product_id: DbInt | None = None
    # 결제카드를 고르면 account_id·payment_method는 무시하고 카드의 결제계좌·종류로 저장한다
    card_id: DbInt | None = None
    # 지출 묶음 항목. 수정(PUT)에서 이 칸을 생략하면 기존 연결을 유지하고, null이면 푼다
    expense_project_item_id: DbInt | None = None
    # 상환한 대출 — 이자를 뺀 원금만큼 잔액이 준다. 수정에서 생략하면 유지, null이면 풀고 잔액을 되돌린다
    loan_id: DbInt | None = None
    owner_user_id: uuid.UUID | None = None
    # 태그 이름(없으면 만든다, 앞의 #·대소문자 무시). 수정(PUT)에서 생략하면 기존 태그 유지, []이면 모두 뗀다
    tags: list[TagName] | None = TagNames
    # 외화로 냈으면 통화와 외화 금액 — 함께 보내거나 함께 비운다. 수정(PUT)에서 둘 다 생략하면 그대로 둔다
    foreign_currency: ForeignCurrency | None = None
    foreign_amount: ForeignAmount | None = None

    @model_validator(mode="after")
    def _foreign_pair(self):
        if (self.foreign_currency is None) != (self.foreign_amount is None):
            raise ValueError("외화 통화와 외화 금액은 함께 적거나 함께 비워 주세요.")
        return self


class TransactionUpdateIn(TransactionCreateIn):
    pass


class RefundCreateIn(BaseModel):
    # 양수로 받아 서버가 음수 지출로 저장한다
    amount: KrwAmount
    transaction_date: date
    description: bounded_str(255) | None = None


class ConfirmAmountIn(BaseModel):
    amount: KrwAmount


class SplitPartIn(BaseModel):
    category_id: DbInt
    amount: KrwAmount
    # 비우면 원 거래의 메모
    description: bounded_str(255) | None = None


class SplitIn(BaseModel):
    # 화면이 본 원 거래 금액 — 그 사이 바뀌었으면 409
    original_amount: KrwAmount
    # 떼어 낼 조각. 원 거래에는 나머지가 남는다
    parts: list[SplitPartIn] = Field(min_length=1, max_length=10)


class TransactionListOut(BaseModel):
    items: list[TransactionOut]
    totals: TotalsOut
    # 기간 없이 검색해 최근 일부만 보냈다(transaction_service.SEARCH_ALL_LIMIT) — 합계는 전체 기준
    truncated: bool = False


class SkippedRowOut(BaseModel):
    line: int
    row: list[str]
    reason: str


class AutoCategorizedRowOut(BaseModel):
    line: int
    description: str
    category_name: str
    # history=과거 거래 이력, keyword=가맹점 키워드 사전, fallback=업로드 시 고른 기본 카테고리
    source: Literal["history", "keyword", "fallback"]


class MemoSuggestionOut(BaseModel):
    """거래 입력 폼의 메모 자동완성 — 예전에 쓴 메모와 그 메모로 가장 최근에 고른 카테고리."""

    description: str
    category_id: int
    count: int  # 최근 1년 그 메모로 적은 건수


class CategorySuggestionOut(BaseModel):
    """거래 입력 폼의 메모 → 카테고리 제안(`transaction_import_inference.suggest_category`)."""

    category_id: int
    category_name: str
    # history=과거 거래 이력, keyword=가맹점 키워드 사전
    source: Literal["history", "keyword"]


class MergedRowsOut(BaseModel):
    lines: list[int]
    description: str
    amount: Decimal


class UpcomingRecurringOut(BaseModel):
    """방금 적은 거래와 같은 돈 같은, 곧 자동으로 기록될 반복거래 회차."""

    recurring_id: int
    name: str
    due_date: date  # 건너뛸 때 보내는 회차(일정상의 날짜)
    post_date: date  # 그 회차가 실제로 적힐 날 — 주말·공휴일이면 옮긴 날


class ImportUpcomingRecurringOut(UpcomingRecurringOut):
    """가져온 거래(날짜·메모·금액)와 겹치는 반복거래의 다음 회차."""

    transaction_date: date
    description: str
    amount: Decimal


class ImportResultOut(BaseModel):
    created: int
    skipped: list[SkippedRowOut]
    created_ids: list[int] = []
    # 카테고리 칸이 비었거나 모르는 이름이라 메모로 추론해 채운 행
    auto_categorized: list[AutoCategorizedRowOut] = []
    # 같은 날·비슷한 메모라 금액을 합쳐 한 건으로 만든 행 묶음
    merged: list[MergedRowsOut] = []
    # 계좌 칸에 적혔지만 활성 계좌·카드와 매칭되지 않은 이름(그 행은 계좌 없이 들어감)
    unmatched_accounts: list[str] = []
    # 카드 칸에 적혔지만 활성 카드와 매칭되지 않은 이름(그 행은 카드 없이 들어감)
    unmatched_cards: list[str] = []
    # 묶음 칸에 적혔지만 진행 중인 지출 묶음 항목과 맞지 않은 이름(업로드 때 고른 항목에, 안 골랐으면 묶음 없이 들어감)
    unmatched_project_items: list[str] = []
    # 소유자 칸에 적혔지만 가구 사용자와 매칭되지 않은 이름(그 행은 소유자 없이 = 공통으로 들어감)
    unmatched_owners: list[str] = []
    # 이미 있는 거래로 판정돼 비어 있던 계좌·카드·결제수단·소유자·묶음 항목·태그(하나도 없을 때)를 채운 건수
    updated: int = 0
    # 예상 금액으로 자동 기록된 반복거래(관리비 등)에 파일의 실제 금액을 적은 건수
    confirmed: int = 0
    # 가져온 거래와 같은 돈 같은, 곧 자동으로 기록될 반복거래 회차 — 화면이 건너뛸지 묻는다
    upcoming_recurring: list[ImportUpcomingRecurringOut] = []


BULK_DELETE_MAX = 500


class BulkDeleteIn(BaseModel):
    # 한 요청이 지울 수 있는 상한 — 무제한이면 요청이 길어져 타임아웃된다. CSV 가져오기 되돌리기는 이보다 많을 수 있어
    # 화면(api/transactions.ts의 BULK_DELETE_MAX — 같은 값)이 나눠 보낸다.
    ids: list[DbInt] = Field(max_length=BULK_DELETE_MAX)


class BulkDeleteResultOut(BaseModel):
    deleted: int
    failed: list[int]
    # 지운 거래에 연결돼 함께 지운 환불 수 — 이것들은 지운 거래 목록에서 되살릴 수 있다
    refunds_deleted: int


class BulkEditIn(BaseModel):
    """거래 여러 건의 카테고리·쓴 사람·결제를 한꺼번에 바꾼다. 보낸 칸만 바뀐다."""

    transaction_ids: list[DbInt] = Field(min_length=1, max_length=BULK_DELETE_MAX)
    # 생략·null이면 그대로
    category_id: DbInt | None = None
    # 생략하면 그대로, null이면 공통
    owner_user_id: uuid.UUID | None = None
    # 결제 — 카드나 계좌 중 하나만. 카드를 고르면 계좌·결제수단은 그 카드의 결제계좌·종류로, 계좌를 고르면 카드는 떼어진다
    card_id: DbInt | None = None
    account_id: DbInt | None = None

    def changes(self) -> dict:
        picked = {key: getattr(self, key) for key in ("category_id", "card_id", "account_id")}
        changes = {key: value for key, value in picked.items() if value is not None}
        if "owner_user_id" in self.model_fields_set:
            changes["owner_user_id"] = self.owner_user_id
        return changes

    @model_validator(mode="after")
    def _pick_something(self):
        if not self.changes():
            raise ValueError("바꿀 항목을 골라 주세요.")
        if self.card_id is not None and self.account_id is not None:
            raise ValueError("카드와 계좌는 하나만 고를 수 있습니다.")
        return self


class BulkEditOut(BaseModel):
    # 실제로 바뀐 거래 수(이미 그 값이던 거래와 따라간 환불은 세지 않는다)
    updated: int


class DuplicatePairOut(BaseModel):
    """두 번 적은 것 같은 거래 쌍(구분·금액이 같다). first가 날짜가 앞선 쪽."""

    model_config = ConfigDict(from_attributes=True)

    # imported=가져온 내역과 겹침, recurring=반복거래와 겹침, both_recorded=두 사람이 각자 적음, similar_memo=비슷한 메모로 두 번
    reason: DuplicateReason
    first: TransactionOut
    second: TransactionOut


class DuplicateListOut(BaseModel):
    # 최근 날짜부터 일부만 — 정리하면 다음 쌍이 이어서 나온다
    pairs: list[DuplicatePairOut]
    total: int


class DuplicateDismissIn(BaseModel):
    first_id: DbInt
    second_id: DbInt


class DeletedTransactionOut(BaseModel):
    """되돌릴 수 있는 지운 거래(스냅샷 요약). id = 지운 거래의 id(되돌리면 같은 id로 다시 생긴다)."""

    id: int
    deleted_at: datetime
    deleted_by_name: str | None
    transaction_date: date
    type: Literal["income", "expense"]
    amount: Decimal
    description: str | None
    category_name: str | None


class TransactionRestoreOut(BaseModel):
    transaction: TransactionOut
    # 없어졌거나 비활성이라 비우고 되돌린 참조(계좌·저축상품·결제카드) 안내
    warnings: list[str]
