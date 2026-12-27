"""경조사 전날 알림 — 내일 있는 경조사 일정을 일정마다 한 번, 알림함에만. 그 사람에게 지난번 받은 돈(없으면 낸 돈)을 함께."""

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

from app.models.notification_log import NotificationLog
from app.services import (
    event_service,
    gift_ledger_service,
    notification_inbox_service,
    notification_reminder_service,
    notification_settings_service,
)

D = Decimal
check = notification_reminder_service.check_gift_event_upcoming
TODAY = date(2026, 7, 15)
TOMORROW = date(2026, 7, 16)


def _event(db, user, *, name="김민준", day=TOMORROW, kind="wedding", gift=True):
    return event_service.create_event(
        db,
        created_by=user.id,
        title=f"{name} 일정",
        start_at=datetime.combine(day, datetime.min.time()).replace(hour=12),
        gift_person_name=name if gift else None,
        gift_event_kind=kind if gift else None,
    )


def _gift(db, user, *, name="김민준", direction="received", day=date(2025, 3, 1), amount="100000"):
    return gift_ledger_service.create_gift(
        db,
        direction=direction,
        person_name=name,
        relation=None,
        event_kind="wedding",
        event_date=day,
        amount=D(amount),
        side_user_id=None,
        memo=None,
        transaction_id=None,
        record_transaction=False,
        category_id=None,
        created_by=user.id,
    )


def _logs(db):
    return (
        db.query(NotificationLog)
        .filter(NotificationLog.notif_type == "gift_event_upcoming")
        .order_by(NotificationLog.id)
        .all()
    )


def test_reminds_the_day_before_once_with_the_last_received_amount(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event = _event(db, user)
    _gift(db, user, day=date(2023, 5, 1), amount="50000")
    _gift(db, user, name=" 김민준 ", day=date(2025, 3, 1), amount="100000")  # 가장 최근 받은 돈

    with patch("app.services.notification_service.gmail_service.send_email") as send:
        assert check(db, today=date(2026, 7, 14)) == 0  # 이틀 전
        assert check(db, today=TODAY) == 1
        assert check(db, today=TODAY) == 0  # 같은 일정은 한 번만
    send.assert_not_called()  # 메일은 보내지 않는다

    [log] = _logs(db)
    assert (log.year_month, log.related_type, log.related_id) == ("2026-07-16", "event", event.id)
    assert log.detail == "내일 김민준 결혼식 — 지난번 받은 돈 100,000원"


def test_first_time_and_given_only_wording(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _event(db, user, name="이서연", kind="funeral")
    _event(db, user, name="박지훈", kind="first_birthday")
    _gift(db, user, name="박지훈", direction="given", day=date(2024, 1, 1), amount="50000")

    assert check(db, today=TODAY) == 2
    assert sorted(log.detail for log in _logs(db)) == [
        "내일 박지훈 돌잔치 — 받은 기록은 없고 지난번 낸 돈 50,000원",
        "내일 이서연 장례식 — 처음 주고받는 분이에요",
    ]


def test_skips_non_gift_events_other_days_and_already_given(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _event(db, user, name="병원", gift=False)
    _event(db, user, name="최유나", day=date(2026, 7, 17))  # 모레
    _event(db, user, name="정하늘", day=TODAY)  # 오늘 — 전날이 지났다
    _event(db, user, name="한지민")
    _gift(db, user, name="한지민", direction="given", day=date(2026, 7, 12))  # 미리 보냄

    assert check(db, today=TODAY) == 0


def test_job_running_after_midnight_says_today(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _event(db, user)

    # 7월 15일 20시 잡이 자정을 넘겨 16일 새벽에 돌았다 — 마감하는 날은 15일
    assert check(db, today=TOMORROW, closed_day=TODAY) == 1
    assert _logs(db)[0].detail == "오늘 김민준 결혼식 — 처음 주고받는 분이에요"


def test_toggle_off_sends_nothing(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _event(db, user)
    notification_settings_service.set_prefs(db, {"gift_event_upcoming": False}, user.id)

    assert check(db, today=TODAY) == 0
    assert _logs(db) == []


def test_inbox_gives_the_events_current_person_name(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    event = _event(db, user)
    gone = _event(db, user, name="이서연")
    check(db, today=TODAY)
    event_service.update_event(db, event.id, gift_person_name="김민준(대학)", gift_event_kind="wedding")
    event_service.delete_event(db, gone.id)

    items = {n["related_id"]: n for n in notification_inbox_service.list_notifications(db, user.id)}
    assert items[event.id]["gift_person_name"] == "김민준(대학)"
    assert items[gone.id]["gift_person_name"] is None  # 지운 일정
