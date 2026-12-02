import logging
import uuid
from datetime import datetime, timedelta

from fastapi import BackgroundTasks
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, selectinload

from app.errors import PartialFailureError
from app.models.event import Event
from app.models.notification_log import NotificationLog
from app.models.user import User
from app.services import (
    email_templates,
    event_service,
    notification_log_service,
    notification_service,
    notification_settings_service,
)
from app.utils.dates import now_kst

logger = logging.getLogger(__name__)

NOTIF_TYPE = "event_reminder"
# 등록·수정·삭제 알림. 켜고 끄는 설정은 NOTIF_TYPE을 함께 쓰고, 종류만 나눠 리마인더 dedup(_already_notified_pairs)과 섞이지 않게 한다.
CHANGE_NOTIF_TYPE = "event_change"


def send_due_reminders(db: Session, now: datetime, window_minutes: int = 30) -> int:
    """Remind about occurrences whose reminder time has arrived (or arrives within `window_minutes`)
    and whose event is still upcoming. Meant to be called by a periodic scheduler job — catch-up
    safe: a missed/delayed tick is recovered on the next run, and NotificationLog dedup prevents
    duplicate sends. 인앱 알림은 Google 연결과 무관하게 남고, 메일은 연결돼 있을 때만 간다.
    반환값은 이번 틱에 기록(=알림)한 리마인더 수. 일부가 실패하면 나머지를 보낸 뒤 PartialFailureError."""
    if not notification_settings_service.is_enabled(db, NOTIF_TYPE):
        return 0

    candidates = _candidate_events(db, now, window_minutes)
    due_pairs = [
        (event, occurrence) for event in candidates for occurrence in _due_occurrences(event, now, window_minutes)
    ]
    already_notified = _already_notified_pairs(
        db, {event.id for event, _ in due_pairs}, since=min((occ for _, occ in due_pairs), default=now)
    )
    reminded = failed = 0
    for event, occurrence in due_pairs:
        if (event.id, occurrence.isoformat()) in already_notified:
            continue
        try:
            if _remind(db, event, occurrence):
                reminded += 1
        except Exception:
            # 한 건의 실패가 세션을 오염시켜 나머지 리마인더의 log_sent 커밋까지 막지 않도록 롤백.
            db.rollback()
            failed += 1
            logger.exception("event_reminder_failed event_id=%s", event.id)
    if failed:
        raise PartialFailureError("일정 리마인더", failed, reminded)
    return reminded


def _candidate_events(db: Session, now: datetime, window_minutes: int) -> list[Event]:
    """이번 틱에 리마인더가 나갈 수 있는 일정만 DB에서 고른다 — 리마인더가 있는 일정 전체(지난 일정 포함)를
    매 틱 로드하지 않기 위해. 발송 대상 회차는 now < 회차 ≤ now + 리마인더 오프셋 + window이므로
    가장 큰 오프셋으로 잡은 horizon까지만 본다(정확한 판정은 _due_occurrences가 일정별 오프셋으로 한다).
    - 단건: 시작이 (now, horizon] 안이고 아직 완료 전
    - 반복: 첫 회차가 horizon 이전이고, 반복 종료일이 없거나 오늘 이후"""
    max_lead = db.query(func.max(Event.reminder_minutes_before)).scalar()
    if max_lead is None:
        return []
    horizon = now + timedelta(minutes=max_lead + window_minutes)
    return (
        db.query(Event)
        .options(selectinload(Event.occurrence_completions))
        .filter(
            Event.reminder_minutes_before.isnot(None),
            Event.start_at <= horizon,
            or_(
                and_(Event.frequency == "once", Event.start_at > now, Event.completed_at.is_(None)),
                and_(
                    Event.frequency != "once",
                    or_(Event.recurrence_end_date.is_(None), Event.recurrence_end_date >= now.date()),
                ),
            ),
        )
        .all()
    )


def _remind(db: Session, event: Event, occurrence: datetime) -> bool:
    body = email_templates.event_summary_text(event, occurrence)
    result = notification_service.send_email_best_effort(db, f"[Nestlio] 일정 리마인더: {event.title}", body)
    # Gmail 일시 오류("failed")면 기록하지 않는다 — "보냄"으로 남기면 장애 한 번에 리마인더가 영구
    # 유실된다. 기록이 없으면 다음 틱(일정 시작 전까지)에 다시 시도한다. 미연결·토큰 만료("skipped")는
    # 재시도해도 같으므로 인앱 알림만 남긴다.
    if result == "failed":
        return False
    notification_log_service.log_sent(
        db, NOTIF_TYPE, occurrence.isoformat(), related_id=event.id, related_type="event", detail=body
    )
    return True


def _due_occurrences(event: Event, now: datetime, window_minutes: int) -> list[datetime]:
    lead = timedelta(minutes=event.reminder_minutes_before)
    range_start = now.date()
    range_end = (now + lead + timedelta(days=1)).date()
    due = []
    for occurrence in event_service.occurrences_in_range(event, range_start, range_end):
        reminder_at = occurrence - lead
        # 리마인더 시각이 도래했고(윈도우 안에 들어왔고) 일정 자체는 아직 미래면 발송 대상.
        # 지난 틱이 밀려서 reminder_at이 now보다 과거여도 잡는다 — 중복은 dedup이 막는다. 이미 완료한 회차는 뺀다.
        if (
            reminder_at <= now + timedelta(minutes=window_minutes)
            and now < occurrence
            and event_service.occurrence_completed_at(event, occurrence) is None
        ):
            due.append(occurrence)
    return due


def _already_notified_pairs(db: Session, event_ids: set[int], *, since: datetime) -> set[tuple[int, str]]:
    """(event_id, occurrence.isoformat()) 쌍을 한 번의 쿼리로 모아온다 — occurrence마다
    notification_log_service.already_sent를 부르면 N+1이 된다. 키 규칙은 _remind의 log_sent와 같다.
    `since`(이번 대상 회차 중 가장 이른 것) 이후 키만 읽는다 — 반복 일정은 회차마다 기록이 쌓여, 거르지 않으면 매
    틱 그 일정의 리마인더 기록 전체를 읽는다. ISO 문자열은 시간순으로 정렬된다."""
    if not event_ids:
        return set()
    rows = (
        db.query(NotificationLog.related_id, NotificationLog.year_month)
        .filter(
            NotificationLog.notif_type == NOTIF_TYPE,
            NotificationLog.related_id.in_(event_ids),
            NotificationLog.year_month >= since.isoformat(),
        )
        .all()
    )
    return {(related_id, year_month) for related_id, year_month in rows}


def _log_change(db: Session, event: Event, actor_id: uuid.UUID, action_label: str, now: datetime) -> None:
    actor = db.get(User, actor_id)
    actor_name = f" ({actor.display_name})" if actor else ""
    notification_log_service.log_event(
        db,
        notif_type=CHANGE_NOTIF_TYPE,
        related_type="event",
        related_id=event.id,
        detail=f"{action_label}: {event.title}{actor_name}",
        actor_id=actor_id,
        now=now,
    )


def notify_other_spouse_best_effort(
    db: Session,
    event: Event,
    actor_id: uuid.UUID,
    action_label: str,
    now: datetime | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    """일정 생성·수정·삭제 직후 라우터가 호출한다. 알림함에 남겨 Gmail이 끊겨도 배우자가 알 수 있게 하고(행위자는
    바로 읽음), 메일은 설정된 수신자 중 행위자 본인 이메일을 빼고 보낸다 — 자기 자신에게 "방금 내가 한 행동"
    메일을 보낼 필요는 없다. 일정 알림 설정을 끄면 둘 다 보내지 않는다. 실패해도 일정은 이미 저장됐으니 로그만 남긴다."""
    try:
        if not notification_settings_service.is_enabled(db, NOTIF_TYPE):
            return
    except Exception:
        logger.exception("일정 알림 설정 조회 실패 (일정은 정상 저장됨): %s", event.title)
        return
    try:
        now = now or now_kst()
        _log_change(db, event, actor_id, action_label, now)
    except Exception:
        logger.exception("일정 인앱 알림 기록 실패 (일정은 정상 저장됨): %s", event.title)
    try:
        recipients = notification_settings_service.recipients_excluding(db, actor_id)
        body = email_templates.event_summary_text(event, event.start_at, header=action_label)
        notification_service.queue_email_best_effort(
            db,
            f"[Nestlio] {action_label}: {event.title}",
            body,
            to=recipients,
            background_tasks=background_tasks,
            today=(now or now_kst()).date(),
        )
    except Exception:
        logger.exception("일정 알림 이메일 처리 실패 (일정은 정상 저장됨): %s", event.title)
