"""처리 안 된 서버 오류(500)·실패한 예약 작업 기록과 알림 — 외부 오류 추적 서비스 대신.

부르는 곳은 둘이다: 전역 예외 핸들러(`app/exception_handlers.py`)와 예약 작업 실행부(`app/scheduler/runner.run`).
`record`는 `job_run_service._record`처럼 **자체 세션으로 남기고 절대 raise하지 않는다** — 기록 실패가 응답이나 잡을
더 망가뜨리면 안 되고, 실패한 요청의 세션 상태에 휩쓸려서도 안 된다.

같은 자리(`source`)·같은 예외 종류는 한 행(`fingerprint`)에 횟수만 올린다. 그날 처음 본 오류면 알림함에
`app_error`를 남기고(`NotificationLog` dedup, 키 = 날짜) 메일 문구를 돌려준다 — 메일은 호출자가
`send_notice_best_effort`로 보낸다(요청 중이면 응답 뒤 BackgroundTask로)."""

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.error_event import ErrorEvent
from app.services import notification_log_service

logger = logging.getLogger(__name__)

NOTIF_TYPE = "app_error"
RELATED_TYPE = "error_event"
RETENTION = timedelta(days=90)
SOURCE_MAX_LENGTH = 200
ERROR_TYPE_MAX_LENGTH = 100
MESSAGE_MAX_LENGTH = 500
REQUEST_ID_MAX_LENGTH = 64


@dataclass(frozen=True)
class ErrorNotice:
    subject: str
    body: str


def fingerprint(source: str, error_type: str) -> str:
    return hashlib.sha256(f"{source}|{error_type}".encode()).hexdigest()[:32]


def record(source: str, error: BaseException, *, now: datetime, request_id: str | None = None) -> ErrorNotice | None:
    """오류 한 건을 남긴다. 그날 처음 알리는 오류면 메일 문구를, 아니면 None을 돌려준다. 절대 raise하지 않는다."""
    from app.database import SessionLocal  # 테스트는 conftest가 app.database.SessionLocal을 바꾼다

    try:
        db = SessionLocal()
    except Exception:
        logger.warning("error_event_record_failed source=%s", source, exc_info=True)
        return None
    try:
        return _record(db, source, error, now=now, request_id=request_id)
    except Exception:
        db.rollback()
        logger.warning("error_event_record_failed source=%s", source, exc_info=True)
        return None
    finally:
        db.close()


def _record(db: Session, source: str, error: BaseException, *, now: datetime, request_id: str | None) -> ErrorNotice | None:
    source = source[:SOURCE_MAX_LENGTH]
    error_type = type(error).__name__[:ERROR_TYPE_MAX_LENGTH]
    message = str(error)[:MESSAGE_MAX_LENGTH]
    request_id = request_id[:REQUEST_ID_MAX_LENGTH] if request_id else None
    key = fingerprint(source, error_type)

    row = _find(db, key)
    if row is None:
        row = ErrorEvent(
            fingerprint=key,
            source=source,
            error_type=error_type,
            last_message=message,
            last_request_id=request_id,
            count=1,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(row)
        try:
            db.flush()
        except IntegrityError:
            # 같은 오류가 동시에 처음 나 다른 요청이 방금 첫 행을 만들었다 — 버리지 않고 그 행에 더한다
            db.rollback()
            row = _find(db, key)
            if row is None:
                raise
            _count_up(row, message, request_id, now)
    else:
        _count_up(row, message, request_id, now)
    db.query(ErrorEvent).filter(ErrorEvent.last_seen_at < now - RETENTION).delete(synchronize_session=False)
    db.commit()
    db.refresh(row)

    period_key = now.date().isoformat()
    if notification_log_service.already_sent(db, NOTIF_TYPE, period_key, row.id):
        return None
    from app.services import email_templates

    subject, body = email_templates.app_error_message(row.source, row.error_type, row.last_message, row.count, now)
    notification_log_service.log_sent(
        db, NOTIF_TYPE, period_key, related_id=row.id, related_type=RELATED_TYPE, detail=body
    )
    return ErrorNotice(subject, body)


def _find(db: Session, key: str) -> ErrorEvent | None:
    return db.query(ErrorEvent).filter(ErrorEvent.fingerprint == key).first()


def _count_up(row: ErrorEvent, message: str, request_id: str | None, now: datetime) -> None:
    # 동시에 같은 오류가 나도 횟수를 잃지 않게 SQL에서 더한다
    row.count = ErrorEvent.count + 1
    row.last_message = message
    row.last_request_id = request_id
    row.last_seen_at = now


def send_notice_best_effort(notice: ErrorNotice) -> None:
    """알림 메일 — 자체 세션, raise 안 함(BackgroundTask와 예약 작업 실행부가 부른다)."""
    from app.database import SessionLocal
    from app.services import notification_service

    try:
        db = SessionLocal()
    except Exception:
        logger.warning("error_event_notice_failed", exc_info=True)
        return
    try:
        notification_service.send_email_best_effort(db, notice.subject, notice.body)
    except Exception:
        logger.warning("error_event_notice_failed", exc_info=True)
    finally:
        db.close()


def list_recent(db: Session, limit: int = 20) -> list[ErrorEvent]:
    return db.query(ErrorEvent).order_by(ErrorEvent.last_seen_at.desc(), ErrorEvent.id.desc()).limit(limit).all()
