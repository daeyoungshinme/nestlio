import logging
import os
from collections.abc import Mapping
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


# (warn/info, critical, 표시 이름). 저축률·목표 페이스·저축 실행률은 "낮을수록 나쁨", 나머지는 "높을수록 나쁨".
_LOWER_IS_WORSE_PAIRS = (
    ("savings_rate_warn", "savings_rate_critical", "저축률"),
    ("goal_pace_info_pct", "goal_pace_critical_pct", "목표 페이스"),
    ("savings_execution_warn_pct", "savings_execution_critical_pct", "저축 실행률"),
)
_HIGHER_IS_WORSE_PAIRS = (
    ("fixed_cost_ratio_warn", "fixed_cost_ratio_critical", "고정비율"),
    ("budget_warn_pct", "budget_critical_pct", "예산"),
)
# (최소, 목표, 표시 이름) — 최소가 목표보다 작아야 한다.
_MIN_BELOW_TARGET_PAIRS = (("emergency_fund_min_months", "emergency_fund_target_months", "비상금 개월"),)


def threshold_order_errors(values: Mapping[str, float]) -> list[str]:
    """warn/critical 쌍의 방향 위반 문구 목록. `values`에 둘 다 있는 쌍만 검사한다 —
    env 기본값(`Settings`)과 설정 화면 입력(`CoachingThresholdsIn`)이 같은 규칙을 쓴다."""
    errors = []
    for warn, crit, label in _LOWER_IS_WORSE_PAIRS:
        if warn in values and crit in values and not values[warn] > values[crit]:
            errors.append(f"{label}은(는) 경고 값이 위험 값보다 커야 합니다.")
    for warn, crit, label in _HIGHER_IS_WORSE_PAIRS:
        if warn in values and crit in values and not values[warn] < values[crit]:
            errors.append(f"{label}은(는) 경고 값이 위험 값보다 작아야 합니다.")
    for low, target, label in _MIN_BELOW_TARGET_PAIRS:
        if low in values and target in values and not values[low] < values[target]:
            errors.append(f"{label}은(는) 최소 값이 목표 값보다 작아야 합니다.")
    return errors


# 읽을 .env 경로 — 테스트는 빈 값으로 꺼서(tests/conftest.py) 로컬 .env의 임계값·CORS 같은 값에 결과가 흔들리지 않게 한다.
_ENV_FILE = os.environ.get("NESTLIO_ENV_FILE", ".env") or None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # "production"이면 시크릿 누락을 경고가 아니라 RuntimeError로 올린다(fail-fast). Render는
    # 컨테이너에 RENDER 환경변수를 항상 넣으므로 그것도 production 신호로 본다(is_production).
    app_env: str = "development"
    # 앱 로그 레벨(app/logging_config.py) — 대문자만(오타면 부팅 실패)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = "sqlite:///./data/app.db"

    # Supabase Auth (growlio와 같은 프로젝트를 공유 — JWKS로 로그인 토큰 검증에만 사용)
    supabase_project_url: str = ""
    # 부부 사진·주간 전체 백업(backups/)용 Supabase Storage — 서비스 롤 키는 백엔드가 버킷에 직접 업/다운로드할 때만
    # 사용. 비면 사진은 "없음", 주간 백업 잡은 실패로 기록된다. 버킷은 반드시 비공개.
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "nestlio-media"

    notify_email_to: str = "you@example.com"

    # 백엔드를 다른 오리진에서 직접 부를 때만 필요하다(개발은 Vite 프록시, 운영은 정적 프론트 rewrite라 같은 오리진)
    cors_origins: list[str] = ["http://localhost:5273"]

    # 프론트엔드 SPA의 오리진 (초대 이메일에 넣을 가입 링크 조립용)
    app_base_url: str = "http://localhost:5273"

    # growlio(자산관리, 별도 서비스) 백엔드 — 계좌·부동산 잔액 동기화, 저축·투자 거래 반영,
    # 재무목표 프리필용 API 호출. 비어 있으면 growlio 연동 기능 전체를 비활성화한다.
    growlio_api_base_url: str = ""

    savings_rate_warn: float = 20
    savings_rate_critical: float = 10
    fixed_cost_ratio_warn: float = 40
    fixed_cost_ratio_critical: float = 50
    budget_warn_pct: float = 90
    budget_critical_pct: float = 100
    discretionary_ratio_warn: float = 15
    debt_ratio_warn: float = 30

    # 코칭엔진 나머지 임계값 (coaching_engine.py에 하드코딩돼 있던 것 — 뜻은 그 파일 상단 주석 참고)
    emergency_fund_min_months: int = 3
    emergency_fund_target_months: int = 6
    goal_pace_critical_pct: float = 70
    goal_pace_info_pct: float = 100
    savings_execution_critical_pct: float = 50
    savings_execution_warn_pct: float = 80
    variable_trend_flag_pct: float = 20
    category_benchmark_top_n: int = 2
    # 평소보다 큰 지출 알림(big_expense_service) — 그 카테고리 최근 6개월 한 번 금액 중앙값의 몇 배 이상이고 최소 금액
    # 이상이면 배우자 알림함에 남긴다. 비교할 거래가 적은 카테고리는 절대 금액 하나로만 본다. 설정 화면에서 바꾼다.
    big_expense_multiplier: float = 3
    big_expense_min_amount: int = 100_000
    big_expense_no_history_amount: int = 500_000

    # 표준 카테고리(app/constants/benchmark_groups.py)별 "일반적인 2인 가구" 지출 가이드라인.
    # 통계청 등 공식 통계 연동이 아니라 통상적으로 통용되는 참고 비율(소득 대비 %)이며,
    # 설정 화면(coaching_settings_service)에서 부부가 직접 조정할 수 있다.
    benchmark_food_warn_pct: float = 15
    benchmark_housing_warn_pct: float = 28
    benchmark_communication_warn_pct: float = 5
    benchmark_transport_warn_pct: float = 10
    benchmark_leisure_warn_pct: float = 10
    benchmark_healthcare_warn_pct: float = 6
    benchmark_education_warn_pct: float = 10
    benchmark_insurance_warn_pct: float = 8

    # 절감 점검(spending_review_service) — 뜻은 그 파일 상단 주석 참고
    spending_review_lookback_months: int = 6
    chronic_overrun_months: int = 3
    recurring_detect_window_months: int = 4
    recurring_detect_min_months: int = 3
    recurring_detect_tolerance_pct: float = 10
    price_increase_min_pct: float = 5
    price_increase_min_prior_months: int = 3
    price_increase_stable_pct: float = 3
    small_spend_max_amount: int = 15000
    small_spend_min_count: int = 8
    small_spend_cut_pct: float = 30
    upcoming_expense_min_amount: int = 50000  # 다가오는 큰 지출(upcoming_expense_service)로 볼 최소 금액
    # 보험 점검(insurance_review_service)
    insurance_renewal_notice_days: int = 90
    auto_insurance_renewal_notice_days: int = 45
    savings_maturity_alert_days: int = 30  # 예적금 만기 며칠 전에 알릴지
    loan_maturity_alert_months: int = 3  # 한꺼번에 갚을 대출의 만기 몇 달 전에 처음 알릴지
    insurance_renewal_alert_days: int = 30  # 알림함·메일로 한 번 알리는 시점(위 둘은 점검 화면에 보이는 기간)
    insurance_payment_ending_months: int = 12
    insurance_unregistered_tolerance_pct: float = 10
    # 보험료 카테고리 실제 지출 평균 기간(연납·비정기 납입이 섞여 길게)과 소득 대비 비율의 소득 평균 기간
    insurance_premium_lookback_months: int = 12
    insurance_income_lookback_months: int = 3
    insurance_top_riders: int = 5
    # 적정 가입금액 기본값(원, 입원일당은 1일 금액) — 통상 가이드 수준이며 부부가 설정에서 바꾼다(insurance_target_service).
    # 0이면 기준 없음. 합계가 기준 × (1 + tolerance%)를 넘으면 보장 과다(감액 후보).
    insurance_target_cancer: int = 30_000_000
    insurance_target_stroke: int = 20_000_000
    insurance_target_heart: int = 20_000_000
    insurance_target_hospitalization: int = 30_000
    insurance_target_death: int = 100_000_000
    insurance_target_disability: int = 100_000_000
    insurance_over_coverage_tolerance_pct: float = 20
    insurance_renewable_rider_share_pct: float = 50

    max_upload_size_mb: int = 5

    # /internal/jobs/* 엔드포인트 인증용 공유 시크릿 (주 트리거 Supabase pg_cron·예비 GitHub Actions가 함께 쓴다)
    internal_job_secret: str = ""

    # Google OAuth (Gmail 알림 메일 발송 전용, scripts/google_auth_setup.py에서 사용)
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""

    @property
    def max_upload_bytes(self) -> int:
        """업로드 상한(바이트) — 사진·CSV 공통. 라우터는 이 값 + 1바이트까지만 읽어 넘긴다(통째로 read() 금지)."""
        return int(self.max_upload_size_mb * 1024 * 1024)

    # 코칭 임계값은 0-100 % 범위여야 하고, warn/critical 쌍은 방향이 맞아야 한다(threshold_order_errors).
    # 설정 화면에서 조정 가능한 값이지만 여기 기본값의 오타는 부팅 시점에 잡는다.
    @model_validator(mode="after")
    def _validate_thresholds(self) -> "Settings":
        pct_fields = [
            name
            for name in self.__class__.model_fields
            if name.endswith(("_warn", "_critical", "_pct"))
        ]
        for name in pct_fields:
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise ValueError(f"{name}={value} — 코칭 임계값은 0-100 범위여야 합니다.")
        errors = threshold_order_errors({name: getattr(self, name) for name in pct_fields})
        if errors:
            raise ValueError(" ".join(errors))
        return self


# .env.example가 그대로 복사됐을 때 조용히 "연동 죽은 채로" 부팅되는 것을 막기 위한 시동 검증.
_PLACEHOLDERS = {
    "supabase_project_url": "https://xyzabc.supabase.co",
    "supabase_service_role_key": "your-supabase-service-role-key",
    "internal_job_secret": "change-me-to-a-random-secret",
    "google_oauth_client_id": "your-google-oauth-client-id",
    "google_oauth_client_secret": "your-google-oauth-client-secret",
    "notify_email_to": "you@example.com",
}

# 이게 비어 있거나 플레이스홀더면 앱이 정상 동작할 수 없다 — 운영에서는 fail-fast한다.
_REQUIRED_IN_PROD = ("supabase_project_url", "internal_job_secret")


def is_production(s: "Settings") -> bool:
    return s.app_env.lower() == "production" or os.getenv("RENDER") is not None


def _placeholder_or_empty(s: "Settings", key: str) -> bool:
    value = getattr(s, key)
    return not value or value == _PLACEHOLDERS.get(key)


def validate_startup(s: "Settings") -> None:
    """비어 있으면 앱이 못 도는 설정을 부팅 시점에 검사한다. 운영에서는 RuntimeError로
    fail-fast, 개발/CI에서는 경고만."""
    on_default_db = s.database_url == Settings.model_fields["database_url"].default

    if is_production(s):
        problems = []
        if on_default_db:
            problems.append("DATABASE_URL (로컬 SQLite로 폴백 중 — Render 디스크는 휘발성)")
        problems += [key.upper() for key in _REQUIRED_IN_PROD if _placeholder_or_empty(s, key)]
        if problems:
            raise RuntimeError(
                "운영 환경(app_env=production 또는 RENDER)인데 필수 설정이 비었습니다: " + ", ".join(problems)
            )
        stale = sorted(k.upper() for k in _PLACEHOLDERS if _placeholder_or_empty(s, k))
        if stale:
            logger.warning("운영 환경에서 다음 연동 설정이 비어 있어 동작하지 않습니다: %s", ", ".join(stale))
        return

    if on_default_db:
        # 모델·마이그레이션이 household 스키마를 써서 SQLite 폴백은 실제 쿼리에서 실패한다 —
        # 기본값은 DATABASE_URL 없이도 import가 되도록(CI·스크립트) 남겨둔 것일 뿐이다.
        logger.warning(
            "DATABASE_URL 미설정 — 기본값(%s)은 household 스키마 때문에 실제로 동작하지 않습니다. "
            "로컬 개발도 Supabase Postgres DATABASE_URL이 필요합니다.",
            s.database_url,
        )
    if _placeholder_or_empty(s, "internal_job_secret"):
        logger.warning(
            "INTERNAL_JOB_SECRET이 플레이스홀더/미설정입니다 — /internal/jobs/*가 알려진 시크릿으로 노출됩니다."
        )


settings = Settings()
validate_startup(settings)
