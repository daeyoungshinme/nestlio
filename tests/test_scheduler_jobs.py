"""app/scheduler/jobs.py의 실제 잡 본문 테스트 — tests/api/test_internal_jobs_api.py는 JOB_REGISTRY를
스텁으로 바꿔 인증/라우팅만 검증하므로, 여기서는 잡 함수를 직접 호출해 래퍼(_job)의 예외 전파와
안전망 잡의 단계별 에러 누적/롤백을 검증한다. 잡의 SessionLocal()은 conftest가 테스트 DB로 돌린다."""

import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.notification_log import NotificationLog
from app.models.transaction import Transaction
from app.scheduler import jobs
from app.services import recurring_service
from tests.factories import make_transaction, make_user


def test_job_wrapper_reraises_so_github_actions_marks_failure():
    @jobs._job("테스트 잡 실패")
    def failing_job(db):
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        failing_job()


def test_daily_due_date_check_posts_due_recurring_without_google(seeded_db, monkeypatch):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    monkeypatch.setattr(jobs, "today_kst", lambda: date(2026, 7, 5))

    jobs.daily_due_date_check()  # Google 미연결이어도 반복거래 자동 기록은 성공해야 한다
    jobs.daily_due_date_check()  # 같은 날 다시 돌아도(Actions 재실행·수동 실행) 한 번만 기록

    db.expire_all()
    posted = db.query(Transaction).filter(Transaction.recurring_expense_id.isnot(None)).all()
    assert [(t.description, t.transaction_date) for t in posted] == [("월세", date(2026, 7, 5))]


def test_daily_due_date_check_purges_expired_deleted_snapshots(seeded_db, monkeypatch):
    from datetime import datetime, timedelta

    from app.models.deleted_transaction import DeletedTransaction
    from app.services import transaction_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    now = datetime(2026, 9, 1, 7, 0)
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 7, 1)
    )
    transaction_service.delete_transaction(db, tx.id)
    db.get(DeletedTransaction, tx.id).deleted_at = now - timedelta(days=31)
    db.commit()
    monkeypatch.setattr(jobs, "now_kst", lambda: now)
    monkeypatch.setattr(jobs, "today_kst", lambda: now.date())

    jobs.daily_due_date_check()
    jobs.daily_due_date_check()

    db.expire_all()
    assert db.query(DeletedTransaction).count() == 0


def test_weekly_backup_uploads_with_job_clock(seeded_db, monkeypatch):
    from datetime import datetime
    from unittest.mock import patch

    now = datetime(2026, 8, 10, 3, 0)
    monkeypatch.setattr(jobs, "now_kst", lambda: now)
    with patch.object(jobs.backup_service, "upload_weekly_backup", return_value="backups/2026-08-10.json.gz") as upload:
        jobs.weekly_backup()
    assert upload.call_args.kwargs == {"now": now}


def test_safety_net_rolls_back_failed_step_and_runs_the_rest(seeded_db, monkeypatch):
    ran: list[str] = []

    def poison_session(db, **_kwargs):
        # notif_type NOT NULL 위반 → flush 실패. 롤백하지 않으면 다음 단계가 PendingRollbackError.
        db.add(NotificationLog(notif_type=None))
        db.flush()

    def later_step(db, **_kwargs):
        db.query(NotificationLog).count()
        ran.append("later")
        return []

    monkeypatch.setattr(jobs.notification_service, "check_all_categories_threshold", poison_session)
    monkeypatch.setattr(jobs.goal_service, "sync_challenge_statuses", later_step)
    monkeypatch.setattr(jobs.notification_service, "check_all_goal_milestones", later_step)
    # 4번째 단계도 막아 둔다 — 안 막으면 실제 today_kst()로 돌아 말일 3일간만 결과가 달라진다.
    monkeypatch.setattr(jobs.notification_reminder_service, "check_savings_pace_reminder", later_step)
    monkeypatch.setattr(jobs.notification_inbox_service, "log_missed_partner_daily_spending", later_step)

    with pytest.raises(RuntimeError, match="예산 초과 체크") as exc_info:
        jobs.daily_threshold_safety_net()

    assert ran == ["later", "later", "later", "later"]
    assert "목표 달성 체크" not in str(exc_info.value)


def test_safety_net_runs_savings_pace_reminder_with_kst_today(seeded_db, monkeypatch):
    seen: list[date] = []
    noop = lambda db, **_kwargs: []  # noqa: E731
    monkeypatch.setattr(jobs.notification_service, "check_all_categories_threshold", noop)
    monkeypatch.setattr(jobs.goal_service, "sync_challenge_statuses", noop)
    monkeypatch.setattr(jobs.notification_service, "check_all_goal_milestones", noop)
    monkeypatch.setattr(
        jobs.notification_reminder_service, "check_savings_pace_reminder", lambda db, today: seen.append(today)
    )
    monkeypatch.setattr(jobs.notification_inbox_service, "log_missed_partner_daily_spending", noop)
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 9, 28, 20, 0))

    jobs.daily_threshold_safety_net()

    assert seen == [date(2026, 9, 28)]


def test_safety_net_injects_kst_today_into_every_dated_step(seeded_db, monkeypatch):
    seen: dict[str, object] = {}
    monkeypatch.setattr(
        jobs.notification_service, "check_all_categories_threshold", lambda db, year_month: seen.update(ym=year_month)
    )
    monkeypatch.setattr(jobs.goal_service, "sync_challenge_statuses", lambda db, now: None)
    monkeypatch.setattr(jobs.notification_service, "check_all_goal_milestones", lambda db, today: seen.update(goal=today))
    monkeypatch.setattr(jobs.notification_reminder_service, "check_savings_pace_reminder", lambda db, today: None)
    monkeypatch.setattr(
        jobs.notification_inbox_service, "log_missed_partner_daily_spending", lambda db, last_day, now: seen.update(spending=last_day)
    )
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 9, 28, 20, 0))

    jobs.daily_threshold_safety_net()

    assert seen == {"ym": "2026-09", "goal": date(2026, 9, 28), "spending": date(2026, 9, 28)}


def test_safety_net_gift_reminder_targets_the_day_after_the_closed_day(seeded_db, monkeypatch):
    """자정을 넘겨 밀려 돌면 마감하는 날은 어제 — 경조사 전날 알림은 어제의 다음 날(오늘) 행사를 본다."""
    seen: dict[str, object] = {}
    monkeypatch.setattr(
        jobs.notification_reminder_service,
        "check_gift_event_upcoming",
        lambda db, today, closed_day: seen.update(today=today, closed=closed_day),
    )
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 9, 29, 1, 0))

    jobs.daily_threshold_safety_net()

    assert seen == {"today": date(2026, 9, 29), "closed": date(2026, 9, 28)}


def test_safety_net_logs_partner_daily_spending_once_per_day(seeded_db, monkeypatch):
    """20:00 안전망이 오늘 배우자가 기록한 지출을 요약해 남기고, 재실행해도 하루 한 번만."""
    from app.services import transaction_service

    db, food = seeded_db["db"], seeded_db["food"]
    spouse = make_user(db, id=uuid.uuid4(), email="spouse@example.com", display_name="배우자")
    for amount in ("12000", "3000"):
        tx = transaction_service.create_transaction(
            db, user_id=spouse.id, category_id=food.id, type_="expense", amount=Decimal(amount),
            transaction_date=date(2026, 9, 28), description="점심",
        )
        tx.created_at = datetime(2026, 9, 28, 12, 0)
    db.commit()
    noop = lambda db, **_kwargs: []  # noqa: E731
    monkeypatch.setattr(jobs.notification_service, "check_all_categories_threshold", noop)
    monkeypatch.setattr(jobs.goal_service, "sync_challenge_statuses", noop)
    monkeypatch.setattr(jobs.notification_service, "check_all_goal_milestones", noop)
    monkeypatch.setattr(jobs.notification_reminder_service, "check_savings_pace_reminder", noop)
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 9, 28, 20, 0))

    jobs.daily_threshold_safety_net()
    jobs.daily_threshold_safety_net()

    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "partner_daily_spending").all()
    assert len(logs) == 1
    assert "배우자님이 지출 2건, 15,000원" in logs[0].detail


def test_safety_net_run_before_dawn_closes_yesterday(seeded_db, monkeypatch):
    """20:00 몫이 새벽에 밀려 돌면 어제를 마감한다 — 저축 리마인더·목표만 실제 오늘 기준."""
    seen: dict[str, object] = {}
    monkeypatch.setattr(
        jobs.notification_service, "check_all_categories_threshold", lambda db, year_month: seen.update(ym=year_month)
    )
    monkeypatch.setattr(jobs.goal_service, "sync_challenge_statuses", lambda db, now: None)
    monkeypatch.setattr(jobs.notification_service, "check_all_goal_milestones", lambda db, today: None)
    monkeypatch.setattr(jobs.notification_reminder_service, "check_savings_pace_reminder", lambda db, today: seen.update(pace=today))
    monkeypatch.setattr(
        jobs.notification_inbox_service,
        "log_missed_partner_daily_spending",
        lambda db, last_day, now: seen.update(spending=last_day),
    )
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 12, 1, 3, 59))

    jobs.daily_threshold_safety_net()

    assert seen == {"ym": "2026-11", "pace": date(2026, 12, 1), "spending": date(2026, 11, 30)}


def test_daily_due_date_check_fails_job_when_an_item_fails(seeded_db, monkeypatch):
    """한 항목 실패가 나머지를 막지는 않지만 잡은 실패로 끝난다 — 로그만 남기고 "ok"면 매일 같은 항목이
    실패해도 GitHub Actions가 초록불이다."""
    from unittest.mock import patch

    from app.errors import PartialFailureError

    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    for name in ("월세", "관리비"):
        recurring_service.create_recurring(
            db, name=name, category_id=rent.id, amount=Decimal("100"),
            frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
        )
    real_create = recurring_service.create_transaction

    def fail_one(db_, **kwargs):
        if kwargs["description"] == "관리비":
            raise RuntimeError("boom")
        return real_create(db_, **kwargs)

    monkeypatch.setattr(jobs, "today_kst", lambda: date(2026, 7, 5))
    with patch("app.services.recurring_service.create_transaction", side_effect=fail_one), pytest.raises(PartialFailureError):
        jobs.daily_due_date_check()

    db.expire_all()
    assert [t.description for t in db.query(Transaction).all()] == ["월세"]


def test_event_reminder_check_logs_in_app_without_google(seeded_db, monkeypatch):
    """Gmail 미연결이어도 잡이 돈다 — 인앱 리마인더는 남고 메일만 건너뛴다."""
    from datetime import datetime

    from app.services import event_service

    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0), reminder_minutes_before=60
    )
    monkeypatch.setattr(jobs, "now_kst", lambda: datetime(2026, 7, 15, 9, 0))

    jobs.event_reminder_check()
    jobs.event_reminder_check()  # 15분 틱이 겹쳐도 같은 리마인더는 한 번

    db.expire_all()
    assert db.query(NotificationLog).filter(NotificationLog.notif_type == "event_reminder").count() == 1


def test_event_reminder_check_sends_at_most_10_minutes_early_but_catches_late_ticks(seeded_db, monkeypatch):
    """창은 pg_cron 트리거 창(리마인더 10분 전)과 같다 — 다른 잡 때문에 깨어난 틱이 30분 일찍 보내지 않게. 밀린 틱은
    리마인더 시각이 지났어도 일정 전이면 보낸다(GitHub 예비 tick)."""
    from datetime import datetime

    from app.services import event_service

    db, user = seeded_db["db"], seeded_db["user"]
    event_service.create_event(
        db, created_by=user.id, title="병원", start_at=datetime(2026, 7, 15, 10, 0), reminder_minutes_before=60
    )

    def reminders_after(now):
        monkeypatch.setattr(jobs, "now_kst", lambda: now)
        jobs.event_reminder_check()
        db.expire_all()
        return db.query(NotificationLog).filter(NotificationLog.notif_type == "event_reminder").count()

    assert reminders_after(datetime(2026, 7, 15, 8, 45)) == 0  # 리마인더 9:00의 15분 전
    assert reminders_after(datetime(2026, 7, 15, 8, 50)) == 1  # 10분 전부터
    db.query(NotificationLog).delete()
    db.commit()
    assert reminders_after(datetime(2026, 7, 15, 9, 55)) == 1  # 한참 밀린 틱도 일정 전이면 보낸다


@pytest.mark.parametrize(
    "job_name,today,notif_type",
    [
        ("weekly_summary_email", date(2026, 7, 13), "email_weekly"),  # 월요일
        ("monthly_summary_email", date(2026, 8, 1), "email_monthly"),
    ],
)
def test_summary_email_jobs_log_in_app_once_without_google(seeded_db, monkeypatch, job_name, today, notif_type):
    """Gmail 미연결이어도 요약은 인앱 알림함에 남고, 같은 기간에 다시 돌면(curl 재시도·수동 실행) 중복으로 남지 않는다."""
    db = seeded_db["db"]
    monkeypatch.setattr(jobs, "today_kst", lambda: today)
    job = getattr(jobs, job_name)

    job()
    job()

    db.expire_all()
    assert db.query(NotificationLog).filter(NotificationLog.notif_type == notif_type).count() == 1


def test_monthly_summary_job_in_january_also_sends_last_years_review(seeded_db, monkeypatch):
    """1월 1일 월간 요약 잡이 지난해 연말 결산도 알림함에 남긴다 — 다시 돌아도 한 번."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "100000", date(2026, 8, 5))
    monkeypatch.setattr(jobs, "today_kst", lambda: date(2027, 1, 1))

    jobs.monthly_summary_email()
    jobs.monthly_summary_email()

    db.expire_all()
    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "year_review").all()
    assert [log.year_month for log in logs] == ["2026"]


def test_summary_email_job_passes_kst_today(seeded_db, monkeypatch):
    seen: list[date] = []
    monkeypatch.setattr(jobs.notification_service, "send_weekly_summary", lambda db, today: seen.append(today))
    monkeypatch.setattr(jobs, "today_kst", lambda: date(2026, 7, 13))

    jobs.weekly_summary_email()

    assert seen == [date(2026, 7, 13)]


def test_monthly_net_worth_snapshot_upserts_one_row_per_month(seeded_db, monkeypatch):
    from app.models.net_worth_snapshot import NetWorthSnapshot
    from app.services import savings_product_service

    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("1000000"), Decimal("0"), "savings")
    monkeypatch.setattr(jobs, "today_kst", lambda: date(2026, 8, 1))

    jobs.monthly_net_worth_snapshot()
    savings_product_service.create_product(db, "펀드", Decimal("500000"), Decimal("0"), "investment")
    jobs.monthly_net_worth_snapshot()  # 같은 달 재실행은 새 행이 아니라 갱신

    db.expire_all()
    [snapshot] = db.query(NetWorthSnapshot).all()
    assert (snapshot.year_month, snapshot.snapshot_date) == ("2026-08", date(2026, 8, 1))
    assert snapshot.savings_total == Decimal("1500000")


def test_daily_due_date_check_still_posts_recurring_when_purge_fails(seeded_db, monkeypatch):
    """스냅샷 정리가 실패해도 그날 반복거래(월세·월급)는 만들고, 잡은 실패로 끝낸다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    monkeypatch.setattr(jobs, "today_kst", lambda: date(2026, 7, 5))

    def boom(db, **_kwargs):
        raise RuntimeError("purge failed")

    monkeypatch.setattr(jobs.transaction_trash_service, "purge_deleted", boom)
    with pytest.raises(RuntimeError):
        jobs.daily_due_date_check()

    db.expire_all()
    posted = db.query(Transaction).filter(Transaction.recurring_expense_id.isnot(None)).all()
    assert [t.description for t in posted] == ["월세"]


def test_daily_due_date_check_purges_unused_tags(seeded_db, monkeypatch):
    from datetime import datetime, timedelta

    from app.models.tag import Tag
    from app.services import tag_service

    db = seeded_db["db"]
    now = datetime(2026, 9, 1, 7, 0)
    [tag] = tag_service.resolve_tags(db, ["오타"])
    tag.created_at = now - timedelta(days=2)
    db.commit()
    monkeypatch.setattr(jobs, "now_kst", lambda: now)
    monkeypatch.setattr(jobs, "today_kst", lambda: now.date())

    jobs.daily_due_date_check()

    assert db.query(Tag).count() == 0
