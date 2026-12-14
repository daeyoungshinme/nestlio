
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.annual_plan import (
    AnnualPlanIrregularMonthIn,
    AnnualPlanItemUpsertIn,
    AnnualPlanListOut,
    AnnualPlanSeedIn,
    AnnualPlanSeedPreviewOut,
    AnnualPlanSeedSource,
)
from app.schemas.common import PLAN_YEAR_MAX, PLAN_YEAR_MIN, DbIntPath
from app.services import annual_plan_service
from app.utils.dates import today_kst

router = APIRouter(prefix="/annual-plan", tags=["annual-plan"])


@router.get("", response_model=AnnualPlanListOut)
def get_plan(
    year: int = Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return annual_plan_service.plan_view(db, year, today_kst())


@router.put("/items", response_model=AnnualPlanListOut)
def upsert_plan_item(
    payload: AnnualPlanItemUpsertIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = annual_plan_service.upsert_item(
        db,
        payload.id,
        payload.year,
        payload.section,
        payload.owner_user_id,
        payload.name,
        payload.category_id,
        payload.sort_order,
        current_user.id,
        payload.start_month,
        payload.end_month,
        monthly_targets=[mt.model_dump() for mt in payload.monthly_targets],
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="연간계획 항목을 찾을 수 없습니다.")
    return annual_plan_service.plan_view(db, payload.year, today_kst())


@router.post("/irregular-month", response_model=AnnualPlanListOut)
def add_irregular_month(
    payload: AnnualPlanIrregularMonthIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """다가오는 큰 지출을 그 달 비정기 계획에 넣는다(그해 계획이 비었거나 이미 들어 있으면 409)."""
    item = annual_plan_service.add_irregular_month(
        db, payload.year_month, payload.category_id, payload.amount, current_user.id
    )
    return annual_plan_service.plan_view(db, item.year, today_kst())


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan_item(item_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not annual_plan_service.delete_item(db, item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="연간계획 항목을 찾을 수 없습니다.")


@router.get("/seed-preview", response_model=AnnualPlanSeedPreviewOut)
def seed_preview(
    year: int = Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX),
    source: AnnualPlanSeedSource = Query(),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """새해 계획 마법사 미리보기 — 그 출처로 만들 항목(저장하지 않음)."""
    return annual_plan_service.seed_preview(db, year, source, today_kst())


@router.post("/seed", response_model=AnnualPlanListOut)
def seed_plan(
    payload: AnnualPlanSeedIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """빈 해의 연간계획을 작년 계획/반복거래/최근 3개월·12개월 평균 중 하나로 한 번에 채운다(이미 있으면 409).
    `keys`를 주면 미리보기에서 고른 항목만."""
    today = today_kst()
    annual_plan_service.seed_year(db, payload.year, payload.source, current_user.id, today, keys=payload.keys)
    return annual_plan_service.plan_view(db, payload.year, today)
