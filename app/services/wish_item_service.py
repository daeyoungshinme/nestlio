"""함께 사기 목록 — 사고 싶은 물건을 올리고 가격·우선순위·배우자 의견으로 살지 상의한다.

- 의견은 한 사람에 하나(`like` 좋아요 / `rethink` 다시 생각해요), 올린 사람은 남기지 않는다(400). 같은 의견을 다시 보내면 지운다.
- 상태는 `open` → `bought`(샀어요) 또는 `dropped`(접기, 되살리면 다시 `open`). 열린 것만 의견·샀어요·접기·목표로 만들기를 받고,
  아니면 409.
- "샀어요"는 기본으로 가계부에도 지출을 적어 잇는다(`transaction_id`). `transaction_service.create_transaction`이 안에서 커밋하므로
  먼저 카테고리를 검사하고 목록 항목을 조건부 UPDATE로 `bought`로 바꾼 뒤(같은 항목을 두 번 사지 않게 — 동시 요청은 한쪽만
  바꾼다) 거래를 만든다. 거래 검사가 실패하면 되돌린다.
- 모아서 살 큰 물건은 "목표로 만들기"로 장기 목표(필요 금액 = 가격)를 만들어 잇는다(`goal_id`, 이미 이었으면 409). 목표를 지우면
  연결만 빈다(`ON DELETE SET NULL`). 목표의 모은 돈은 목표 쪽 자금원 연동으로 센다 — 목록에는 모은 돈 칸이 없다.
- 알림(알림함만, 메일 없음, `wish_item` 토글): 올리면 배우자에게 `wish_item`(토글과 같은 이름), 의견을 남기면 올린 사람에게 `wish_item_vote`.
  가구가 두 사람일 때만. 라우터가 저장 뒤 `notify_*_best_effort`로 부른다.
"""

import logging
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.errors import ConflictError, InvalidInputError
from app.models.category import Category
from app.models.financial_goal import FinancialGoal
from app.models.transaction import Transaction
from app.models.user import User
from app.models.wish_item import WishItem, WishItemVote
from app.services import (
    email_messages,
    goal_service,
    notification_log_service,
    notification_settings_service,
    transaction_service,
    user_service,
)
from app.utils.dates import now_kst

logger = logging.getLogger(__name__)

PRIORITIES = ("high", "normal", "low")
VOTES = ("like", "rethink")
NOTIF_PREF = "wish_item"
NOTIF_ADDED = "wish_item"
NOTIF_VOTE = "wish_item_vote"
RELATED_TYPE = "wish_item"
# 산 것·접은 것은 최근 것부터 이만큼만 보인다
CLOSED_LIST_LIMIT = 100

_STATUS_MESSAGES = {
    "bought": "이미 산 물건이에요.",
    "dropped": "접어 둔 물건이에요. 먼저 되살려 주세요.",
}


class WishItemStateError(ConflictError):
    def __init__(self, status: str) -> None:
        super().__init__(_STATUS_MESSAGES.get(status, "지금은 바꿀 수 없는 물건이에요."))


class WishVoteNotAllowedError(InvalidInputError):
    def __init__(self) -> None:
        super().__init__("직접 올린 물건에는 의견을 남기지 않아요.")


class WishCategoryError(InvalidInputError):
    pass


class WishGoalLinkedError(ConflictError):
    def __init__(self) -> None:
        super().__init__("이미 목표로 만든 물건이에요.")


def get_item(db: Session, item_id: int) -> WishItem | None:
    return db.get(WishItem, item_id)


def list_view(db: Session) -> dict:
    """열린 것은 우선순위(높음 → 보통 →낮음) → 올린 순, 산 것은 최근 산 순, 접은 것은 최근 접은 순."""
    rank = case({p: i for i, p in enumerate(PRIORITIES)}, value=WishItem.priority, else_=len(PRIORITIES))
    open_items = list(
        db.scalars(
            select(WishItem).where(WishItem.status == "open").order_by(rank, WishItem.created_at, WishItem.id)
        )
    )
    bought = list(
        db.scalars(
            select(WishItem)
            .where(WishItem.status == "bought")
            .order_by(WishItem.bought_at.desc(), WishItem.id.desc())
            .limit(CLOSED_LIST_LIMIT)
        )
    )
    dropped = list(
        db.scalars(
            select(WishItem)
            .where(WishItem.status == "dropped")
            .order_by(WishItem.updated_at.desc(), WishItem.id.desc())
            .limit(CLOSED_LIST_LIMIT)
        )
    )
    return {
        "open": open_items,
        "bought": bought,
        "dropped": dropped,
        "open_total": sum((item.price for item in open_items), Decimal(0)),
    }


def create_item(
    db: Session,
    *,
    name: str,
    price: Decimal,
    priority: str,
    url: str | None,
    memo: str | None,
    created_by: uuid.UUID,
) -> WishItem:
    item = WishItem(name=name, price=price, priority=priority, url=url, memo=memo, created_by_id=created_by)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, fields: dict) -> WishItem | None:
    """이름·가격·우선순위·링크·메모 — 산 것·접은 것도 고칠 수 있다(상태는 따로 바꾼다)."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    for key, value in fields.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int) -> bool:
    """지워도 이은 가계부 내역·목표는 그대로다."""
    item = db.get(WishItem, item_id)
    if item is None:
        return False
    db.delete(item)
    db.commit()
    return True


def _ensure_open(item: WishItem) -> None:
    if item.status != "open":
        raise WishItemStateError(item.status)


def vote(db: Session, item_id: int, *, user_id: uuid.UUID, value: str) -> tuple[WishItem, str | None] | None:
    """의견 남기기 — 같은 의견이면 지운다. (항목, 지금 남은 의견 또는 None)을 돌려준다(없는 항목이면 None)."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    _ensure_open(item)
    if item.created_by_id == user_id:
        raise WishVoteNotAllowedError()
    existing = db.get(WishItemVote, (item.id, user_id))
    if existing is not None and existing.vote == value:
        db.delete(existing)
        result = None
    elif existing is not None:
        existing.vote = value
        result = value
    else:
        db.add(WishItemVote(item_id=item.id, user_id=user_id, vote=value))
        result = value
    db.commit()
    db.refresh(item)
    return item, result


def _expense_category(db: Session, category_id: int | None) -> int:
    if category_id is None:
        raise WishCategoryError("가계부에 적을 카테고리를 골라 주세요.")
    category = db.get(Category, category_id)
    if category is None or not category.is_active or category.kind != "expense" or category.is_savings:
        raise WishCategoryError("가계부에 적을 카테고리는 저축이 아닌 지출 카테고리여야 해요.")
    return category_id


def _claim(db: Session, item: WishItem, **values) -> None:
    """열린 항목만 바꾼다 — 그새 다른 요청이 바꿨으면 409(같은 물건을 두 번 사지 않게)."""
    claimed = db.execute(
        update(WishItem)
        .where(WishItem.id == item.id, WishItem.status == "open")
        .values(**values, updated_at=now_kst())
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed == 0:
        db.rollback()
        db.refresh(item)
        raise WishItemStateError(item.status)


def buy(
    db: Session,
    item_id: int,
    *,
    record_transaction: bool,
    amount: Decimal,
    bought_at: date,
    category_id: int | None,
    account_id: int | None,
    card_id: int | None,
    payment_method: str | None,
    owner_user_id: uuid.UUID | None,
    created_by: uuid.UUID,
) -> tuple[WishItem, Transaction | None] | None:
    """샀어요 — 가계부에도 적으면 그 지출을 만들어 잇는다. (항목, 만든 거래 또는 None), 없는 항목이면 None."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    _ensure_open(item)
    category = _expense_category(db, category_id) if record_transaction else None
    _claim(db, item, status="bought", bought_at=bought_at)
    tx = None
    if category is not None:
        try:
            tx = transaction_service.create_transaction(
                db,
                user_id=created_by,
                category_id=category,
                type_="expense",
                amount=amount,
                transaction_date=bought_at,
                description=item.name,
                payment_method=payment_method,
                account_id=account_id,
                card_id=card_id,
                owner_user_id=owner_user_id,
            )
        except Exception:
            # 거래 검사(계좌·카드·쓴 사람)가 커밋 전에 실패하면 "샀어요"도 되돌린다
            db.rollback()
            raise
        db.execute(
            update(WishItem)
            .where(WishItem.id == item.id)
            .values(transaction_id=tx.id)
            .execution_options(synchronize_session=False)
        )
    db.commit()
    db.refresh(item)
    return item, tx


def drop(db: Session, item_id: int) -> WishItem | None:
    """안 사기로 했어요 — 목록 아래 "접은 것"으로."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    _ensure_open(item)
    _claim(db, item, status="dropped")
    db.commit()
    db.refresh(item)
    return item


def reopen(db: Session, item_id: int) -> WishItem | None:
    """접은 것 되살리기 — 산 것은 되살리지 않는다(가계부 내역이 남는다)."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    if item.status != "dropped":
        raise WishItemStateError(item.status)
    item.status = "open"
    db.commit()
    db.refresh(item)
    return item


def make_goal(db: Session, item_id: int, *, created_by: uuid.UUID, now: datetime | None = None) -> tuple[WishItem, FinancialGoal] | None:
    """모아서 살 큰 물건 — 이름·가격으로 장기 목표를 만들어 잇는다. 우선순위는 지금 장기 목표들의 맨 뒤.
    `goal_service.create_goal`이 안에서 커밋하므로 잇기는 조건부 UPDATE로 하고, 그새 다른 요청이 먼저 이었으면 만든 목표를
    지우고 409."""
    item = db.get(WishItem, item_id)
    if item is None:
        return None
    _ensure_open(item)
    if item.goal_id is not None:
        raise WishGoalLinkedError()
    last_priority = db.scalar(
        select(func.max(FinancialGoal.priority)).where(
            FinancialGoal.kind == "goal", FinancialGoal.archived_at.is_(None)
        )
    )
    goal = goal_service.create_goal(
        db,
        priority=(last_priority or 0) + 1,
        name=item.name,
        target_age=None,
        required_amount=item.price,
        monthly_saving_amount=Decimal(0),
        kind="goal",
        created_by_id=created_by,
        now=now,
    )
    linked = db.execute(
        update(WishItem)
        .where(WishItem.id == item.id, WishItem.goal_id.is_(None), WishItem.status == "open")
        .values(goal_id=goal.id, updated_at=now_kst())
        .execution_options(synchronize_session=False)
    ).rowcount
    if linked == 0:
        db.rollback()
        goal_service.delete_goal(db, goal.id)
        db.refresh(item)
        if item.goal_id is not None:
            raise WishGoalLinkedError()
        raise WishItemStateError(item.status)
    db.commit()
    db.refresh(item)
    return item, goal


def _notify(db: Session, item: WishItem, actor: User, *, notif_type: str, detail: str, now: datetime | None) -> None:
    """알림함만(메일 없음). 두 사람 가구일 때만, 토글이 꺼졌거나 설정 조회가 실패하면 보내지 않는다. 실패해도 저장은 끝났다."""
    try:
        if len(user_service.list_users(db)) < 2 or not notification_settings_service.is_enabled(db, NOTIF_PREF):
            return
        notification_log_service.log_event(
            db,
            notif_type=notif_type,
            related_type=RELATED_TYPE,
            related_id=item.id,
            detail=detail,
            actor_id=actor.id,
            now=now or now_kst(),
        )
    except Exception:
        logger.exception("함께 사기 알림 기록 실패 (목록은 정상 저장됨): item_id=%s", item.id)


def notify_added_best_effort(db: Session, item: WishItem, actor: User, *, now: datetime | None = None) -> None:
    _notify(
        db, item, actor, notif_type=NOTIF_ADDED, detail=email_messages.wish_item_added_message(actor.display_name, item), now=now
    )


def notify_voted_best_effort(
    db: Session, item: WishItem, actor: User, value: str | None, *, now: datetime | None = None
) -> None:
    """의견을 남겼을 때만 — 지운 것은 알리지 않는다."""
    if value is None:
        return
    _notify(
        db,
        item,
        actor,
        notif_type=NOTIF_VOTE,
        detail=email_messages.wish_item_vote_message(actor.display_name, item, value),
        now=now,
    )
