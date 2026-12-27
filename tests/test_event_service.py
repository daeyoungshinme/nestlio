from datetime import date, datetime
from functools import partial
from unittest.mock import patch

import pytest

from app.errors import PartialFailureError
from app.models.event import Event
from app.models.event_occurrence_completion import EventOccurrenceCompletion
from app.models.notification_log import NotificationLog
from app.models.notification_read import NotificationRead
from app.services import (
    event_reminder_service,
    event_service,
    notification_log_service,
    notification_settings_service,
)
from app.services.gmail_service import GmailSendError
from tests.factories import make_user

_spouse2 = partial(make_user)


def test_occurrences_once_within_and_outside_range(seeded_db):
    user = seeded_db["user"]
    event = event_service.create_event(
        seeded_db["db"], created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0)
    )

    assert event_service.occurrences_in_range(event, date(2026, 7, 1), date(2026, 7, 31)) == [
        datetime(2026, 7, 15, 10, 0)
    ]
    assert event_service.occurrences_in_range(event, date(2026, 8, 1), date(2026, 8, 31)) == []


def test_occurrences_weekly_expands_across_range(seeded_db):
    user = seeded_db["user"]
    event = event_service.create_event(
        seeded_db["db"],
        created_by=user.id,
        title="장보기",
        start_at=datetime(2026, 7, 1, 9, 0),
        frequency="weekly",
    )

    occurrences = event_service.occurrences_in_range(event, date(2026, 7, 1), date(2026, 7, 31))

    assert occurrences == [
        datetime(2026, 7, 1, 9, 0),
        datetime(2026, 7, 8, 9, 0),
        datetime(2026, 7, 15, 9, 0),
        datetime(2026, 7, 22, 9, 0),
        datetime(2026, 7, 29, 9, 0),
    ]


def test_occurrences_monthly_stops_at_recurrence_end_date(seeded_db):
    user = seeded_db["user"]
    event = event_service.create_event(
        seeded_db["db"],
        created_by=user.id,
        title="월간 정산",
        start_at=datetime(2026, 6, 1, 8, 0),
        frequency="monthly",
        recurrence_end_date=date(2026, 8, 15),
    )

    occurrences = event_service.occurrences_in_range(event, date(2026, 6, 1), date(2026, 12, 31))

    assert occurrences == [datetime(2026, 6, 1, 8, 0), datetime(2026, 7, 1, 8, 0), datetime(2026, 8, 1, 8, 0)]


def test_list_events_includes_recurring_occurrences_in_range(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db, created_by=user.id, title="장보기", start_at=datetime(2026, 7, 1, 9, 0), frequency="weekly"
    )
    event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0))

    results = event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))

    assert len(results) == 6  # 5 weekly occurrences + 1 single event
    assert results[0]["occurrence_start"] <= results[-1]["occurrence_start"]


def test_list_events_includes_multi_day_event_started_before_range(seeded_db):
    """7월 30일~8월 2일 여행은 8월 조회에도 담기고, 회차가 끝나는 시각을 함께 준다."""
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db,
        created_by=user.id,
        title="제주 여행",
        all_day=True,
        start_at=datetime(2026, 7, 30, 0, 0),
        end_at=datetime(2026, 8, 2, 0, 0),
    )
    event_service.create_event(
        db, created_by=user.id, title="지난 병원", start_at=datetime(2026, 7, 29, 10, 0), end_at=datetime(2026, 7, 29, 11, 0)
    )

    [trip] = event_service.list_events(db, date(2026, 8, 1), date(2026, 8, 31))
    assert trip["title"] == "제주 여행"
    assert (trip["occurrence_start"], trip["occurrence_end"]) == (datetime(2026, 7, 30), datetime(2026, 8, 2))
    assert event_service.list_events(db, date(2026, 8, 3), date(2026, 8, 31)) == []


def test_recurring_multi_day_occurrence_keeps_its_length(seeded_db):
    """매주 금 18시~일 12시 — 월요일부터 조회해도 직전 주말에 걸친 회차가 담기고, 회차마다 같은 길이로 끝난다."""
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db,
        created_by=user.id,
        title="본가",
        start_at=datetime(2026, 7, 3, 18, 0),
        end_at=datetime(2026, 7, 5, 12, 0),
        frequency="weekly",
    )

    results = event_service.list_events(db, date(2026, 7, 12), date(2026, 7, 18))
    assert [(r["occurrence_start"], r["occurrence_end"]) for r in results] == [
        (datetime(2026, 7, 10, 18, 0), datetime(2026, 7, 12, 12, 0)),
        (datetime(2026, 7, 17, 18, 0), datetime(2026, 7, 19, 12, 0)),
    ]


def test_last_recurring_occurrence_spanning_into_range_is_listed(seeded_db):
    """반복 종료일(7-31)이 8월 앞이어도 7-31 출발 1박 회차는 8월 1일에 걸친다."""
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db,
        created_by=user.id,
        title="출장",
        start_at=datetime(2026, 7, 3, 9, 0),
        end_at=datetime(2026, 7, 4, 18, 0),
        frequency="weekly",
        recurrence_end_date=date(2026, 7, 31),
    )
    [row] = event_service.list_events(db, date(2026, 8, 1), date(2026, 8, 31))
    assert (row["occurrence_start"], row["occurrence_end"]) == (datetime(2026, 7, 31, 9, 0), datetime(2026, 8, 1, 18, 0))


def test_event_without_end_has_no_occurrence_end(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0))
    [row] = event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))
    assert row["occurrence_end"] is None


def test_create_update_delete_event(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event = event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0))

    updated = event_service.update_event(
        db,
        event.id,
        title="병원 (변경)",
        description=None,
        location=None,
        all_day=False,
        start_at=datetime(2026, 7, 16, 11, 0),
        end_at=None,
        frequency="once",
        recurrence_end_date=None,
        reminder_minutes_before=None,
    )
    assert updated.title == "병원 (변경)"
    assert updated.start_at == datetime(2026, 7, 16, 11, 0)

    deleted = event_service.delete_event(db, event.id)
    assert deleted.title == "병원 (변경)"  # 배우자 알림용으로 삭제된 객체를 돌려준다
    assert db.get(Event, event.id) is None
    assert event_service.delete_event(db, event.id) is None


def test_create_and_update_event_assignee(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse2 = _spouse2(db)

    event = event_service.create_event(
        db, created_by=user.id, title="장보기", start_at=datetime(2026, 7, 15, 10, 0), assignee_id=user.id
    )
    assert event.assignee_id == user.id

    updated = event_service.update_event(
        db,
        event.id,
        title="장보기",
        description=None,
        location=None,
        all_day=False,
        start_at=datetime(2026, 7, 15, 10, 0),
        end_at=None,
        frequency="once",
        recurrence_end_date=None,
        reminder_minutes_before=None,
        assignee_id=spouse2.id,
    )
    assert updated.assignee_id == spouse2.id

    # assignee_id=None -> 공동(두 사람 모두 담당)
    reset = event_service.update_event(
        db,
        event.id,
        title="장보기",
        description=None,
        location=None,
        all_day=False,
        start_at=datetime(2026, 7, 15, 10, 0),
        end_at=None,
        frequency="once",
        recurrence_end_date=None,
        reminder_minutes_before=None,
        assignee_id=None,
    )
    assert reset.assignee_id is None


def test_set_completed_toggles_completed_at(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event = event_service.create_event(db, created_by=user.id, title="장보기", start_at=datetime(2026, 7, 15, 10, 0))
    assert event.completed_at is None

    done = event_service.set_completed(db, event.id, completed=True, now=datetime(2026, 7, 15, 12, 0))
    assert done["completed_at"] == datetime(2026, 7, 15, 12, 0)

    undone = event_service.set_completed(db, event.id, completed=False)
    assert undone["completed_at"] is None

    assert event_service.set_completed(db, 999999, completed=True) is None


_SEND = "app.services.notification_service.gmail_service.send_email"


def _event_with_reminder(db, user, title="병원"):
    return event_service.create_event(
        db, created_by=user.id, title=title, start_at=datetime(2026, 7, 15, 10, 0), reminder_minutes_before=60
    )


def _reminder_logs(db):
    return db.query(NotificationLog).filter(NotificationLog.notif_type == "event_reminder").all()


@patch(_SEND)
def test_crud_itself_sends_no_mail_and_notify_excludes_actor(mock_send, seeded_db, gmail_connected):
    """배우자 알림은 라우터가 저장 뒤 따로 부른다 — event_service(CRUD)는 알림 모듈에 의존하지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    spouse2 = _spouse2(db)

    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))
    mock_send.assert_not_called()

    event_reminder_service.notify_other_spouse_best_effort(db, event, user.id, "새 일정이 등록되었습니다")
    mock_send.assert_called_once()
    args, kwargs = mock_send.call_args
    assert kwargs["to"] == [spouse2.email]
    assert args[0] == "[Nestlio] 새 일정이 등록되었습니다: 여행"


@patch(_SEND, side_effect=RuntimeError("boom"))
def test_notify_other_spouse_swallows_unexpected_errors(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))

    event_reminder_service.notify_other_spouse_best_effort(db, event, user.id, "일정이 변경되었습니다")  # no raise


@patch(_SEND)
def test_notify_other_spouse_skips_mail_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))

    event_reminder_service.notify_other_spouse_best_effort(db, event, user.id, "새 일정이 등록되었습니다")

    mock_send.assert_not_called()


@patch(_SEND)
def test_send_due_reminders_is_deduped(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    event = _event_with_reminder(db, user)

    now = datetime(2026, 7, 15, 9, 0)
    first = event_reminder_service.send_due_reminders(db, now=now, window_minutes=15)
    second = event_reminder_service.send_due_reminders(db, now=now, window_minutes=15)

    assert first == 1
    assert second == 0
    assert mock_send.call_count == 1
    [log] = _reminder_logs(db)
    assert (log.related_type, log.related_id, log.year_month) == ("event", event.id, "2026-07-15T10:00:00")
    assert "병원" in log.detail  # 인앱 알림함에 리마인더 내용이 보인다


def test_already_notified_pairs_reads_only_keys_since_earliest_due(seeded_db):
    """반복 일정은 회차마다 기록이 쌓인다 — 이번 대상 회차 이전 기록은 읽지 않는다(dedup엔 영향 없음)."""
    db = seeded_db["db"]
    for key in ("2026-06-01T10:00:00", "2026-07-15T10:00:00", "2026-07-22T10:00:00"):
        notification_log_service.log_sent(db, event_reminder_service.NOTIF_TYPE, key, related_id=7, related_type="event")

    pairs = event_reminder_service._already_notified_pairs(db, {7}, since=datetime(2026, 7, 15, 10, 0))

    assert pairs == {(7, "2026-07-15T10:00:00"), (7, "2026-07-22T10:00:00")}


@patch(_SEND)
def test_send_due_reminders_wide_window_catches_delayed_tick(mock_send, seeded_db, gmail_connected):
    """리마인더 시각(09:00)을 겨냥한 cron 틱이 통째로 밀려도, 다음 틱이 30분 윈도우로
    소급해서 잡아야 한다 — GitHub Actions cron이 best-effort라서."""
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    _event_with_reminder(db, user)

    # 09:00 틱은 누락됐고 09:20에야 실행됨 — 15분 윈도우였다면 놓쳤을 것
    late = event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 20), window_minutes=30)
    assert late == 1


@patch(_SEND)
def test_send_due_reminders_retries_after_gmail_failure(mock_send, seeded_db, gmail_connected):
    """Gmail 일시 장애로 실패한 리마인더는 기록되지 않아 다음 틱에 다시 보낸다."""
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    _event_with_reminder(db, user)

    mock_send.side_effect = GmailSendError("gmail down")
    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0)) == 0
    assert _reminder_logs(db) == []

    mock_send.side_effect = None
    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 15)) == 1


@patch(_SEND)
def test_one_unexpected_reminder_error_does_not_block_others(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    _event_with_reminder(db, user, title="병원")
    _event_with_reminder(db, user, title="미용실")

    mock_send.side_effect = [RuntimeError("boom"), None]
    # 나머지는 보내고, 끝에 실패를 알린다(잡이 초록불로 끝나지 않게).
    with pytest.raises(PartialFailureError) as exc_info:
        event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0))
    assert (exc_info.value.failed, exc_info.value.done) == (1, 1)
    assert len(_reminder_logs(db)) == 1


@patch(_SEND)
def test_reminders_still_logged_in_app_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    """Gmail이 끊겨도 인앱 리마인더는 남는다 — 메일만 건너뛴다(재시도해도 같으므로 다시 시도하지 않음)."""
    db, user = seeded_db["db"], seeded_db["user"]
    _event_with_reminder(db, user)

    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0)) == 1
    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 15)) == 0
    mock_send.assert_not_called()
    assert len(_reminder_logs(db)) == 1


def test_reminder_scan_loads_only_events_that_can_be_due(seeded_db):
    """매 틱 리마인더 있는 일정 전체를 로드하지 않는다 — 지난 단건, 먼 미래 단건, 끝난 반복 일정은 후보에서 빠지고
    오래전에 시작한 진행 중 반복 일정은 남는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    now = datetime(2026, 7, 15, 9, 0)

    def make(title, start_at, **kwargs):
        return event_service.create_event(
            db, created_by=user.id, title=title, start_at=start_at, reminder_minutes_before=60, **kwargs
        )

    due_once = make("곧", datetime(2026, 7, 15, 10, 0))
    make("지난", datetime(2026, 7, 1, 10, 0))
    make("먼 미래", datetime(2026, 9, 1, 10, 0))
    weekly = make("매주", datetime(2025, 1, 1, 10, 0), frequency="weekly")
    make("끝난 매주", datetime(2025, 1, 1, 10, 0), frequency="weekly", recurrence_end_date=date(2026, 7, 1))
    event_service.create_event(db, created_by=user.id, title="리마인더 없음", start_at=datetime(2026, 7, 15, 9, 30))

    candidates = event_reminder_service._candidate_events(db, now, window_minutes=30)

    assert {event.id for event in candidates} == {due_once.id, weekly.id}


@patch(_SEND)
def test_reminder_scan_horizon_uses_largest_offset(mock_send, seeded_db, gmail_disconnected):
    """horizon은 가장 큰 리마인더 오프셋 기준 — 하루 전 리마인더 일정도 후보에 든다."""
    db, user = seeded_db["db"], seeded_db["user"]
    day_before = event_service.create_event(
        db, created_by=user.id, title="이사", start_at=datetime(2026, 7, 16, 9, 0), reminder_minutes_before=24 * 60
    )

    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0)) == 1
    [log] = _reminder_logs(db)
    assert log.related_id == day_before.id


def _change_logs(db):
    return db.query(NotificationLog).filter_by(notif_type="event_change").all()


def test_notify_other_spouse_logs_inbox_even_without_gmail(seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse2 = _spouse2(db)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))

    event_reminder_service.notify_other_spouse_best_effort(
        db, event, user.id, "새 일정이 등록되었습니다", now=datetime(2026, 7, 1, 9, 0)
    )

    log = _change_logs(db)[0]
    assert log.detail == "새 일정이 등록되었습니다: 여행 (Spouse 1)"
    assert (log.related_type, log.related_id) == ("event", event.id)
    assert log.year_month == "2026-07-01T09:00:00"
    assert db.query(NotificationRead).filter_by(notification_log_id=log.id, user_id=user.id).count() == 1
    assert db.query(NotificationRead).filter_by(notification_log_id=log.id, user_id=spouse2.id).count() == 0


@patch("app.services.notification_service.gmail_service.send_email")
def test_notify_other_spouse_respects_event_reminder_pref(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    notification_settings_service.set_prefs(db, {"event_reminder": False}, user.id)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))

    event_reminder_service.notify_other_spouse_best_effort(db, event, user.id, "새 일정이 등록되었습니다")

    mock_send.assert_not_called()
    assert _change_logs(db) == []


@patch("app.services.notification_service.gmail_service.send_email")
def test_inbox_failure_rolls_back_and_still_mails(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))

    with patch("app.services.notification_log_service.NotificationRead", side_effect=RuntimeError("db down")):
        event_reminder_service.notify_other_spouse_best_effort(db, event, user.id, "새 일정이 등록되었습니다")

    mock_send.assert_called_once()
    assert _change_logs(db) == []
    assert db.get(Event, event.id).title == "여행"


@patch("app.services.notification_service.gmail_service.send_email")
def test_completed_one_off_event_gets_no_reminder(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    event = event_service.create_event(
        db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0), reminder_minutes_before=60
    )
    event_service.set_completed(db, event.id, completed=True, now=datetime(2026, 7, 15, 8, 0))

    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 30)) == 0
    mock_send.assert_not_called()

    # 완료를 취소하면 다시 알린다
    event_service.set_completed(db, event.id, completed=False)
    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 30)) == 1


# --- 반복 일정 회차별 완료 --------------------------------------------------------------------------


def _weekly(seeded_db, **kwargs):
    return event_service.create_event(
        seeded_db["db"],
        created_by=seeded_db["user"].id,
        title="장보기",
        start_at=datetime(2026, 7, 1, 9, 0),
        frequency="weekly",
        **kwargs,
    )


def _completed_by_date(db):
    return {
        item["occurrence_start"].date(): item["completed_at"]
        for item in event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))
    }


def test_completing_one_occurrence_leaves_others_open(seeded_db):
    db = seeded_db["db"]
    event = _weekly(seeded_db)
    at = datetime(2026, 7, 8, 12, 0)

    result = event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8), now=at)

    assert result["completed_at"] == at
    assert result["occurrence_start"] == datetime(2026, 7, 8, 9, 0)
    assert db.get(Event, event.id).completed_at is None
    assert _completed_by_date(db) == {
        date(2026, 7, 1): None,
        date(2026, 7, 8): at,
        date(2026, 7, 15): None,
        date(2026, 7, 22): None,
        date(2026, 7, 29): None,
    }


def test_uncompleting_occurrence_and_repeating_are_idempotent(seeded_db):
    db = seeded_db["db"]
    event = _weekly(seeded_db)
    first = datetime(2026, 7, 8, 12, 0)

    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8), now=first)
    again = event_service.set_completed(
        db, event.id, completed=True, occurrence_date=date(2026, 7, 8), now=datetime(2026, 7, 9, 12, 0)
    )
    assert again["completed_at"] == first  # 먼저 체크한 시각 유지

    undone = event_service.set_completed(db, event.id, completed=False, occurrence_date=date(2026, 7, 8))
    assert undone["completed_at"] is None
    assert event_service.set_completed(db, event.id, completed=False, occurrence_date=date(2026, 7, 8))[
        "completed_at"
    ] is None


@pytest.mark.parametrize("occurrence_date", [None, date(2026, 7, 2), date(2026, 6, 24)])
def test_recurring_completion_requires_real_occurrence(seeded_db, occurrence_date):
    event = _weekly(seeded_db)

    with pytest.raises(event_service.EventOccurrenceNotFoundError):
        event_service.set_completed(seeded_db["db"], event.id, completed=True, occurrence_date=occurrence_date)


def test_changing_event_time_keeps_occurrence_completion(seeded_db):
    db = seeded_db["db"]
    event = _weekly(seeded_db)
    at = datetime(2026, 7, 8, 12, 0)
    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8), now=at)

    event_service.update_event(db, event.id, start_at=datetime(2026, 7, 1, 18, 0))

    assert _completed_by_date(db)[date(2026, 7, 8)] == at


def test_deleting_event_removes_occurrence_completions(seeded_db):
    db = seeded_db["db"]
    event = _weekly(seeded_db)
    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8))

    deleted = event_service.delete_event(db, event.id)

    assert deleted.title == "장보기"
    assert db.query(EventOccurrenceCompletion).count() == 0


def test_list_events_loads_completions_without_n_plus_one(seeded_db, count_selects):
    db = seeded_db["db"]
    for _ in range(3):
        _weekly(seeded_db)
    db.expire_all()

    with count_selects() as n:
        event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))
    assert n[0] <= 2


@patch("app.services.notification_service.gmail_service.send_email")
def test_completed_occurrence_gets_no_reminder_but_next_does(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    event = _weekly(seeded_db, reminder_minutes_before=60)
    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8))

    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 8, 8, 30)) == 0
    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 8, 30)) == 1


def test_changing_frequency_drops_completions_that_are_no_longer_occurrences(seeded_db):
    """매주 → 매월로 바꾸면 7/8 회차는 없어진다 — 기록을 남기면 나중에 그 날짜가 다시 회차가 될 때 완료로 보인다."""
    db = seeded_db["db"]
    event = _weekly(seeded_db)  # 2026-07-01부터 매주
    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 1))
    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8))

    event_service.update_event(db, event.id, frequency="monthly")

    assert {c.occurrence_date for c in db.query(EventOccurrenceCompletion)} == {date(2026, 7, 1)}


def test_switching_between_once_and_recurring_clears_the_other_completion_state(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event = event_service.create_event(db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 1, 9, 0))
    event_service.set_completed(db, event.id, completed=True)

    event_service.update_event(db, event.id, frequency="weekly")
    assert db.get(Event, event.id).completed_at is None  # 단건 완료가 반복 일정에 남지 않는다

    event_service.set_completed(db, event.id, completed=True, occurrence_date=date(2026, 7, 8))
    event_service.update_event(db, event.id, frequency="once")
    assert db.query(EventOccurrenceCompletion).count() == 0


def test_list_events_skips_past_one_off_events_in_sql(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(db, created_by=user.id, title="지난 일정", start_at=datetime(2026, 5, 1, 9, 0))
    event_service.create_event(db, created_by=user.id, title="이번 달", start_at=datetime(2026, 7, 10, 9, 0))
    weekly = _weekly(seeded_db)

    titles = [r["title"] for r in event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))]

    assert "지난 일정" not in titles
    assert titles.count("이번 달") == 1
    assert titles.count(weekly.title) == 5


@patch(_SEND)
def test_send_due_reminders_without_any_reminder_events_does_nothing(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(db, created_by=user.id, title="리마인더 없음", start_at=datetime(2026, 7, 15, 10, 0))

    assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0), window_minutes=15) == 0
    mock_send.assert_not_called()


@patch(_SEND)
def test_send_due_reminders_is_off_when_reminder_notifications_are_disabled(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    _event_with_reminder(db, user)
    with patch.object(event_reminder_service.notification_settings_service, "is_enabled", return_value=False):
        assert event_reminder_service.send_due_reminders(db, now=datetime(2026, 7, 15, 9, 0), window_minutes=15) == 0
    mock_send.assert_not_called()
    assert db.query(NotificationLog).count() == 0


@patch(_SEND)
def test_notify_other_spouse_swallows_settings_lookup_failure(mock_send, seeded_db, gmail_connected):
    """알림 설정을 못 읽어도 일정 저장 응답을 깨지 않는다 — 알림만 건너뛴다."""
    db, user = seeded_db["db"], seeded_db["user"]
    _spouse2(db)
    event = event_service.create_event(db, created_by=user.id, title="여행", start_at=datetime(2026, 8, 1, 9, 0))
    with patch.object(event_reminder_service.notification_settings_service, "is_enabled", side_effect=RuntimeError("db")):
        event_reminder_service.notify_other_spouse_best_effort(
            db, event, user.id, "새 일정이 등록되었습니다", now=datetime(2026, 7, 15, 9, 0)
        )
    mock_send.assert_not_called()
    assert db.query(NotificationLog).count() == 0


def test_occurrences_yearly_keeps_feb_29_on_leap_years(seeded_db):
    user = seeded_db["user"]
    event = event_service.create_event(
        seeded_db["db"],
        created_by=user.id,
        title="결혼기념일",
        start_at=datetime(2024, 2, 29, 19, 0),
        frequency="yearly",
    )

    occurrences = event_service.occurrences_in_range(event, date(2025, 1, 1), date(2028, 12, 31))

    # 평년엔 28일, 윤년엔 다시 29일
    assert occurrences == [
        datetime(2025, 2, 28, 19, 0),
        datetime(2026, 2, 28, 19, 0),
        datetime(2027, 2, 28, 19, 0),
        datetime(2028, 2, 29, 19, 0),
    ]


def test_list_events_includes_yearly_event_started_long_ago(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    # 태어난 날로 적은 생일 — 오래전에 시작해도 그해 회차가 나온다
    birthday = event_service.create_event(
        db, created_by=user.id, title="엄마 생일", start_at=datetime(1960, 7, 20), all_day=True, frequency="yearly"
    )
    # 반복 종료일이 지난 매년 일정은 나오지 않는다
    event_service.create_event(
        db,
        created_by=user.id,
        title="끝난 모임",
        start_at=datetime(2020, 7, 10, 12, 0),
        frequency="yearly",
        recurrence_end_date=date(2025, 12, 31),
    )

    results = event_service.list_events(db, date(2026, 7, 1), date(2026, 7, 31))

    assert [(r["id"], r["occurrence_start"]) for r in results] == [(birthday.id, datetime(2026, 7, 20))]
