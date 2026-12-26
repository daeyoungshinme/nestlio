"""평소보다 큰 지출 — 화면에서 직접 적은 지출이 그 카테고리에서 평소 한 번에 쓰던 돈보다 훨씬 크면 배우자 알림함에 남긴다.

판정(`judge`)은 순수 계산이고, `check`가 그 카테고리의 최근 거래 금액을 한 번 읽어 판정한다. 기준값(배수·최소 금액·
기록이 적을 때 금액)은 가구 코칭 기준값(`coaching_settings_service.get_thresholds`)이라 설정 › 고급에서 바꾼다.
"""
import logging
import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.models.user import User
from app.services import (
    coaching_settings_service,
    email_messages,
    notification_log_service,
    notification_settings_service,
    user_service,
)
from app.utils.dates import now_kst, shift_month, today_kst
from app.utils.money import format_won

logger = logging.getLogger(__name__)

NOTIF_TYPE = "big_expense"
# 견주는 기간(그 거래 날짜까지 몇 달)과, 중앙값을 믿을 수 있는 최소 거래 수 — 이보다 적으면 절대 금액 하나로만 본다.
HISTORY_MONTHS = 6
MIN_HISTORY = 5
# 이보다 오래된 날짜로 적은 지출은 알리지 않는다 — 지난 기록을 옮겨 적는 중이지 새 소식이 아니다.
RECENT_DAYS = 7


@dataclass(frozen=True)
class Verdict:
    """큰 지출로 본 이유 — `median`이 None이면 기록이 적어 절대 금액으로 본 것."""

    median: Decimal | None


def judge(amount: Decimal, history: list[Decimal], thresholds: dict) -> Verdict | None:
    """큰 지출이면 `Verdict`, 아니면 None. `history`는 같은 카테고리의 지난 지출 금액(양수만, 이 거래 제외)."""
    if len(history) < MIN_HISTORY:
        no_history = Decimal(thresholds["big_expense_no_history_amount"])
        return Verdict(median=None) if no_history > 0 and amount >= no_history else None
    median = statistics.median(history)
    multiplier = Decimal(str(thresholds["big_expense_multiplier"]))
    if amount < Decimal(thresholds["big_expense_min_amount"]) or amount < median * multiplier:
        return None
    return Verdict(median=median)


def _eligible(tx: Transaction, today: date) -> bool:
    return (
        tx.type == "expense"
        and tx.amount > 0  # 환불은 음수 지출
        and tx.refund_of_id is None
        and tx.savings_product_id is None
        and not tx.category.is_savings
        and tx.source == "manual"  # 반복거래 자동 생성·CSV 가져오기는 정해졌거나 지난 기록이다
        and tx.transaction_date >= today - timedelta(days=RECENT_DAYS)
    )


def _history(db: Session, tx: Transaction) -> list[Decimal]:
    start = shift_month(tx.transaction_date, -HISTORY_MONTHS)
    rows = (
        db.query(Transaction.amount)
        .filter(
            Transaction.category_id == tx.category_id,
            Transaction.type == "expense",
            Transaction.amount > 0,
            Transaction.savings_product_id.is_(None),
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= tx.transaction_date,
            Transaction.id != tx.id,
        )
        .all()
    )
    return [amount for (amount,) in rows]


def detail_text(actor_name: str, tx: Transaction, verdict: Verdict) -> str:
    line = email_messages.transaction_line(tx)
    if verdict.median is None:
        return f"{actor_name}님이 큰 지출을 적었어요: {line}"
    return (
        f"{actor_name}님이 평소보다 큰 지출을 적었어요: {line}\n"
        f"{tx.category.name}에는 보통 한 번에 {format_won(verdict.median)}쯤 써요"
    )


def check(
    db: Session, actor: User, tx: Transaction, *, today: date | None = None, now: datetime | None = None
) -> int | None:
    """큰 지출이면 배우자에게 알림함 `big_expense`를 남기고 알림 id를, 아니면 None. 기록한 본인은 바로 읽음(`log_event`).
    메일은 보내지 않는다(배우자 지출 하루 요약이 메일 없이 알림함에 같은 지출을 모은다). 혼자 쓰는 가구·꺼진 토글은 None."""
    today = today or today_kst()
    if not _eligible(tx, today):
        return None
    if not notification_settings_service.is_enabled(db, NOTIF_TYPE):
        return None
    if len(user_service.list_users(db)) < 2:
        return None
    verdict = judge(tx.amount, _history(db, tx), coaching_settings_service.get_thresholds(db))
    if verdict is None:
        return None
    return notification_log_service.log_event(
        db,
        notif_type=NOTIF_TYPE,
        related_type="transaction",
        related_id=tx.id,
        detail=detail_text(actor.display_name, tx, verdict),
        actor_id=actor.id,
        now=now or now_kst(),
    )


def check_best_effort(db: Session, actor: User, tx: Transaction) -> None:
    """거래 저장 라우터용 — 알림 실패가 저장 응답을 막지 않게 로그만 남긴다(`log_event`가 실패 시 롤백한다)."""
    try:
        check(db, actor, tx)
    except Exception:
        logger.exception("큰 지출 알림 기록 실패 (거래는 정상 저장됨)")
