import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import not_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import DomainError, NotFoundError, UnprocessableError
from app.models.event import Event
from app.models.notification_log import NotificationLog
from app.models.notification_reaction import NotificationReaction
from app.models.notification_read import NotificationRead
from app.models.transaction import Transaction
from app.models.user import User
from app.services import (
    notification_log_service,
    notification_settings_service,
    transaction_report_service,
    user_service,
)
from app.utils.dates import now_kst
from app.utils.money import format_won

logger = logging.getLogger(__name__)


class NotificationError(DomainError):
    pass


class NotificationNotFoundError(NotificationError, NotFoundError):
    pass


class InvalidReactionError(NotificationError, UnprocessableError):
    pass


# 목표 마일스톤 축하 알림에 배우자가 남길 수 있는 짧은 응원 반응 — 자유 입력이 아니라 정해진
# 이모지 중에서만 고르게 해 스팸/오남용 여지를 없앤다.
# 경조사 전날 알림 — 알림함이 그 일정의 사람 이름을 함께 준다(`_gift_person_names`)
GIFT_EVENT_UPCOMING = "gift_event_upcoming"

REACTION_EMOJIS = ("🎉", "👏", "❤️", "💪", "🥳")


def _read_log_ids(db: Session, user_id: uuid.UUID, log_ids: list[int]) -> set[int]:
    """log_ids 중 user_id가 읽은 것 — 페이지에 나온 알림만 본다(쌓인 읽음 기록 전체를 싣지 않는다)."""
    if not log_ids:
        return set()
    rows = (
        db.query(NotificationRead.notification_log_id)
        .filter(NotificationRead.user_id == user_id, NotificationRead.notification_log_id.in_(log_ids))
        .all()
    )
    return {row[0] for row in rows}


def _reactions_by_log(db: Session, log_ids: list[int]) -> dict[int, list[dict]]:
    if not log_ids:
        return {}
    rows = (
        db.query(NotificationReaction, User.display_name)
        .join(User, NotificationReaction.user_id == User.id)
        .filter(NotificationReaction.notification_log_id.in_(log_ids))
        .order_by(NotificationReaction.created_at.asc())
        .all()
    )
    result: dict[int, list[dict]] = {}
    for reaction, display_name in rows:
        result.setdefault(reaction.notification_log_id, []).append(
            {
                "user_id": reaction.user_id,
                "display_name": display_name,
                "emoji": reaction.emoji,
                "message": reaction.message,
                "created_at": reaction.created_at,
            }
        )
    return result


def list_notifications(db: Session, user_id: uuid.UUID, limit: int = 50) -> list[dict]:
    logs = db.query(NotificationLog).order_by(NotificationLog.sent_at.desc()).limit(limit).all()
    log_ids = [log.id for log in logs]
    read_ids = _read_log_ids(db, user_id, log_ids)
    reactions = _reactions_by_log(db, log_ids)
    gift_names = _gift_person_names(db, logs)
    return [
        {
            "id": log.id,
            "notif_type": log.notif_type,
            "related_type": log.related_type,
            "related_id": log.related_id,
            "year_month": log.year_month,
            "sent_at": log.sent_at,
            "detail": log.detail,
            "is_read": log.id in read_ids,
            "reactions": reactions.get(log.id, []),
            "gift_person_name": gift_names.get(log.related_id) if log.notif_type == GIFT_EVENT_UPCOMING else None,
        }
        for log in logs
    ]


def _gift_person_names(db: Session, logs: list[NotificationLog]) -> dict[int, str]:
    """경조사 전날 알림의 일정 id → 그 일정의 지금 사람 이름. 그런 알림이 없으면 읽지 않는다."""
    event_ids = {log.related_id for log in logs if log.notif_type == GIFT_EVENT_UPCOMING and log.related_id is not None}
    if not event_ids:
        return {}
    rows = db.execute(select(Event.id, Event.gift_person_name).where(Event.id.in_(event_ids)))
    return {event_id: name for event_id, name in rows if name}


def add_reaction(
    db: Session, user_id: uuid.UUID, notification_log_id: int, emoji: str, message: str | None = None
) -> None:
    """배우자가 알림(주로 목표 마일스톤 축하)에 짧은 응원을 남긴다. 이미 반응을 남긴 적이 있으면
    새 이모지/메시지로 덮어쓴다 — 알림 하나당 유저 하나의 반응만 존재한다."""
    if db.get(NotificationLog, notification_log_id) is None:
        raise NotificationNotFoundError("알림을 찾을 수 없습니다.")
    if emoji not in REACTION_EMOJIS:
        raise InvalidReactionError("지원하지 않는 반응이에요.")
    message = message.strip()[:200] or None if message else None
    # 두 번 빠르게 누르면 두 요청이 모두 "없음"을 보고 삽입해 유니크 제약(uq_notification_reaction_log_user)에
    # 걸린다 — 진 쪽은 롤백 후 이긴 쪽 행을 덮어쓴다(한 번 더 시도).
    for attempt in range(2):
        existing = (
            db.query(NotificationReaction)
            .filter(
                NotificationReaction.notification_log_id == notification_log_id,
                NotificationReaction.user_id == user_id,
            )
            .first()
        )
        if existing is not None:
            existing.emoji = emoji
            existing.message = message
        else:
            db.add(
                NotificationReaction(
                    notification_log_id=notification_log_id, user_id=user_id, emoji=emoji, message=message
                )
            )
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if attempt == 1:
                raise


def unread_count(db: Session, user_id: uuid.UUID) -> int:
    total = db.query(NotificationLog).count()
    return total - db.query(NotificationRead).filter(NotificationRead.user_id == user_id).count()


def mark_read(db: Session, user_id: uuid.UUID, notification_log_id: int, now: datetime | None = None) -> None:
    now = now or now_kst()
    log = db.get(NotificationLog, notification_log_id)
    if log is None:
        raise NotificationNotFoundError("알림을 찾을 수 없습니다.")
    existing = (
        db.query(NotificationRead)
        .filter(NotificationRead.notification_log_id == notification_log_id, NotificationRead.user_id == user_id)
        .first()
    )
    if existing is not None:
        return
    db.add(NotificationRead(notification_log_id=notification_log_id, user_id=user_id, read_at=now))
    try:
        db.commit()
    except IntegrityError:
        # 동시에 들어온 같은 읽음 요청이 먼저 기록했다(uq_notification_read_log_user) — 이미 읽음이므로 성공으로 본다.
        db.rollback()


def mark_all_read(db: Session, user_id: uuid.UUID, now: datetime | None = None) -> int:
    now = now or now_kst()
    # 단건 읽음·다른 탭의 모두 읽음과 겹치면 유니크 제약에 걸린다 — 롤백 후 남은 것만 다시 계산해 한 번 더 시도한다.
    for attempt in range(2):
        already_read = db.query(NotificationRead.notification_log_id).filter(NotificationRead.user_id == user_id)
        unread_ids = [row[0] for row in db.query(NotificationLog.id).filter(~NotificationLog.id.in_(already_read))]
        if not unread_ids:
            return 0
        for log_id in unread_ids:
            db.add(NotificationRead(notification_log_id=log_id, user_id=user_id, read_at=now))
        try:
            db.commit()
            return len(unread_ids)
        except IntegrityError:
            db.rollback()
            if attempt == 1:
                raise
    return 0


def send_goal_cheer(
    db: Session,
    sender_id: uuid.UUID,
    sender_name: str,
    goal_id: int,
    goal_name: str,
    emoji: str,
    message: str | None,
    now: datetime | None = None,
) -> int:
    """배우자가 목표에 언제든 응원을 보낸다(마일스톤 축하 알림에 반응을 남기는 것과 달리 25% 도달 전에도 가능).
    알림함(NotificationLog, notif_type="goal_cheer", related=goal)에 한 줄 남기고, 보낸 사람의 이모지·메시지는
    기존 리액션 모델로 그 알림에 붙인다 — 받는 쪽 인박스·홈이 기존 리액션 표시를 그대로 쓴다. 보낸 사람 본인에게는
    읽음 처리해 안 읽은 알림으로 잡히지 않게 한다. 새 알림 id를 반환한다."""
    if emoji not in REACTION_EMOJIS:
        raise InvalidReactionError("지원하지 않는 반응이에요.")
    now = now or now_kst()
    message = message.strip()[:200] or None if message else None
    detail = f'{sender_name}님이 "{goal_name}" 목표에 {emoji} 응원을 보냈어요'
    if message:
        detail += f": {message}"
    return notification_log_service.log_event(
        db,
        notif_type="goal_cheer",
        related_type="goal",
        related_id=goal_id,
        detail=detail,
        actor_id=sender_id,
        now=now,
        reaction=(emoji, message),
    )


PARTNER_SAVING_NOTIF_TYPE = "partner_saving"


def log_partner_saving(
    db: Session, actor_id: uuid.UUID, actor_name: str, tx: Transaction, now: datetime | None = None
) -> int | None:
    """한 사람이 저축·투자 상품에 납입(savings_product_id가 있는 거래)을 기록하면 알림함에 "OO님이 △△에 N원
    저축했어요"를 남겨 배우자가 바로 응원 반응을 달 수 있게 한다 — 서로의 저축이 보여야 동기부여가 된다.
    기록한 본인에게는 읽음 처리한다(send_goal_cheer와 같은 규칙). 사용자가 직접 입력한 거래에만 부른다(반복거래
    자동 생성·CSV 가져오기는 한꺼번에 쌓여 알림함을 덮으므로 제외). 꺼져 있거나 저축 거래가 아니면 None."""
    if tx.savings_product_id is None or tx.savings_product is None:
        return None
    if not notification_settings_service.is_enabled(db, PARTNER_SAVING_NOTIF_TYPE):
        return None
    now = now or now_kst()
    # 호출자(거래 저장 라우터)는 실패를 로그로만 흡수하고 같은 세션으로 응답을 직렬화한다 — log_event가 실패 시 롤백한다.
    return notification_log_service.log_event(
        db,
        notif_type=PARTNER_SAVING_NOTIF_TYPE,
        related_type="savings_product",
        related_id=tx.savings_product_id,
        detail=f"{actor_name}님이 \"{tx.savings_product.name}\"에 {format_won(tx.amount)} 저축했어요",
        actor_id=actor_id,
        now=now,
    )


def log_partner_saving_best_effort(db: Session, actor: User, tx: Transaction) -> None:
    """거래 저장 라우터용 — 알림 실패가 거래 저장 응답을 막지 않게 로그만 남긴다(log_partner_saving이 롤백까지 한다)."""
    try:
        log_partner_saving(db, actor.id, actor.display_name, tx)
    except Exception:
        logger.exception("배우자 저축 알림 기록 실패 (거래는 정상 저장됨)")


PARTNER_DAILY_SPENDING_NOTIF_TYPE = "partner_daily_spending"


def partner_daily_spending_key(day: date, spender_id: uuid.UUID) -> str:
    """dedup 키 — (날짜, 기록한 사람). NotificationLog.year_month가 String(20)이라 사용자 id는 앞 8자리만 쓴다
    (가구는 최대 2명이라 충분하다). 화면은 앞 10자(날짜)로 그날 가계부 링크를 만든다."""
    return f"{day.isoformat()}:{spender_id.hex[:8]}"


# 하루 요약의 경계 시각 — 예약 잡(20:00 안전망)과 같은 시각. 집계 창은 (어제 이 시각, 오늘 이 시각]로 고정해 잡이
# 늦게 돌아도 경계가 움직이지 않는다(자정 경계로 자르면 20시 이후 기록이 이미 보낸 날에 들어가 영영 빠진다).
PARTNER_DAILY_SPENDING_CUTOFF = time(20, 0)


def partner_daily_spending_window(today: date) -> tuple[datetime, datetime]:
    end = datetime.combine(today, PARTNER_DAILY_SPENDING_CUTOFF)
    return end - timedelta(days=1), end


# 트리거가 하루 넘게 멈췄다 돌아와도 빠진 날의 요약을 채우는 범위(마지막으로 닫힌 날 포함).
PARTNER_DAILY_SPENDING_CATCH_UP_DAYS = 3


def log_missed_partner_daily_spending(db: Session, *, last_day: date, now: datetime) -> int:
    """`last_day`까지 최근 며칠의 하루 요약 중 아직 없는 것을 남긴다(이미 남긴 날은 dedup 키가 거른다). `last_day`는
    집계 창이 **닫힌** 날이어야 한다 — 열려 있는 날을 미리 남기면 그 뒤에 기록한 지출이 어느 요약에도 안 들어간다."""
    days = range(PARTNER_DAILY_SPENDING_CATCH_UP_DAYS - 1, -1, -1)
    return sum(log_partner_daily_spending(db, today=last_day - timedelta(days=back), now=now) for back in days)


def log_partner_daily_spending(db: Session, *, today: date, now: datetime) -> int:
    """한 사람이 하루 동안 기록한 지출을 하루 한 번 요약해 알림함에 남긴다 — 배우자가 가계부를 열어 보지 않아도 서로의
    지출을 알 수 있게(배우자 저축 알림 partner_saving의 지출판). 기준은 집계 창(`partner_daily_spending_window` —
    어제 20:00 초과 ~ 오늘 20:00 이하)에 **기록한**(created_at) 사람의 손 입력(`source="manual"`) 지출이다: 반복거래 자동
    생성분은 정해진 지출이고 CSV 가져오기는 지난 기록의 이관이라 빼고, 저축·투자도 뺀다(저축은 partner_saving이 건마다
    알린다). 환불은 지출 합계에 섞지 않고 따로 적으며, 환불만 있는 날은 남기지 않는다. 기록한 본인에게는 읽음 처리한다. 예약 잡(20:00 안전망)이 `log_missed_partner_daily_spending`으로 부르고, (날짜, 사람)마다 한 번만 남긴다. 남긴 건수를 반환."""
    if not notification_settings_service.is_enabled(db, PARTNER_DAILY_SPENDING_NOTIF_TYPE):
        return 0
    users = user_service.list_users(db)
    if len(users) < 2:
        return 0  # 혼자 쓰는 가구는 알릴 상대가 없다
    start, end = partner_daily_spending_window(today)
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.type == "expense",
            Transaction.created_at > start,
            Transaction.created_at <= end,
            Transaction.source == "manual",
            Transaction.user_id.in_([u.id for u in users]),
            not_(transaction_report_service.is_savings_transaction()),
        )
        .order_by(Transaction.created_at)
        .all()
    )
    by_spender: dict[uuid.UUID, list[Transaction]] = defaultdict(list)
    for tx in rows:
        by_spender[tx.user_id].append(tx)

    logged = 0
    for spender in users:
        recorded = by_spender.get(spender.id, [])
        spent = [tx for tx in recorded if tx.amount >= 0]
        refunded = -sum((tx.amount for tx in recorded if tx.amount < 0), Decimal("0"))
        key = partner_daily_spending_key(today, spender.id)
        if not spent or notification_log_service.already_sent(db, PARTNER_DAILY_SPENDING_NOTIF_TYPE, key):
            continue
        total = sum((tx.amount for tx in spent), Decimal("0"))
        shared = sum(1 for tx in spent if tx.owner_user_id is None)
        biggest = max(spent, key=lambda tx: tx.amount)
        detail = f"하루 동안 {spender.display_name}님이 지출 {len(spent)}건, {format_won(total)}을 기록했어요"
        if shared:
            detail += f" (공통 {shared}건)"
        if refunded:
            detail += f", 환불 {format_won(refunded)}도 기록했어요"
        detail += f"\n가장 큰 지출: {biggest.description or biggest.category.name} {format_won(biggest.amount)}"
        notification_log_service.log_sent(
            db, PARTNER_DAILY_SPENDING_NOTIF_TYPE, key, related_type="user", detail=detail, read_by=spender.id, now=now
        )
        logged += 1
    return logged
