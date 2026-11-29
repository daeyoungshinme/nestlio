import json
import re
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.config import threshold_order_errors
from app.schemas.common import KrwBalance

MAX_NOTIFY_RECIPIENTS = 5
# 이메일 주소 최대 길이(RFC 5321). 목록은 JSON으로 user_settings.value(String(500))에 저장되므로 그 길이도 본다.
MAX_EMAIL_LENGTH = 254
_NOTIFY_EMAILS_STORAGE_LIMIT = 500
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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

    @model_validator(mode="after")
    def _check_pair_order(self) -> "CoachingThresholdsIn":
        errors = threshold_order_errors(self.model_dump())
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
    partner_saving: bool = True
    partner_daily_spending: bool = True
    todo: bool = True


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


class SettingsOut(BaseModel):
    google_connected: bool
    notify_emails: list[str]
    coaching_thresholds: CoachingThresholdsOut
    notification_prefs: NotificationPrefsOut
    insurance_targets: InsuranceTargetsOut
    # 보장 합계가 적정 기준보다 이 %를 넘게 많으면 감액 후보(설정 화면 안내 문구용, env 설정값).
    insurance_over_coverage_tolerance_pct: float
    couple_photo_url: str | None = None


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
