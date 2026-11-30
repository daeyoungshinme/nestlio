from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.notification import MarkAllReadOut, NotificationListOut, NotificationReactionIn
from app.services import notification_inbox_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListOut)
def list_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items = notification_inbox_service.list_notifications(db, current_user.id, limit=limit)
    unread = notification_inbox_service.unread_count(db, current_user.id)
    return {"items": items, "unread_count": unread}


@router.post("/{notification_log_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(
    notification_log_id: DbIntPath,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification_inbox_service.mark_read(db, current_user.id, notification_log_id)


@router.post("/read-all", response_model=MarkAllReadOut)
def mark_all_read(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    marked = notification_inbox_service.mark_all_read(db, current_user.id)
    return {"marked": marked}


@router.put("/{notification_log_id}/reaction", status_code=status.HTTP_204_NO_CONTENT)
def react(
    notification_log_id: DbIntPath,
    payload: NotificationReactionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification_inbox_service.add_reaction(db, current_user.id, notification_log_id, payload.emoji, payload.message)
