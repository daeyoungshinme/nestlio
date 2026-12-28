"""함께 사기 목록 — 사고 싶은 물건을 올리고 상의한다(`wish_item_service`)."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.wish_item import WishBuyIn, WishItemIn, WishItemOut, WishListOut, WishVoteIn
from app.services import notification_service, wish_item_service

router = APIRouter(prefix="/wish-items", tags=["wish-items"])

_NOT_FOUND = "함께 사기 목록에서 찾을 수 없어요."


def _found(result):
    if result is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return result


@router.get("", response_model=WishListOut)
def list_items(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return wish_item_service.list_view(db)


@router.post("", response_model=WishItemOut, status_code=status.HTTP_201_CREATED)
def create_item(payload: WishItemIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    item = wish_item_service.create_item(db, **payload.model_dump(), created_by=current_user.id)
    wish_item_service.notify_added_best_effort(db, item, current_user)
    return item


@router.put("/{item_id}", response_model=WishItemOut)
def update_item(
    item_id: DbIntPath, payload: WishItemIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return _found(wish_item_service.update_item(db, item_id, payload.model_dump()))


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not wish_item_service.delete_item(db, item_id):
        raise HTTPException(status_code=404, detail=_NOT_FOUND)


@router.post("/{item_id}/vote", response_model=WishItemOut)
def vote(
    item_id: DbIntPath, payload: WishVoteIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """좋아요·다시 생각해요 — 지금 남긴 의견과 같으면 지운다."""
    item, value = _found(wish_item_service.vote(db, item_id, user_id=current_user.id, value=payload.vote))
    wish_item_service.notify_voted_best_effort(db, item, current_user, value)
    return item


@router.post("/{item_id}/buy", response_model=WishItemOut)
def buy(
    item_id: DbIntPath,
    payload: WishBuyIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """샀어요 — 가계부에도 적으면 그 지출을 만들어 잇는다."""
    item, tx = _found(wish_item_service.buy(db, item_id, **payload.model_dump(), created_by=current_user.id))
    if tx is not None:
        notification_service.alert_budget_after_transaction_save(db, tx, background_tasks)
    return item


@router.post("/{item_id}/drop", response_model=WishItemOut)
def drop(item_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """안 사기로 했어요."""
    return _found(wish_item_service.drop(db, item_id))


@router.post("/{item_id}/reopen", response_model=WishItemOut)
def reopen(item_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """접은 것 되살리기."""
    return _found(wish_item_service.reopen(db, item_id))


@router.post("/{item_id}/goal", response_model=WishItemOut)
def make_goal(item_id: DbIntPath, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """모아서 살 큰 물건 — 장기 목표를 만들어 잇는다(응답의 `goal_id`가 만든 목표)."""
    item, _goal = _found(wish_item_service.make_goal(db, item_id, created_by=current_user.id))
    return item
