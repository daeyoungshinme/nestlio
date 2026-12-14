import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import PLAN_YEAR_MAX, PLAN_YEAR_MIN, YearMonth
from app.schemas.reports import (
    CategoryTrendOut,
    MerchantSpendingOut,
    SavingsReviewOut,
    YearlyReportOut,
    YearReviewOut,
)
from app.services import (
    dashboard_service,
    merchant_spending_service,
    transaction_trend_service,
    year_review_service,
)
from app.utils.dates import today_kst

router = APIRouter(prefix="/reports", tags=["reports"])


# 가구 전체(생략·"all") / 공통 지출만("shared") / 배우자 UUID — 그 밖의 값은 FastAPI가 422로 막는다.
OwnerQuery = Annotated[uuid.UUID | Literal["all", "shared"] | None, Query()]


def _owner_filter(owner: uuid.UUID | Literal["all", "shared"] | None) -> uuid.UUID | Literal["shared"] | None:
    """category_breakdown_by_owner() 등이 받는 필터 값 — "all"은 None(가구 전체)과 같다."""
    return None if owner == "all" else owner


@router.get("/yearly", response_model=YearlyReportOut)
def yearly(
    year: int | None = Query(default=None, ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX),
    owner: OwnerQuery = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return dashboard_service.yearly_report(db, year or today_kst().year, _owner_filter(owner))


@router.get("/year-review", response_model=YearReviewOut)
def year_review(
    year: int | None = Query(default=None, ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """연말 부부 결산(기본 올해) — 한 해 수입·지출·저축률, 각자 모은 돈, 많이 쓴 달·카테고리·태그, 이룬 목표, 순자산 변화, 정산."""
    today = today_kst()
    return year_review_service.build(db, year or today.year, today=today)


@router.get("/category-trend", response_model=CategoryTrendOut)
def category_trend(
    months: int = Query(default=6, ge=1, le=24),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return transaction_trend_service.category_monthly_trend(db, months=months, anchor=today_kst())


@router.get("/savings-review", response_model=SavingsReviewOut)
def savings_review(
    year_month: YearMonth | None = None,
    owner: OwnerQuery = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return dashboard_service.build_savings_review(db, year_month, _owner_filter(owner), today_kst())


@router.get("/merchants", response_model=MerchantSpendingOut)
def merchants(
    year_month: YearMonth,
    months: int = Query(default=1, ge=1, le=12),
    owner: OwnerQuery = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """`year_month`까지 `months`개월 동안 많이 쓴 가게(거래 메모로 추정)."""
    return merchant_spending_service.build(db, year_month, months, owner=_owner_filter(owner))
