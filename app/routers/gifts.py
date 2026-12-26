"""경조사 장부 — 누구에게 얼마를 냈고 받았는지(`gift_ledger_service`)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath, bounded_str
from app.schemas.gift import (
    GiftBulkIn,
    GiftBulkOut,
    GiftCreateIn,
    GiftDirection,
    GiftHistoryOut,
    GiftOut,
    GiftPendingEventOut,
    GiftPersonOut,
    GiftUpdateIn,
)
from app.services import gift_ledger_service
from app.utils.dates import today_kst

router = APIRouter(prefix="/gifts", tags=["gifts"])

_NOT_FOUND = "경조사 기록을 찾을 수 없어요."
SearchQuery = bounded_str(50)


@router.get("", response_model=list[GiftOut])
def list_gifts(
    direction: GiftDirection | None = None,
    q: SearchQuery | None = None,
    year: int | None = Query(None, ge=1900, le=2200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return gift_ledger_service.list_gifts(db, direction=direction, query=q, year=year)


@router.get("/people", response_model=list[GiftPersonOut])
def list_people(q: SearchQuery | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return gift_ledger_service.people(db, query=q)


@router.get("/history", response_model=GiftHistoryOut)
def person_history(
    name: str = Query(min_length=1, max_length=50), db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return gift_ledger_service.history(db, name)


@router.get("/pending-events", response_model=list[GiftPendingEventOut])
def pending_events(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """지난 2주 안의 경조사 일정 중 장부에 낸 돈이 없는 것 — 홈 "장부에 적기"."""
    return gift_ledger_service.pending_events(db, today=today_kst())


_EVENT_NOT_FOUND = "경조사 일정을 찾을 수 없어요."


@router.post("/pending-events/{event_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_pending_event(event_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """홈 "장부에 적기"의 "괜찮아요" — 낸 돈이 없어도 이 일정을 다시 권하지 않는다(부부 함께)."""
    if not gift_ledger_service.dismiss_pending_event(db, event_id):
        raise HTTPException(status_code=404, detail=_EVENT_NOT_FOUND)


@router.delete("/pending-events/{event_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def undismiss_pending_event(event_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """넘기기 되돌리기."""
    if not gift_ledger_service.undismiss_pending_event(db, event_id):
        raise HTTPException(status_code=404, detail=_EVENT_NOT_FOUND)


@router.post("", response_model=GiftOut, status_code=status.HTTP_201_CREATED)
def create_gift(payload: GiftCreateIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return gift_ledger_service.create_gift(db, **payload.model_dump(), created_by=current_user.id)


@router.post("/bulk", response_model=GiftBulkOut, status_code=status.HTTP_201_CREATED)
def create_received_bulk(payload: GiftBulkIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    created, total = gift_ledger_service.create_received_bulk(
        db,
        event_kind=payload.event_kind,
        event_date=payload.event_date,
        side_user_id=payload.side_user_id,
        rows=[row.model_dump() for row in payload.rows],
        created_by=current_user.id,
    )
    return GiftBulkOut(created=created, total_amount=total)


@router.put("/{gift_id}", response_model=GiftOut)
def update_gift(
    gift_id: DbIntPath, payload: GiftUpdateIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    fields = payload.model_dump(exclude={"transaction_id"})
    if "transaction_id" in payload.model_fields_set:
        fields["transaction_id"] = payload.transaction_id
    gift = gift_ledger_service.update_gift(db, gift_id, fields)
    if gift is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return gift


@router.delete("/{gift_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gift(gift_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not gift_ledger_service.delete_gift(db, gift_id):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
