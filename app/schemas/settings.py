import json
import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import threshold_order_errors
from app.schemas.common import KrwAmount, KrwBalance

MAX_NOTIFY_RECIPIENTS = 5
# 이메일 주소 최대 길이(RFC 5321). 목록은 JSON으로 user_settings.value(String(500))에 저장되므로 그 길이도 본다.
MAX_EMAIL_LENGTH = 254
_NOTIFY_EMAILS_STORAGE_LIMIT = 500
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# 큰 지출 알림 금액 칸의 상한(원) — 화면 `BIG_EXPENSE_AMOUNT_MAX`와 같다.
BIG_EXPENSE_AMOUNT_MAX = 100_000_000


class CoachingThresholdsOut(BaseModel):
    savings_rate_warn: float
    savings_rate_critical: float
    fixed_cost_ratio_warn: float
    fixed_cost_ratio_critical: float
    budget_warn_pct: float
    budget_critical_pct: float
    discretionary_ratio_warn: float
    debt_ratio_warn: float
    benchmark_food_warn_pct: float
    benchmark_housing_warn_pct: float
    benchmark_communication_warn_pct: float
    benchmark_transport_warn_pct: float
    benchmark_leisure_warn_pct: float
    benchmark_healthcare_warn_pct: float
    benchmark_education_warn_pct: float
    benchmark_insurance_warn_pct: float
    variable_trend_flag_pct: float
    goal_pace_info_pct: float
    goal_pace_critical_pct: float
    savings_execution_warn_pct: float
    savings_execution_critical_pct: float
    emergency_fund_min_months: int
    emergency_fund_target_months: int
    big_expense_multiplier: float
    big_expense_min_amount: int
    big_expense_no_history_amount: int


class CoachingThresholdsIn(BaseModel):
    savings_rate_warn: float = Field(ge=0, le=100)
    savings_rate_critical: float = Field(ge=0, le=100)
    fixed_cost_ratio_warn: float = Field(ge=0, le=100)
    fixed_cost_ratio_critical: float = Field(ge=0, le=100)
    budget_warn_pct: float = Field(ge=0, le=100)
    budget_critical_pct: float = Field(ge=0, le=100)
    discretionary_ratio_warn: float = Field(ge=0, le=100)
    debt_ratio_warn: float = Field(ge=0, le=100)
    benchmark_food_warn_pct: float = Field(ge=0, le=100)
    benchmark_housing_warn_pct: float = Field(ge=0, le=100)
    benchmark_communication_warn_pct: float = Field(ge=0, le=100)
    benchmark_transport_warn_pct: float = Field(ge=0, le=100)
    benchmark_leisure_warn_pct: float = Field(ge=0, le=100)
    benchmark_healthcare_warn_pct: float = Field(ge=0, le=100)
    benchmark_education_warn_pct: float = Field(ge=0, le=100)
    benchmark_insurance_warn_pct: float = Field(ge=0, le=100)
    # 아래는 나중에 더한 칸이라 생략할 수 있다(생략하면 저장값 유지) — 배포 직후 옛 화면이 16칸만 보내도 422가 나지 않게.
    variable_trend_flag_pct: float | None = Field(default=None, ge=0, le=100)
    goal_pace_info_pct: float | None = Field(default=None, ge=0, le=100)
    goal_pace_critical_pct: float | None = Field(default=None, ge=0, le=100)
    savings_execution_warn_pct: float | None = Field(default=None, ge=0, le=100)
    savings_execution_critical_pct: float | None = Field(default=None, ge=0, le=100)
    emergency_fund_min_months: int | None = Field(default=None, ge=1, le=24)
    emergency_fund_target_months: int | None = Field(default=None, ge=1, le=24)
    big_expense_multiplier: float | None = Field(default=None, ge=1.5, le=20)
    big_expense_min_amount: int | None = Field(default=None, ge=0, le=BIG_EXPENSE_AMOUNT_MAX)
    big_expense_no_history_amount: int | None = Field(default=None, ge=0, le=BIG_EXPENSE_AMOUNT_MAX)

    @model_validator(mode="after")
    def _check_pair_order(self) -> "CoachingThresholdsIn":
        errors = threshold_order_errors(self.model_dump(exclude_none=True))
        if errors:
            raise ValueError(" ".join(errors))
        return self


class NotificationPrefsOut(BaseModel):
    email_weekly: bool
    email_monthly: bool
    threshold_alert: bool
    goal_milestone: bool
    challenge_success: bool
    event_reminder: bool
    savings_pace_reminder: bool = True
    settlement_reminder: bool = True
    insurance_renewal: bool = True
    recurring_reminder: bool = True
    savings_maturity: bool = True
    loan_maturity: bool = True
    low_balance: bool = True
    deduction_deadline: bool = True
    partner_saving: bool = True
    partner_daily_spending: bool = True
    todo: bool = True
    transaction_question: bool = True
    big_expense: bool = True
    gift_event_upcoming: bool = True
    wish_item: bool = True


class NotificationPrefsIn(NotificationPrefsOut):
    pass


class InsuranceTargetsOut(BaseModel):
    """정액 보장별 적정 가입금액(원, 입원일당은 1일 금액). 0이면 기준 없음 — app/constants/insurance.py TARGETED_COVERAGES."""

    cancer: Decimal
    stroke: Decimal
    heart: Decimal
    hospitalization: Decimal
    death: Decimal
    disability: Decimal


class InsuranceTargetsIn(BaseModel):
    cancer: KrwBalance
    stroke: KrwBalance
    heart: KrwBalance
    hospitalization: KrwBalance
    death: KrwBalance
    disability: KrwBalance


# 홈에서 숨길 수 있는 카드 — home_layout_service.HOME_CARD_IDS와 같은 값(tests/test_home_layout_service.py가 대조).
HomeCardId = Literal[
    "retrospective",
    "settlement",
    "questions",
    "gift_followup",
    "low_balance",
    "maturity",
    "card_target",
    "upcoming_expense",
    "month_close",
    "today_schedule",
    "todos",
    "allowance",
    "coaching",
    "review_links",
]


class SettingsOut(BaseModel):
    google_connected: bool
    notify_emails: list[str]
    coaching_thresholds: CoachingThresholdsOut
    notification_prefs: NotificationPrefsOut
    insurance_targets: InsuranceTargetsOut
    # 보장 합계가 적정 기준보다 이 %를 넘게 많으면 감액 후보(설정 화면 안내 문구용, env 설정값).
    insurance_over_coverage_tolerance_pct: float
    couple_photo_url: str | None = None
    # 요청한 사람이 홈에서 숨긴 카드(home_layout_service — 사람마다 다르다).
    home_hidden_cards: list[HomeCardId] = []


class HomeCardsIn(BaseModel):
    hidden: list[HomeCardId] = Field(max_length=20)


class NotifyEmailsIn(BaseModel):
    emails: list[str] = Field(min_length=1, max_length=MAX_NOTIFY_RECIPIENTS)

    @field_validator("emails")
    @classmethod
    def _normalize(cls, emails: list[str]) -> list[str]:
        normalized: dict[str, None] = {}
        for raw in emails:
            email = raw.strip().lower()
            if len(email) > MAX_EMAIL_LENGTH or not _EMAIL_RE.match(email):
                raise ValueError(f"'{raw[:50]}'는 올바른 이메일 형식이 아닙니다.")
            normalized.setdefault(email, None)
        result = list(normalized)
        if len(json.dumps(result)) > _NOTIFY_EMAILS_STORAGE_LIMIT:
            raise ValueError("수신자 이메일이 너무 깁니다. 수신자를 줄여 주세요.")
        return result


class TestEmailResultOut(BaseModel):
    sent: bool
    message: str


class AllowanceOut(BaseModel):
    """사람별 월 용돈액(0 = 용돈 예산 안 씀). allowance_service 참고."""

    user_id: uuid.UUID
    display_name: str
    amount: Decimal
    # 남은 용돈(넘쳤으면 모자란 만큼)을 다음 달 용돈에 더한다
    rollover: bool


class AllowanceItemIn(BaseModel):
    user_id: uuid.UUID
    amount: KrwAmount
    # 생략하면 그대로
    rollover: bool | None = None


class AllowancesIn(BaseModel):
    items: list[AllowanceItemIn] = Field(max_length=2)


class AllowanceStatusOut(BaseModel):
    """그 달 용돈 대비 실적 — 쓴 돈은 그 사람이 쓴(owner) 변동·비정기 지출(공통·고정비·저축 제외)."""

    user_id: uuid.UUID
    display_name: str
    # 이번 달 용돈 — 이월을 켰으면 정한 용돈 + 이월액(0원 아래로 안 내려감)
    allowance: Decimal
    # 설정에서 정한 월 용돈
    base_allowance: Decimal
    # 지난달에서 넘어온 금액(남았으면 +, 넘쳤으면 −). 이월을 끈 사람은 null
    carried: Decimal | None
    spent: Decimal
    remaining: Decimal
    pct: float
    status: Literal["ok", "warn", "critical"]


class JobStatusOut(BaseModel):
    """예약 작업 하나의 마지막 실행 기록(`GET /settings/jobs`) — 한 번도 돌지 않았으면 시각이 전부 None."""

    job_name: str
    last_started_at: datetime | None
    last_succeeded_at: datetime | None
    last_failed_at: datetime | None
    last_error: str | None
    # 마지막 성공 뒤 연달아 실패한 횟수(성공하면 0)
    consecutive_failures: int


class ErrorEventOut(BaseModel):
    """처리 안 된 서버 오류·실패한 예약 작업 한 종류(`GET /settings/errors`) — 같은 자리·같은 예외는 한 행에 횟수만."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    error_type: str
    last_message: str
    last_request_id: str | None
    count: int
    first_seen_at: datetime
    last_seen_at: datetime
