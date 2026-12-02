"""저축·투자 거래를 growlio 계좌 입출금으로 반영하는 아웃박스(GrowlioPushQueue).

전에는 거래 저장 직후 growlio에 한 번 보내 보고 실패하면 경고 헤더만 남겨, growlio가 잠들어 있던 순간의 저축은
growlio에 영영 빠졌다. 이제 반영할 동작을 거래와 같은 커밋으로 큐에 남기고(`stage`) 커밋 뒤 바로 보내 보며
(`send_staged`), 실패한 행은 다음 화면 로드 때 호출자 JWT로 다시 보낸다(`flush_pending`). 키 `nestlio:q{id}`로 보내므로 growlio가 같은 행을 한 번만 기록한다 —
"보냈는데 응답만 잃은" 경우에도 재전송이 안전하다.
"""

import logging
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import inspect, not_, or_
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models.growlio_push_queue import GrowlioPushQueue
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.models.user import User
from app.services import growlio_client
from app.utils.dates import now_kst

logger = logging.getLogger(__name__)

EXTERNAL_REF_PREFIX = "nestlio:"
# 한 번의 화면 로드에서 재전송하는 최대 건수 — 오래 밀린 큐가 백그라운드 작업을 붙잡지 않게.
FLUSH_BATCH = 20
# 확정 오류(4xx — 계좌 연동이 끊긴 경우 등)로 이 횟수만큼 실패한 행은 자동으로 보내지 않는다. 자산 화면이
# `list_failed`로 보여 주고 사용자가 `retry`로 다시 보낸다.
MAX_ATTEMPTS = 10
# growlio 5xx는 행 자체의 문제일 수도(같은 행만 계속 500), 잠깐의 장애일 수도 있어 따로 세고 더 넉넉한 상한에서 포기한다.
# 세지 않으면 그런 행이 큐에 영원히 남아 실패 배너에도 뜨지 않는다.
MAX_SERVER_ERRORS = 30
# 접속 실패·토큰 만료(401)·408·429·미설정 — growlio 전체가 지금 받지 못하는 상태라 행 탓이 아니다. 세지 않고 재전송을 멈춘다.
_OFFLINE_STATUSES = {401, 408, 429}
# 공동 상품 행에서 이 상태는 "이 토큰의 주인은 그 growlio 계좌를 모른다" — 계좌 주인인 배우자는 보낼 수 있다.
_DENIED_STATUSES = {403, 404}

# 전송 결과: SENT 성공 / OFFLINE growlio가 지금 못 받음(재전송 멈춤) / SERVER_ERROR 5xx(그 행만 건너뜀) /
# DENIED 공동 행을 이 사용자가 보낼 수 없음(그 사용자 재전송에서 뺌) / PERMANENT 확정 오류(attempts +1).
SENT, OFFLINE, SERVER_ERROR, DENIED, PERMANENT = "sent", "offline", "server_error", "denied", "permanent"
# 커밋 직후 전송(`send_staged`)에만 있는 결과: LEFT 이 요청이 보낼 행이 아님(배우자 소유·다른 요청이 보내는 중 —
# 경고 없음) / WAITING 앞선 입금이 아직 안 나가 출금을 미룸 / NO_TOKEN 토큰 없음(예약 작업 등 — 큐에만 남김).
LEFT, WAITING, NO_TOKEN = "left", "waiting", "no_token"

# 아웃박스 도입(#116, 2026-10-08 배포) — 이 뒤에 만든 거래는 growlio에 보낸 입금이 있으면 반드시 큐 행이 있다. 큐 행이
# 하나도 없으면 만들 때 상품이 미연동이라 보낸 적이 없는 것이므로 출금도 보내지 않는다(그 뒤 연동한 계좌에 없는 입금을
# 빼는 고아 출금 방지). 이 전에 만든 거래는 직접 보낸 입금일 수 있어 지금 연동된 계좌 기준으로 뺀다.
# 늦게 잡을수록 예전 동작(출금 보냄)이 유지되는 안전한 쪽이라 배포 다음 날 0시로 둔다.
OUTBOX_STARTED_AT = datetime(2026, 10, 9)


def external_ref(row: GrowlioPushQueue) -> str:
    return f"{EXTERNAL_REF_PREFIX}q{row.id}"


def stage(
    db: Session,
    savings_product_id: int,
    transaction_type: str,
    amount: Decimal,
    transaction_date: date,
    transaction_id: int | None = None,
    transaction_created_at: datetime | None = None,
) -> GrowlioPushQueue | None:
    """반영할 동작을 큐 행으로 세션에 올리기만 한다(커밋 안 함) — growlio 연동 상품이 아니면 None.

    호출자는 이 행을 거래 저장과 **같은 커밋**으로 묶는다. 따로 커밋하면 그 사이에 실패했을 때 거래만 남고
    큐 행이 없어 growlio 반영이 영영 빠진다(아웃박스를 둔 이유가 사라짐). 보내기는 커밋 뒤 `send_staged`로.

    출금(거래 수정·삭제)은 growlio가 받은 적 없는 입금을 빼지 않는다 — 그 거래의 마지막 입금 행을 포기했으면(한 번도
    못 보냄) 그 행을 지우고 출금도 만들지 않고, 마지막 큐 행이 이미 출금이면(입금을 되돌린 뒤 미연동 상품으로 옮겨
    새 입금이 없었다) growlio에 남은 입금이 없어 None, 큐 행이 아예 없는데 아웃박스 이후(`transaction_created_at`)
    만든 거래면 만들 때 미연동이었던 것이라 None."""
    deposit = None
    if transaction_type == "WITHDRAWAL":
        last = _last_row(db, transaction_id)
        if _cancel_abandoned_deposit(db, last):
            return None
        if last is not None and last.transaction_type == "WITHDRAWAL":
            # 그 뒤에 상품을 연동했어도 지금 계좌는 이 거래의 입금을 받은 적이 없다 — 빼면 고아 출금이 된다.
            return None
        deposit = last if last is not None and last.transaction_type == "DEPOSIT" else None
        if last is None and _never_staged_since_outbox(transaction_id, transaction_created_at):
            return None
    if deposit is not None:
        # 입금을 보낸 그 계좌에서 뺀다 — 그 사이 상품을 다른 growlio 계좌로 다시 연결했거나 연동을 끊었어도.
        growlio_account_id, owner_user_id = deposit.growlio_account_id, deposit.owner_user_id
    else:
        # 큐 기록이 없는 입금(아웃박스 이전에 직접 보낸 입금 포함)은 지금 연동된 계좌 기준.
        product = db.get(SavingsProduct, savings_product_id)
        if product is None or not product.growlio_account_id:
            return None
        growlio_account_id, owner_user_id = product.growlio_account_id, product.owner_user_id
    if owner_user_id is not None and _is_removed_user(db, owner_user_id):
        # 그 growlio 계좌를 아는 토큰(제거된 배우자)이 다시 오지 않는다 — 쌓아 두면 아무도 못 보내고 배너에도 안 뜬다.
        return None
    row = GrowlioPushQueue(
        growlio_account_id=growlio_account_id,
        owner_user_id=owner_user_id,
        transaction_id=transaction_id,
        transaction_type=transaction_type,
        amount=amount,
        transaction_date=transaction_date,
    )
    db.add(row)
    return row


def _is_removed_user(db: Session, user_id: uuid.UUID) -> bool:
    return db.query(User.id).filter(User.id == user_id, User.removed_at.is_not(None)).first() is not None


def _other_active_user_exists(db: Session, user_id: uuid.UUID) -> bool:
    return db.query(User.id).filter(User.id != user_id, User.removed_at.is_(None)).first() is not None


def abandon_rows_left_for_removed_user(db: Session, removed_user_id: uuid.UUID) -> None:
    """배우자를 제거할 때(커밋은 호출자) — 남은 사람이 이미 거부한 공동 행은 제거된 배우자만 보낼 수 있었다. 포기로
    돌려 남은 사람의 실패 목록(`list_failed`)에 띄운다. 그대로 두면 재전송에서도 빠지고 배너에도 안 뜬 채 영영 남는다."""
    db.query(GrowlioPushQueue).filter(
        GrowlioPushQueue.sent_at.is_(None),
        GrowlioPushQueue.owner_user_id.is_(None),
        GrowlioPushQueue.denied_user_id.is_not(None),
        GrowlioPushQueue.denied_user_id != removed_user_id,
        GrowlioPushQueue.attempts < MAX_ATTEMPTS,
    ).update({GrowlioPushQueue.attempts: MAX_ATTEMPTS}, synchronize_session="fetch")


def _last_row(db: Session, transaction_id: int | None) -> GrowlioPushQueue | None:
    """그 거래의 가장 최근 큐 행(입금이면 아직 되돌리지 않은 입금, 출금이면 이미 되돌린 입금)."""
    if transaction_id is None:
        return None
    return (
        db.query(GrowlioPushQueue)
        .filter(GrowlioPushQueue.transaction_id == transaction_id)
        .order_by(GrowlioPushQueue.id.desc())
        .first()
    )


def _is_abandoned(row: GrowlioPushQueue) -> bool:
    """자동 재전송을 포기한 행인지 — SQL 쪽 같은 판정은 `_abandoned()`(두 기준이 같아야 `list_failed`와 실제 재전송이
    어긋나지 않는다)."""
    return row.attempts >= MAX_ATTEMPTS or row.server_errors >= MAX_SERVER_ERRORS


def _cancel_abandoned_deposit(db: Session, last: GrowlioPushQueue | None) -> bool:
    """그 거래의 마지막 큐 행(`last`)이 포기한(보내지 못한) 입금이면 지우고 True — growlio에 없는 입금이라 되돌릴
    출금도 필요 없고, 남기면 실패 배너에 이미 지운 거래의 입금이 계속 뜬다. 지금 다른 요청이 그 행을 다시 보내는
    중이면(수동 `retry` — 잠김) 건드리지 않고 False(평소처럼 출금을 만든다). 아직 재전송 중인 입금은 지우지 않는다 —
    growlio가 받았는데 응답만 잃었을 수 있다(같은 external_ref 재전송이 그걸 확정한다). 그 뒤의 출금은 입금이 나갈
    때까지 보내지 않고(`_waits_for_deposit`), 입금을 포기하면 쌍으로 지운다(`_drop_withdrawals_of_abandoned`)."""
    if last is None or last.transaction_type != "DEPOSIT" or last.sent_at is not None or not _is_abandoned(last):
        return False
    if _claim(db, last.id) is None:
        return False
    db.delete(last)
    return True


def _never_staged_since_outbox(transaction_id: int | None, created_at: datetime | None) -> bool:
    """큐 행이 하나도 없는 거래(호출자가 확인)가 아웃박스 이후에 만든 것인지 — 그렇다면 만들 때 미연동이었다."""
    return transaction_id is not None and created_at is not None and created_at >= OUTBOX_STARTED_AT


def _unsent_pair(db: Session, row: GrowlioPushQueue, transaction_type: str):
    """같은 거래의 아직 안 보낸 짝 행 — 입금이면 `row` 앞, 출금이면 `row` 뒤(오래된 순)."""
    before = transaction_type == "DEPOSIT"
    return (
        db.query(GrowlioPushQueue.id)
        .filter(
            GrowlioPushQueue.transaction_id == row.transaction_id,
            GrowlioPushQueue.transaction_type == transaction_type,
            GrowlioPushQueue.sent_at.is_(None),
            GrowlioPushQueue.id < row.id if before else GrowlioPushQueue.id > row.id,
        )
        .order_by(GrowlioPushQueue.id)
    )


def _waits_for_deposit(db: Session, row: GrowlioPushQueue) -> bool:
    """출금 행인데 같은 거래의 앞선 입금이 아직 안 나갔으면 True — 출금이 입금보다 먼저 growlio에 가면 안 된다
    (입금을 끝내 포기하면 growlio에 고아 출금이 남는다)."""
    if row.transaction_type != "WITHDRAWAL" or row.transaction_id is None:
        return False
    return _unsent_pair(db, row, "DEPOSIT").first() is not None


def _drop_withdrawals_of_abandoned(db: Session, row: GrowlioPushQueue) -> bool:
    """방금 포기한 입금 뒤에 기다리던 출금이 있으면 둘 다 지우고 True — growlio에 간 적 없는 입금을 되돌리는 출금이라
    둘 다 필요 없다(실패 배너에도 띄울 게 없다). 보내는 중이라 잠긴 출금이 있으면 건드리지 않는다."""
    if row.transaction_type != "DEPOSIT" or row.transaction_id is None or not _is_abandoned(row):
        return False
    waiting = _unsent_pair(db, row, "WITHDRAWAL").first()
    if waiting is None:
        return False
    withdrawal = _claim(db, waiting.id)
    if withdrawal is None:
        return False
    db.delete(withdrawal)
    db.delete(row)
    return True


def _classify(exc: Exception) -> str:
    """실패를 OFFLINE / SERVER_ERROR / PERMANENT로 나눈다(DENIED는 행·호출자를 알아야 해 `_send`가 가른다)."""
    if isinstance(exc, growlio_client.GrowlioNotConfiguredError):
        return OFFLINE
    status = getattr(exc, "upstream_status", None)
    if status is None or status in _OFFLINE_STATUSES:
        return OFFLINE
    if status >= 500:
        return SERVER_ERROR
    return PERMANENT


def _commit_or_rollback(db: Session, row_id: int) -> None:
    """전송 결과 기록 커밋 — 실패해도 raise하지 않는다. 호출자의 거래는 이미 커밋된 뒤라 여기서 터지면 저장에 성공한
    요청이 500으로 응답된다. 기록을 잃은 행은 다음 재전송이 같은 external_ref로 보내 growlio가 한 번만 기록한다."""
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("growlio_push_record_failed queue_id=%s", row_id)


def _send(
    db: Session,
    row: GrowlioPushQueue,
    bearer_token: str,
    *,
    user_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> str:
    """한 행을 보내고 결과(SENT / OFFLINE / SERVER_ERROR / DENIED / PERMANENT)를 돌려준다. 절대 raise하지 않는다.
    `user_id`는 토큰 주인 — 공동 행의 403/404를 그 사람만의 거부(DENIED)로 볼지 가르는 데 쓴다."""
    now = now or now_kst()
    row_id = row.id
    try:
        growlio_client.push_transaction(
            bearer_token,
            row.growlio_account_id,
            row.transaction_type,
            row.amount,
            row.transaction_date,
            external_ref=external_ref(row),
        )
    except (growlio_client.GrowlioNotConfiguredError, growlio_client.GrowlioRequestError) as exc:
        result = _classify(exc)
        if result == SERVER_ERROR:
            row.server_errors += 1
        elif result == PERMANENT:
            # 다른 활성 사용자가 없으면(배우자 제거) 거부도 행의 문제다 — 남겨 두면 아무도 못 보내고 배너에도 안 뜬다.
            first_denial = (
                row.owner_user_id is None
                and row.denied_user_id is None
                and user_id is not None
                and getattr(exc, "upstream_status", None) in _DENIED_STATUSES
                and _other_active_user_exists(db, user_id)
            )
            if first_denial:
                row.denied_user_id = user_id
                result = DENIED
            else:
                row.attempts += 1
        row.last_error = str(exc)[:200]
        _drop_withdrawals_of_abandoned(db, row)
        _commit_or_rollback(db, row_id)
        return result
    row.sent_at = now
    _commit_or_rollback(db, row_id)
    return SENT


def send(
    db: Session,
    row: GrowlioPushQueue,
    bearer_token: str,
    now: datetime | None = None,
    user_id: uuid.UUID | None = None,
) -> bool:
    """한 행을 growlio에 보낸다. 성공(새로 기록됐거나 이미 기록돼 있던 경우 모두)이면 sent_at을 채우고 True.
    실패는 last_error를 남기고 False(카운터 규칙은 `_send`). 절대 raise하지 않는다."""
    return _send(db, row, bearer_token, user_id=user_id, now=now) == SENT


def _claim(db: Session, row_id: int, query=None) -> GrowlioPushQueue | None:
    """아직 안 보낸 그 행을 행 잠금으로 가져온다 — 다른 요청·백그라운드 재전송이 잡고 있으면 None. 잠금은 `_send`의
    커밋까지라 같은 행을 두 곳에서 동시에 보내지 않는다(external_ref를 모르는 구버전 growlio는 두 번 기록한다).
    잠근 뒤의 값으로 세션 객체를 덮는다(`populate_existing`) — 잠금 전에 읽어 둔 객체(`retry`의 존재 확인, 커밋 뒤
    `send_staged`의 행)의 낡은 카운터에 +1 하지 않게. SQLite(테스트)는 FOR UPDATE를 무시한다."""
    if query is None:
        query = db.query(GrowlioPushQueue).filter(GrowlioPushQueue.sent_at.is_(None))
    return (
        query.filter(GrowlioPushQueue.id == row_id)
        .with_for_update(skip_locked=True)
        .populate_existing()
        .one_or_none()
    )


def send_staged(
    db: Session, row: GrowlioPushQueue, bearer_token: str | None, *, caller_id: uuid.UUID | None = None
) -> str:
    """커밋된 큐 행을 바로 보내 보고 결과를 돌려준다 — SENT·LEFT가 아니면 호출자가 경고 헤더를 띄운다
    (`needs_warning`). 토큰이 없으면(예약 작업 등) 보내지 않고 남겨 둔다(NO_TOKEN) — 다음 화면 로드 때 `flush_pending`이
    보낸다. 배우자 소유 상품의 행은 호출자 토큰으로 보내지 않는다(LEFT — 그 growlio 계좌를 모르는 토큰이라 확정 오류만
    쌓인다) — 배우자의 다음 화면 로드 때 보낸다."""
    if not bearer_token:
        return NO_TOKEN
    if row.owner_user_id is not None and caller_id is not None and row.owner_user_id != caller_id:
        return LEFT
    if _claim(db, row.id) is None:
        return LEFT  # 이미 보냈거나 다른 재전송이 지금 보내는 중
    if _waits_for_deposit(db, row):
        db.rollback()  # 잠금 해제 — 입금이 나간 뒤 flush_pending이 순서대로 보낸다
        return WAITING
    result = _send(db, row, bearer_token, user_id=caller_id)
    if result != SENT:
        logger.warning(
            "growlio_push_queued queue_id=%s type=%s amount=%s (거래는 정상 저장됨, 다음 화면 로드 때 재전송)",
            row.id,
            row.transaction_type,
            row.amount,
        )
    return result


def needs_warning(result: str) -> bool:
    """`send_staged` 결과가 응답에 growlio 미반영 경고를 붙여야 하는 것인지."""
    return result not in (SENT, LEFT)


def send_staged_for(
    db: Session,
    tx: Transaction,
    rows: list[GrowlioPushQueue | None],
    bearer_token: str | None,
    caller_id: uuid.UUID | None = None,
) -> bool:
    """커밋 뒤에 호출 — 거래와 같은 커밋으로 남긴 growlio 큐 행(`growlio_push_service.stage`)을 바로 보내 본다.

    growlio가 잠들어있거나 응답하지 않아도 가계부 저장 자체는 이미 끝난 뒤이므로 절대 raise하지 않는다 — 보내지
    못한 동작은 큐에 남아 다음 화면 로드 때 재전송되고, 이번 응답에는 tx의 비영속 플래그
    `Transaction.growlio_sync_failed`(모델에 선언된 클래스 속성, DB 컬럼 아님)를 True로 세팅해 라우터가 응답 헤더로
    알린다(TransactionOut 스키마 변경 없이 소비). 토큰이 없으면(예약 작업 등) 큐에만 남긴다. 배우자 소유 상품의 행은
    호출자 토큰으로 보내지 않는다(`caller_id`, growlio_push_service.send_staged).

    growlio가 지금 받지 못하면(OFFLINE) True — 여러 건을 보내는 호출자(일괄 삭제)가 나머지를 큐에 맡기는 신호다.
    입금 대기·그 행만의 오류는 다음 행과 무관하므로 False(`flush_pending`과 같은 기준).
    """
    offline = False
    for row in rows:
        if row is None:
            continue
        result = send_staged(db, row, bearer_token, caller_id=caller_id)
        if needs_warning(result) and bearer_token:
            tx.growlio_sync_failed = True
        offline = offline or result == OFFLINE
    return offline


def _abandoned():
    """`_is_abandoned`의 SQL 판정."""
    return or_(GrowlioPushQueue.attempts >= MAX_ATTEMPTS, GrowlioPushQueue.server_errors >= MAX_SERVER_ERRORS)


def pending_query(db: Session, user_id: uuid.UUID):
    """`user_id`의 토큰으로 자동 재전송할 행 — 안 보냈고, 포기하지 않았고, 호출자·공동 소유이고, 이 사용자가 거부한
    공동 행이 아닌 것."""
    return (
        db.query(GrowlioPushQueue)
        .filter(
            GrowlioPushQueue.sent_at.is_(None),
            not_(_abandoned()),
            _owned_by(user_id),
            or_(GrowlioPushQueue.denied_user_id.is_(None), GrowlioPushQueue.denied_user_id != user_id),
        )
        .order_by(GrowlioPushQueue.id)
    )


def flush_pending(bearer_token: str, user_id: uuid.UUID, *, now: datetime | None = None) -> int:
    """남은 행을 오래된 순으로 다시 보낸다(최대 FLUSH_BATCH건). 화면 로드 시 BackgroundTasks로 불린다 — 자체 세션을
    열고 절대 raise하지 않는다. growlio가 지금 받지 못하면(OFFLINE) 첫 실패에서 멈춘다(매 행마다 타임아웃을 기다리지
    않게). 5xx·확정 오류·거부는 그 행만의 문제일 수 있어 건너뛰고 다음 행을 보낸다 — 행 하나가 큐 전체를 막지 않게.
    행은 하나씩 잠가 가져온다(`_claim`과 같은 이유) — 다른 요청이 보내는 중인 행은 건너뛴다. 보낸 건수를 반환한다."""
    from app.database import SessionLocal

    now = now or now_kst()
    db = SessionLocal()
    sent = 0
    last_id = 0
    try:
        for _ in range(FLUSH_BATCH):
            row = (
                pending_query(db, user_id)
                .filter(GrowlioPushQueue.id > last_id)
                .with_for_update(skip_locked=True)
                .first()
            )
            if row is None:
                break
            last_id = row.id
            if _waits_for_deposit(db, row):
                db.rollback()  # 앞선 입금이 이번에 못 나갔다 — 출금은 다음 재전송에서
                continue
            result = _send(db, row, bearer_token, user_id=user_id, now=now)
            if result == OFFLINE:
                break
            if result == SENT:
                sent += 1
    except Exception:  # fire-and-forget 백그라운드 작업
        db.rollback()
        logger.exception("growlio_push_flush_failed")
    finally:
        db.close()
    return sent


def unsent_account_ids(db: Session) -> set[str]:
    """아직 보내지 못한(대기·포기) 큐 행이 있는 growlio 계좌 — 그 계좌의 growlio 잔액에는 nestlio 입출금이 빠져 있다."""
    rows = db.query(GrowlioPushQueue.growlio_account_id).filter(GrowlioPushQueue.sent_at.is_(None)).distinct()
    return {account_id for (account_id,) in rows}


def _owned_by(user_id: uuid.UUID):
    return or_(GrowlioPushQueue.owner_user_id.is_(None), GrowlioPushQueue.owner_user_id == user_id)


def list_failed(db: Session, user_id: uuid.UUID) -> list[dict]:
    """자동 재전송을 포기한 행(확정 오류 MAX_ATTEMPTS회 또는 5xx MAX_SERVER_ERRORS회, 호출자·공동 소유) — 자산 화면 경고용.
    상품 이름은 같은 growlio 계좌에 연동된 저축상품에서 찾는다(상품이 지워졌으면 None)."""
    rows = (
        db.query(GrowlioPushQueue)
        .filter(
            GrowlioPushQueue.sent_at.is_(None),
            _abandoned(),
            _owned_by(user_id),
        )
        .order_by(GrowlioPushQueue.id)
        .all()
    )
    account_ids = {row.growlio_account_id for row in rows}
    names = (
        dict(
            db.query(SavingsProduct.growlio_account_id, SavingsProduct.name)
            .filter(SavingsProduct.growlio_account_id.in_(account_ids))
            # 같은 계좌에 예전(비활성) 상품이 남아 있을 수 있다 — dict는 나중 행이 이기므로 활성·최신이 마지막에 오게
            .order_by(SavingsProduct.is_active, SavingsProduct.id)
            .all()
        )
        if account_ids
        else {}
    )
    return [
        {
            "id": row.id,
            "product_name": names.get(row.growlio_account_id),
            "transaction_type": row.transaction_type,
            "amount": row.amount,
            "transaction_date": row.transaction_date,
            "last_error": row.last_error,
        }
        for row in rows
    ]


def retry(db: Session, row_id: int, user_id: uuid.UUID, bearer_token: str) -> bool:
    """포기한 행을 사용자가 다시 보낸다. 성공하면 True. 일시 오류(OFFLINE·5xx)면 카운터를 비워 자동 재전송에 맡기고,
    확정 오류·거부면 포기 상태 그대로 새 사유와 함께 목록에 남긴다. 카운터는 결과가 나온 뒤에만 바꾼다 — 먼저 비우면
    결과 기록 커밋이 실패했을 때 포기 상태가 풀린 채 남는다."""
    query = db.query(GrowlioPushQueue).filter(GrowlioPushQueue.sent_at.is_(None), _owned_by(user_id))
    if query.filter(GrowlioPushQueue.id == row_id).one_or_none() is None:
        raise NotFoundError("다시 보낼 growlio 반영 내역을 찾을 수 없습니다.")
    row = _claim(db, row_id, query)
    if row is None:
        return False  # 다른 요청이 지금 보내는 중 — 목록 새로고침에 맡긴다
    result = _send(db, row, bearer_token, user_id=user_id)
    if inspect(row).was_deleted:
        return False  # 기다리던 출금과 함께 지운 입금(`_drop_withdrawals_of_abandoned`) — 목록에서 사라진다
    if result in (OFFLINE, SERVER_ERROR):
        row.attempts = 0
        row.server_errors = 0
        _commit_or_rollback(db, row.id)
    elif result in (PERMANENT, DENIED):
        row.attempts = max(row.attempts, MAX_ATTEMPTS)
        _commit_or_rollback(db, row.id)
    return result == SENT
