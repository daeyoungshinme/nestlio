from app.scheduler import runner


def test_missing_secret_returns_401(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    resp = client.post("/internal/jobs/daily-due-date-check")
    assert resp.status_code == 401


def test_wrong_secret_returns_401(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    resp = client.post(
        "/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": "wrong"}
    )
    assert resp.status_code == 401


def test_unconfigured_secret_fails_closed(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "")
    resp = client.post(
        "/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": ""}
    )
    assert resp.status_code == 401


def test_unknown_job_name_returns_404(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    resp = client.post(
        "/internal/jobs/not-a-real-job", headers={"X-Internal-Job-Secret": "test-secret"}
    )
    assert resp.status_code == 404


def test_correct_secret_runs_registered_job(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    calls = []
    monkeypatch.setitem(runner.JOB_REGISTRY, "daily-due-date-check", lambda: calls.append(1))

    resp = client.post(
        "/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": "test-secret"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"job": "daily-due-date-check", "status": "ok"}
    assert calls == [1]


def test_failed_job_reports_exception_class_in_detail(client, monkeypatch):
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")

    def boom():
        raise KeyError("secret-ish detail")

    monkeypatch.setitem(runner.JOB_REGISTRY, "daily-due-date-check", boom)

    resp = client.post(
        "/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": "test-secret"}
    )
    assert resp.status_code == 500
    assert resp.json()["detail"] == "job 'daily-due-date-check' failed: KeyError"


def test_overlapping_run_of_same_job_is_skipped_not_rerun(client, monkeypatch):
    # curl 재시도가 아직 도는 첫 실행과 겹치면 잡을 다시 돌리지 않고 200 skipped.
    from contextlib import contextmanager

    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    calls = []
    monkeypatch.setitem(runner.JOB_REGISTRY, "daily-due-date-check", lambda: calls.append(1))

    @contextmanager
    def _held(_job_name):
        yield False

    monkeypatch.setattr(runner, "job_lock", _held)
    resp = client.post(
        "/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": "test-secret"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"job": "daily-due-date-check", "status": "skipped"}
    assert calls == []


def test_run_job_records_start_success_and_failure(client, seeded_db, monkeypatch):
    from datetime import datetime

    from app.models.job_run import JobRun

    db = seeded_db["db"]
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    times = iter([datetime(2026, 8, 1, 7, 0), datetime(2026, 8, 1, 7, 1), datetime(2026, 8, 2, 7, 0), datetime(2026, 8, 2, 7, 2)])
    monkeypatch.setattr(runner, "now_kst", lambda: next(times))
    headers = {"X-Internal-Job-Secret": "test-secret"}

    monkeypatch.setitem(runner.JOB_REGISTRY, "daily-due-date-check", lambda: None)
    assert client.post("/internal/jobs/daily-due-date-check", headers=headers).status_code == 200

    def boom():
        raise RuntimeError("반복거래 1건 실패")

    monkeypatch.setitem(runner.JOB_REGISTRY, "daily-due-date-check", boom)
    assert client.post("/internal/jobs/daily-due-date-check", headers=headers).status_code == 500

    db.expire_all()
    row = db.get(JobRun, "daily-due-date-check")
    assert row.last_started_at == datetime(2026, 8, 2, 7, 0)
    assert row.last_succeeded_at == datetime(2026, 8, 1, 7, 1)  # 실패가 마지막 성공을 지우지 않는다
    assert row.last_failed_at == datetime(2026, 8, 2, 7, 2)
    assert row.last_error == "RuntimeError: 반복거래 1건 실패"


def test_failed_job_is_recorded_as_error_event_and_mailed_once(client, seeded_db, monkeypatch):
    from unittest.mock import patch

    from app.models.error_event import ErrorEvent

    def boom():
        raise RuntimeError("버킷 설정 오류")

    monkeypatch.setitem(runner.JOB_REGISTRY, "weekly-backup", boom)
    with patch("app.services.error_event_service.send_notice_best_effort") as send:
        assert runner.run("weekly-backup").status == "failed"
        assert runner.run("weekly-backup").status == "failed"

    db = seeded_db["db"]
    db.expire_all()
    (row,) = db.query(ErrorEvent).all()
    assert (row.source, row.error_type, row.count) == ("job:weekly-backup", "RuntimeError", 2)
    assert send.call_count == 1


def test_skipped_run_is_not_recorded(client, seeded_db, monkeypatch):
    from contextlib import contextmanager

    from app.models.job_run import JobRun

    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")

    @contextmanager
    def busy(_name):
        yield False

    monkeypatch.setattr(runner, "job_lock", busy)
    resp = client.post("/internal/jobs/daily-due-date-check", headers={"X-Internal-Job-Secret": "test-secret"})

    assert resp.json()["status"] == "skipped"
    assert seeded_db["db"].get(JobRun, "daily-due-date-check") is None


_SECRET = {"X-Internal-Job-Secret": "test-secret"}


def _stub_jobs(monkeypatch, **overrides):
    """모든 잡을 호출 기록용 스텁으로 바꾼다. overrides의 키는 잡 이름의 '-'를 '_'로."""
    monkeypatch.setattr("app.routers.internal_jobs.settings.internal_job_secret", "test-secret")
    calls: list[str] = []
    for name in runner.JOB_REGISTRY:
        stub = overrides.get(name.replace("-", "_")) or (lambda name=name: calls.append(name))
        monkeypatch.setitem(runner.JOB_REGISTRY, name, stub)
    return calls


def test_tick_requires_secret(client, monkeypatch):
    calls = _stub_jobs(monkeypatch)
    assert client.post("/internal/jobs/tick").status_code == 401
    assert calls == []


def test_tick_runs_overdue_jobs_once_however_late(client, monkeypatch):
    from datetime import datetime

    calls = _stub_jobs(monkeypatch)
    monkeypatch.setattr(runner, "now_kst", lambda: datetime(2026, 12, 2, 2, 8))  # 수요일 새벽 — 밀린 전날 몫까지
    assert client.post("/internal/jobs/tick", headers=_SECRET).status_code == 200
    assert set(calls) == set(runner.JOB_REGISTRY)

    calls.clear()
    assert client.post("/internal/jobs/tick", headers=_SECRET).json() == {
        "results": [{"job": "event-reminder-check", "status": "ok"}]
    }
    assert calls == ["event-reminder-check"]

    calls.clear()
    monkeypatch.setattr(runner, "now_kst", lambda: datetime(2026, 12, 2, 7, 0))
    client.post("/internal/jobs/tick", headers=_SECRET)
    assert calls == ["daily-due-date-check", "event-reminder-check"]


def test_tick_runs_the_rest_when_one_fails_and_retries_it_next_time(client, monkeypatch):
    def boom():
        raise KeyError("secret-ish detail")

    calls = _stub_jobs(monkeypatch, monthly_net_worth_snapshot=boom)
    resp = client.post("/internal/jobs/tick", headers=_SECRET)
    assert resp.status_code == 500
    assert resp.json()["detail"] == "job 'monthly-net-worth-snapshot' failed: KeyError"
    assert len(calls) == len(runner.JOB_REGISTRY) - 1

    monkeypatch.setitem(runner.JOB_REGISTRY, "monthly-net-worth-snapshot", lambda: calls.append("retried"))
    assert client.post("/internal/jobs/tick", headers=_SECRET).status_code == 200
    assert "retried" in calls


def test_run_only_if_due_rechecks_after_taking_the_lock(client, monkeypatch):
    """겹친 tick이 목록을 만든 뒤 다른 실행이 먼저 끝냈으면 다시 돌리지 않는다."""
    calls = _stub_jobs(monkeypatch)
    assert runner.run("weekly-backup", only_if_due=True).status == "ok"
    assert runner.run("weekly-backup", only_if_due=True).status == "skipped"
    assert calls == ["weekly-backup"]


def test_run_started_before_the_slot_does_not_count_for_it(client, seeded_db, monkeypatch):
    from datetime import datetime

    from app.models.job_run import JobRun

    db = seeded_db["db"]
    calls = _stub_jobs(monkeypatch)
    db.add(
        JobRun(
            job_name="daily-threshold-safety-net",
            last_started_at=datetime(2026, 12, 2, 19, 59),
            last_succeeded_at=datetime(2026, 12, 2, 20, 1),
        )
    )
    db.commit()
    monkeypatch.setattr(runner, "now_kst", lambda: datetime(2026, 12, 2, 20, 30))
    client.post("/internal/jobs/tick", headers=_SECRET)
    assert "daily-threshold-safety-net" in calls


def test_catch_up_skips_reminders_and_recent_failures(client, monkeypatch):
    attempts: list[int] = []

    def boom():
        attempts.append(1)
        raise RuntimeError("boom")

    calls = _stub_jobs(monkeypatch, weekly_backup=boom)
    runner.catch_up_best_effort()  # 실패해도 raise하지 않는다
    runner.catch_up_best_effort()
    assert attempts == [1]
    assert "event-reminder-check" not in calls
    assert calls.count("daily-due-date-check") == 1


def test_bootstrap_catches_up_only_in_production(client, monkeypatch):
    """로컬 개발 서버는 운영 DB를 공유하므로 화면을 연다고 잡을 돌리면 안 된다."""
    ran: list[int] = []
    monkeypatch.setattr(runner, "catch_up_best_effort", lambda: ran.append(1))
    monkeypatch.setattr("app.routers.dashboard.is_production", lambda _s: False)
    res = client.get("/api/v1/dashboard/bootstrap")
    assert (res.status_code, res.json()["catch_up_scheduled"], ran) == (200, False, [])
    monkeypatch.setattr("app.routers.dashboard.is_production", lambda _s: True)
    res = client.get("/api/v1/dashboard/bootstrap")
    assert (res.status_code, res.json()["catch_up_scheduled"], ran) == (200, True, [1])


def test_bootstrap_does_not_schedule_catch_up_when_nothing_is_due(client, monkeypatch):
    """따라잡을 잡이 없으면 돌리지도, 화면에 다시 받으라고 알리지도 않는다(잠든 서버를 또 깨우지 않게)."""
    ran: list[int] = []
    monkeypatch.setattr(runner, "catch_up_best_effort", lambda: ran.append(1))
    monkeypatch.setattr(runner, "_catch_up_jobs", lambda _now: [])
    monkeypatch.setattr("app.routers.dashboard.is_production", lambda _s: True)
    res = client.get("/api/v1/dashboard/bootstrap")
    assert (res.status_code, res.json()["catch_up_scheduled"], ran) == (200, False, [])


def test_stale_start_left_by_failed_start_record_does_not_rerun_the_job(client, seeded_db, monkeypatch):
    """시작 기록(best-effort)이 실패해 어제 시작 시각이 남아도, 오늘 성공한 잡을 tick마다 다시 돌리지 않는다."""
    from datetime import datetime

    from app.models.job_run import JobRun

    db = seeded_db["db"]
    calls = _stub_jobs(monkeypatch)
    db.add(
        JobRun(
            job_name="daily-due-date-check",
            last_started_at=datetime(2026, 12, 1, 7, 10),  # 어제 실행의 시작
            last_succeeded_at=datetime(2026, 12, 2, 7, 11),  # 오늘 07:00 예정분 성공(시작 기록은 실패)
        )
    )
    db.commit()
    monkeypatch.setattr(runner, "now_kst", lambda: datetime(2026, 12, 2, 7, 40))
    client.post("/internal/jobs/tick", headers=_SECRET)
    assert "daily-due-date-check" not in calls
