from datetime import datetime, timedelta
from unittest.mock import patch

from app.models.job_run import JobRun
from app.services import job_run_service

NOW = datetime(2026, 8, 10, 12, 0)


def test_list_runs_covers_every_job_including_never_run(seeded_db):
    db = seeded_db["db"]
    job_run_service.record_success("weekly-backup", now=NOW)

    runs = job_run_service.list_runs(db, ["event-reminder-check", "weekly-backup"])

    assert [r["job_name"] for r in runs] == ["event-reminder-check", "weekly-backup"]
    assert runs[0]["last_succeeded_at"] is None
    assert runs[1]["last_succeeded_at"] == NOW


def test_is_stale_only_after_a_day_without_success(seeded_db):
    db = seeded_db["db"]
    assert job_run_service.is_stale(db, now=NOW) is False  # 기록 전(배포 직후)엔 경고하지 않는다

    job_run_service.record_success(job_run_service.WATCHED_JOB, now=NOW - timedelta(hours=23))
    db.expire_all()
    assert job_run_service.is_stale(db, now=NOW) is False

    job_run_service.record_success(job_run_service.WATCHED_JOB, now=NOW - timedelta(hours=25))
    db.expire_all()
    assert job_run_service.is_stale(db, now=NOW) is True


def test_record_failure_truncates_and_never_raises(seeded_db):
    db = seeded_db["db"]
    job_run_service.record_failure("weekly-backup", now=NOW, error=ValueError("x" * 500))
    db.expire_all()
    row = db.get(JobRun, "weekly-backup")
    assert len(row.last_error) == job_run_service.ERROR_MAX_LENGTH and row.last_error.startswith("ValueError: x")

    # 기록용 세션이 터져도 잡을 막지 않는다
    with patch("app.database.SessionLocal", side_effect=RuntimeError("db down")):
        try:
            job_run_service.record_start("weekly-backup", now=NOW)
        except RuntimeError:
            raise AssertionError("record_start must not raise") from None


def test_consecutive_failures_count_up_and_reset_on_success(seeded_db):
    db = seeded_db["db"]
    job_run_service.record_failure("weekly-backup", now=NOW, error=RuntimeError("1"))  # 새 행이면 1
    job_run_service.record_failure("weekly-backup", now=NOW, error=RuntimeError("2"))
    db.expire_all()
    assert db.get(JobRun, "weekly-backup").consecutive_failures == 2
    assert job_run_service.list_runs(db, ["weekly-backup"])[0]["consecutive_failures"] == 2

    job_run_service.record_success("weekly-backup", now=NOW)
    db.expire_all()
    assert db.get(JobRun, "weekly-backup").consecutive_failures == 0
    assert job_run_service.list_runs(db, ["event-reminder-check"])[0]["consecutive_failures"] == 0  # 기록 없음


def test_failing_jobs_only_after_repeated_failures(seeded_db):
    db = seeded_db["db"]
    job_run_service.record_failure("weekly-backup", now=NOW, error=RuntimeError())
    job_run_service.record_success("daily-due-date-check", now=NOW)
    assert job_run_service.failing_jobs(db) == []  # 한 번은 일시 오류일 수 있다

    job_run_service.record_failure("weekly-backup", now=NOW, error=RuntimeError())
    for _ in range(job_run_service.FAILING_AFTER):
        job_run_service.record_failure("daily-due-date-check", now=NOW, error=RuntimeError())
    assert job_run_service.failing_jobs(db) == ["daily-due-date-check", "weekly-backup"]

    job_run_service.record_success("weekly-backup", now=NOW)
    assert job_run_service.failing_jobs(db) == ["daily-due-date-check"]
