from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import YearMonth
from app.schemas.settlement import SettlementOut, SettlementSettleIn, SettlementShareIn
from app.services import settlement_service
from app.utils.dates import now_kst, today_kst, year_month_str

router = APIRouter(prefix="/settlement", tags=["settlement"])


@router.get("", response_model=SettlementOut)
def get_settlement(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """그 달(기본 이번 달) 부부 정산 — 누가 누구에게 얼마를 보내면 되는지와 근거 거래."""
    return settlement_service.build(db, year_month or year_month_str(today_kst()))


@router.post("/settle", response_model=SettlementOut)
def settle(
    payload: SettlementSettleIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """"정산했어요" — 화면이 본 금액이 지금 계산과 다르면 409."""
    seen = settlement_service.Transfer(payload.from_user_id, payload.to_user_id, payload.amount)
    return settlement_service.settle(db, payload.year_month, seen, user_id=current_user.id, now=now_kst())


@router.put("/share", response_model=SettlementOut)
def set_share(
    payload: SettlementShareIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """공통 지출 부담 비율을 그 달부터 바꾼다 — 그 달의 정산을 돌려준다."""
    return settlement_service.set_share(db, payload.year_month, payload.user_id, payload.pct, user_id=current_user.id)


@router.delete("/settle", response_model=SettlementOut)
def unsettle(
    year_month: YearMonth = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """정산 기록 지우기(잘못 누른 경우)."""
    return settlement_service.unsettle(db, year_month, user_id=current_user.id)
