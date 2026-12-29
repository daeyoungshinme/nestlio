
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.config import is_production, settings
from app.database import get_db
from app.dependencies import get_bearer_token, get_current_user
from app.models.user import User
from app.scheduler import runner
from app.schemas.card_deduction import CardDeductionOut
from app.schemas.common import PLAN_YEAR_MAX, PLAN_YEAR_MIN, YearMonth
from app.schemas.dashboard import (
    DashboardBootstrapOut,
    DashboardOut,
    LowBalanceOut,
    MonthCloseOut,
    MonthlyRetrospectiveOut,
    MonthOutlookOut,
    MonthPaceOut,
    NoSpendOut,
    UpcomingExpensesOut,
    WeekBudgetOut,
)
from app.schemas.housing_deduction import HousingDeductionOut
from app.schemas.medical_credit import MedicalCreditOut
from app.schemas.pension_credit import PensionCreditOut
from app.schemas.settings import AllowanceStatusOut
from app.schemas.tax_simplified import TaxSimplifiedOut
from app.services import (
    allowance_service,
    balance_forecast_service,
    card_deduction_service,
    dashboard_service,
    housing_deduction_service,
    medical_credit_service,
    month_close_service,
    month_outlook_service,
    month_pace_service,
    net_worth_service,
    no_spend_service,
    pension_credit_service,
    tax_simplified_service,
    upcoming_expense_service,
    week_budget_service,
)
from app.utils.dates import now_kst, today_kst, year_month_str

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def dashboard(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return dashboard_service.build(db, year_month=year_month, today=today_kst())


@router.get("/bootstrap", response_model=DashboardBootstrapOut)
def dashboard_bootstrap(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    user: User = Depends(get_current_user),
):
    """대시보드 첫 화면 묶음 조회(dashboard_service.bootstrap) — GET /net-worth와 같은 기회주의적 growlio 후크도 건다.
    마지막으로 밀린 예약 작업을 따라잡는다 — 운영에서만. 로컬 개발 서버는 운영 DB를 공유해 머지 안 된 코드로 메일·거래를
    만들 수 있다. 따라잡을 잡이 있으면 `catch_up_scheduled`로 알려 화면이 잠시 뒤 다시 받게 한다(응답 뒤에 만든 반복거래가
    남은 돈·월 흐름에 바로 안 보인다)."""
    net_worth_service.schedule_background_refresh(background_tasks, bearer_token, user.id, now=now_kst())
    catch_up = is_production(settings) and runner.catch_up_pending()
    if catch_up:
        background_tasks.add_task(runner.catch_up_best_effort)
    return dashboard_service.bootstrap(db, today_kst(), user.id, now=now_kst(), catch_up_scheduled=catch_up)


@router.get("/allowance-status", response_model=list[AllowanceStatusOut])
def allowance_status(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """용돈을 정한 사람마다 그 달 용돈 대비 실적(기본 이번 달). 용돈을 아무도 안 정했으면 빈 목록."""
    return allowance_service.month_status(db, year_month or year_month_str(today_kst()))


@router.get("/month-outlook", response_model=MonthOutlookOut)
def month_outlook(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """이번 달 앞으로 쓸 수 있는 돈(오늘 기준, 이번 달만)."""
    return month_outlook_service.build(db, today_kst())


@router.get("/month-pace", response_model=MonthPaceOut | None)
def month_pace(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """지난달 같은 날까지와 견준 이번 달 생활비(월초 이틀·지난달 기록 없으면 null)."""
    return month_pace_service.build(db, today_kst())


@router.get("/week-budget", response_model=WeekBudgetOut | None)
def week_budget(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """이번 주 생활비 — 이번 달 변동비 예산(계획, 없으면 직전 3개월 평균)의 이번 주 몫과 남은 돈(둘 다 없으면 null)."""
    return week_budget_service.build(db, today_kst())


@router.get("/no-spend", response_model=NoSpendOut)
def no_spend(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """그 달(기본 이번 달) 생활비를 안 쓴 날 — 홈 "이번 달 흐름" 한 줄과 가계부 달력 표시."""
    today = today_kst()
    return no_spend_service.build(db, year_month or year_month_str(today), today=today)


@router.get("/low-balance", response_model=list[LowBalanceOut])
def low_balance(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """일주일 안에 나갈 돈 때문에 모자라게 될 통장(빠른 날짜 순)."""
    return balance_forecast_service.build(db, today_kst())


@router.get("/upcoming-expenses", response_model=UpcomingExpensesOut)
def upcoming_expenses(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """다음 달부터 석 달 안에 올 큰 비정기 지출(계획·매년 반복거래·작년 같은 달)."""
    return upcoming_expense_service.build(db, today_kst())


@router.get("/card-deduction", response_model=CardDeductionOut)
def card_deduction(
    year: Annotated[int, Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """연말정산 카드 공제 점검 — 카드 명의자별 사용 누계와 예상 공제액(추정)."""
    return card_deduction_service.build(db, year, today_kst())


@router.get("/pension-credit", response_model=PensionCreditOut)
def pension_credit(
    year: Annotated[int, Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """연금저축·IRP 세액공제 점검 — 명의자별 납입액과 한도까지 남은 금액(추정)."""
    return pension_credit_service.build(db, year, today_kst())


@router.get("/housing-deduction", response_model=HousingDeductionOut)
def housing_deduction(
    year: Annotated[int, Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """청약저축 납입액·전세대출 원리금 상환액 소득공제 점검 — 명의자별 예상 공제액(추정)."""
    return housing_deduction_service.build(db, year, today_kst())


@router.get("/medical-credit", response_model=MedicalCreditOut)
def medical_credit(
    year: Annotated[int, Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """의료비 세액공제 점검 — 낸 사람별 총급여 3% 문턱과 돌려받을 세금(추정)."""
    return medical_credit_service.build(db, year, today_kst())


@router.get("/tax-simplified", response_model=TaxSimplifiedOut)
def tax_simplified(
    year: Annotated[int, Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """연말정산 간소화 대조 — 사람마다 적어 둔 홈택스 간소화 금액과 앱 추정의 차이."""
    return tax_simplified_service.build(db, year, today_kst())


@router.get("/monthly-retrospective", response_model=MonthlyRetrospectiveOut)
def monthly_retrospective(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """지난달(가장 최근 완결된 달) 요약 — 부부가 함께 돌아보는 월간 회고 카드용.
    월간 요약 이메일(notification_service.send_monthly_summary)과 dashboard_service.build_retrospective를 공유한다."""
    return dashboard_service.build_retrospective(db, today_kst())


@router.get("/month-close", response_model=MonthCloseOut)
def month_close(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """월말 정리 — 그 달을 닫으며 확인할 다섯 단계가 얼마나 남았는지. 달을 안 주면 1~7일엔 지난달, 그 뒤엔 이번 달."""
    today = today_kst()
    return month_close_service.build(db, year_month or month_close_service.default_month(today), today)
