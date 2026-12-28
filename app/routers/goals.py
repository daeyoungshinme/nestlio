
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_bearer_token, get_current_user
from app.models.user import User
from app.schemas.common import DbInt, DbIntPath, YearMonth
from app.schemas.financial_goal import (
    CapSuggestionOut,
    FinancialGoalCreateIn,
    FinancialGoalOut,
    FinancialGoalUpdateIn,
    GoalArchiveIn,
    GoalCheerIn,
    GoalCheerOut,
    GoalMonthlyTargetAchievedIn,
    GrowlioGoalInsightOut,
    GrowlioGoalSettingsOut,
    GrowlioGoalSnapshotOut,
)
from app.services import (
    cap_suggestion_service,
    goal_progress_service,
    goal_service,
    growlio_goal_snapshot_service,
    notification_inbox_service,
    notification_service,
)
from app.utils.dates import now_kst, today_kst

router = APIRouter(prefix="/financial-goals", tags=["financial-goals"])


@router.get("/growlio-goal", response_model=GrowlioGoalSettingsOut)
def get_growlio_goal(bearer_token: str = Depends(get_bearer_token), _: User = Depends(get_current_user)):
    """재무목표 신규 작성 폼을 미리 채우기 위해 growlio 투자목표 설정값을 프록시로 조회한다."""
    return goal_service.fetch_growlio_goal_settings(bearer_token)


@router.get("/cap-suggestion", response_model=CapSuggestionOut)
def cap_suggestion(
    category_ids: Annotated[list[DbInt], Query(min_length=1, max_length=20)],
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """지출 상한 챌린지 폼의 상한 제안 — `?category_ids=1&category_ids=2&start_date=&end_date=`. 저장하지 않는다."""
    return cap_suggestion_service.build(db, category_ids, start_date, end_date, today=today_kst())


@router.post("/growlio-snapshot/refresh", response_model=GrowlioGoalSnapshotOut)
def refresh_growlio_snapshot(
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    current_user: User = Depends(get_current_user),
):
    """본인의 growlio 투자목표를 지금 다시 가져와 저장한다(부부 통합 목표의 "지금 동기화"). 배우자 값은 배우자가
    nestlio를 열 때만 갱신된다 — growlio는 호출자 JWT로만 읽힌다."""
    return growlio_goal_snapshot_service.refresh_own(db, bearer_token, current_user.id, now=now_kst())


@router.get("", response_model=list[FinancialGoalOut])
def list_goals(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    today = today_kst()
    return goal_progress_service.list_out(db, goal_service.list_goals(db, include_archived=True), today)


@router.post("", response_model=FinancialGoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: FinancialGoalCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    now = now_kst()
    today = now.date()
    goal = goal_service.create_goal(
        db,
        priority=payload.priority,
        name=payload.name,
        target_age=payload.target_age,
        required_amount=payload.required_amount,
        monthly_saving_amount=payload.monthly_saving_amount,
        current_amount=payload.current_amount,
        funding_sources=[fs.model_dump() for fs in payload.funding_sources],
        target_date=payload.target_date,
        kind=payload.kind,
        description=payload.description,
        start_date=payload.start_date,
        created_by_id=current_user.id,
        monthly_targets=[mt.model_dump() for mt in payload.monthly_targets] if payload.monthly_targets else None,
        now=now,
        expected_annual_return_pct=payload.expected_annual_return_pct,
        member_goal_ids=payload.member_goal_ids,
        growlio_user_ids=payload.growlio_user_ids,
        exclude_real_estate=payload.exclude_real_estate,
        challenge_metric=payload.challenge_metric,
        target_days=payload.target_days,
        category_ids=payload.category_ids,
    )
    notification_service.celebrate_goal_milestone_best_effort(db, goal.id, today)
    return goal_progress_service.to_out(db, goal, today)


@router.put("/{goal_id}", response_model=FinancialGoalOut)
def update_goal(
    goal_id: DbIntPath,
    payload: FinancialGoalUpdateIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    now = now_kst()
    today = now.date()
    goal = goal_service.update_goal(
        db,
        goal_id,
        payload.priority,
        payload.name,
        payload.target_age,
        payload.required_amount,
        payload.monthly_saving_amount,
        payload.current_amount,
        [fs.model_dump() for fs in payload.funding_sources],
        payload.target_date,
        description=payload.description,
        start_date=payload.start_date,
        monthly_targets=[mt.model_dump() for mt in payload.monthly_targets] if payload.monthly_targets else None,
        now=now,
        expected_annual_return_pct=payload.expected_annual_return_pct,
        member_goal_ids=payload.member_goal_ids,
        growlio_user_ids=payload.growlio_user_ids,
        exclude_real_estate=payload.exclude_real_estate,
        target_days=payload.target_days,
        category_ids=payload.category_ids,
    )
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    notification_service.celebrate_goal_milestone_best_effort(db, goal.id, today)
    return goal_progress_service.to_out(db, goal, today)


@router.patch("/{goal_id}/monthly-targets/{year_month}", response_model=FinancialGoalOut)
def update_monthly_target(
    goal_id: DbIntPath,
    year_month: YearMonth,
    payload: GoalMonthlyTargetAchievedIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    goal = goal_service.update_monthly_target_achieved(db, goal_id, year_month, payload.achieved_amount)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    today = today_kst()
    notification_service.celebrate_goal_milestone_best_effort(db, goal.id, today)
    return goal_progress_service.to_out(db, goal, today)


@router.post("/{goal_id}/archive", response_model=FinancialGoalOut)
def archive_goal(
    goal_id: DbIntPath,
    payload: GoalArchiveIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """다 이룬(또는 접은) 목표 보관 — 홈·저축 페이스·목록 기본 보기에서 빠진다. 순자산·통합 목표는 409."""
    now = now_kst()
    goal = goal_service.archive_goal(db, goal_id, release_funding=payload.release_funding, now=now)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    return goal_progress_service.to_out(db, goal, now.date())


@router.post("/{goal_id}/unarchive", response_model=FinancialGoalOut)
def unarchive_goal(goal_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    goal = goal_service.unarchive_goal(db, goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    return goal_progress_service.to_out(db, goal, today_kst())


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not goal_service.delete_goal(db, goal_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")


@router.post("/{goal_id}/cheer", response_model=GoalCheerOut, status_code=status.HTTP_201_CREATED)
def cheer_goal(
    goal_id: DbIntPath,
    payload: GoalCheerIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """배우자에게 목표 응원을 보낸다(알림함에 남는다) — 서로 동기부여."""
    goal = goal_service.get_goal(db, goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    notification_id = notification_inbox_service.send_goal_cheer(
        db, current_user.id, current_user.display_name, goal.id, goal.name, payload.emoji, payload.message
    )
    return {"notification_id": notification_id}


@router.get("/{goal_id}/growlio-insight", response_model=GrowlioGoalInsightOut)
def get_growlio_insight(
    goal_id: DbIntPath,
    db: Session = Depends(get_db),
    bearer_token: str = Depends(get_bearer_token),
    _: User = Depends(get_current_user),
):
    """목표 상세의 "투자 수익을 반영하면?" — growlio 실적 수익률과 이 목표의 필요 수익률·프리셋별 필요 적립액."""
    goal = goal_service.get_goal(db, goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="목표를 찾을 수 없습니다.")
    return goal_service.fetch_growlio_insight(db, goal, bearer_token, today_kst())
