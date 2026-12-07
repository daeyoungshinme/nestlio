from datetime import datetime, timedelta
from unittest.mock import patch

from app.models.error_event import ErrorEvent
from app.models.notification_log import NotificationLog
from app.services import error_event_service

NOW = datetime(2026, 8, 10, 12, 0)


def _rows(db):
    db.expire_all()
    return db.query(ErrorEvent).all()


def test_same_source_and_type_counts_up_on_one_row(seeded_db):
    db = seeded_db["db"]
    error_event_service.record("GET /api/v1/x/{id}", KeyError("a"), now=NOW, request_id="r1")
    error_event_service.record("GET /api/v1/x/{id}", KeyError("b"), now=NOW + timedelta(minutes=5), request_id="r2")
    error_event_service.record("GET /api/v1/x/{id}", ValueError("c"), now=NOW, request_id="r3")

    rows = sorted(_rows(db), key=lambda r: r.error_type)
    assert [(r.error_type, r.count) for r in rows] == [("KeyError", 2), ("ValueError", 1)]
    key_error = rows[0]
    assert key_error.first_seen_at == NOW and key_error.last_seen_at == NOW + timedelta(minutes=5)
    assert key_error.last_message == "'b'" and key_error.last_request_id == "r2"


def test_concurrent_first_occurrence_counts_up_instead_of_being_lost(seeded_db):
    """같은 오류가 동시에 처음 나면 둘 다 "행 없음"을 보고 INSERT한다 — 늦은 쪽이 유니크 위반으로 통째로 사라지지
    않고 먼저 만든 행의 횟수를 올린다."""
    db = seeded_db["db"]
    error_event_service.record("GET /api/v1/x", KeyError("a"), now=NOW)
    real_find = error_event_service._find
    calls = []

    def stale_first_read(session, key):
        calls.append(key)
        return None if len(calls) == 1 else real_find(session, key)

    with patch.object(error_event_service, "_find", side_effect=stale_first_read):
        error_event_service.record("GET /api/v1/x", KeyError("b"), now=NOW + timedelta(minutes=1), request_id="r2")

    [row] = _rows(db)
    assert (row.count, row.last_message, row.last_request_id) == (2, "'b'", "r2")


def test_notice_once_per_error_per_day_and_logged_to_inbox(seeded_db):
    db = seeded_db["db"]
    first = error_event_service.record("job:weekly-backup", RuntimeError("bucket"), now=NOW)
    again = error_event_service.record("job:weekly-backup", RuntimeError("bucket"), now=NOW + timedelta(hours=3))
    next_day = error_event_service.record("job:weekly-backup", RuntimeError("bucket"), now=NOW + timedelta(days=1))

    assert first is not None and "자동 작업 weekly-backup" in first.body
    assert first.subject == "[Nestlio] 앱 오류 - RuntimeError"
    assert again is None
    assert next_day is not None and "지금까지 3번" in next_day.body
    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == error_event_service.NOTIF_TYPE).all()
    assert [log.year_month for log in logs] == ["2026-08-10", "2026-08-11"]


def test_long_values_are_truncated_to_column_limits(seeded_db):
    db = seeded_db["db"]
    error_event_service.record("GET /" + "p" * 300, ValueError("m" * 900), now=NOW, request_id="r" * 100)

    (row,) = _rows(db)
    assert len(row.source) == error_event_service.SOURCE_MAX_LENGTH
    assert len(row.last_message) == error_event_service.MESSAGE_MAX_LENGTH
    assert len(row.last_request_id) == error_event_service.REQUEST_ID_MAX_LENGTH


def test_rows_older_than_retention_are_dropped_on_next_record(seeded_db):
    db = seeded_db["db"]
    error_event_service.record("job:old", RuntimeError(), now=NOW - timedelta(days=91))
    error_event_service.record("job:new", RuntimeError(), now=NOW)

    assert [r.source for r in _rows(db)] == ["job:new"]


def test_record_never_raises(seeded_db):
    with patch("app.database.SessionLocal", side_effect=RuntimeError("db down")):
        assert error_event_service.record("job:x", RuntimeError(), now=NOW) is None
    with patch.object(error_event_service, "_record", side_effect=RuntimeError("insert failed")):
        assert error_event_service.record("job:x", RuntimeError(), now=NOW) is None


def test_send_notice_uses_best_effort_mail_and_never_raises(seeded_db):
    notice = error_event_service.ErrorNotice("제목", "본문")
    with patch("app.services.notification_service.send_email_best_effort") as send:
        error_event_service.send_notice_best_effort(notice)
    assert send.call_args.args[1:] == ("제목", "본문")

    with patch("app.services.notification_service.send_email_best_effort", side_effect=RuntimeError("boom")):
        error_event_service.send_notice_best_effort(notice)  # 흡수


def test_list_recent_orders_by_last_seen(seeded_db):
    db = seeded_db["db"]
    error_event_service.record("job:a", RuntimeError(), now=NOW)
    error_event_service.record("job:b", RuntimeError(), now=NOW + timedelta(hours=1))

    assert [r.source for r in error_event_service.list_recent(db)] == ["job:b", "job:a"]
