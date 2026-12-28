from decimal import Decimal
from unittest.mock import patch

import pytest

from app.services import coaching_settings_service


def test_get_settings_reflects_config(client, gmail_disconnected):
    resp = client.get("/api/v1/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert "google_connected" in body
    assert "budget_warn_pct" in body["coaching_thresholds"]


def test_get_settings_defaults_notify_emails_to_signup_email(client, seeded_db, gmail_disconnected):
    resp = client.get("/api/v1/settings")
    assert resp.status_code == 200
    assert resp.json()["notify_emails"] == [seeded_db["user"].email]


def test_set_notify_emails_overrides_and_persists(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/notify-emails", json={"emails": ["a@example.com", "b@example.com"]})
    assert resp.status_code == 200
    assert resp.json()["notify_emails"] == ["a@example.com", "b@example.com"]

    # persists across a fresh GET
    assert client.get("/api/v1/settings").json()["notify_emails"] == ["a@example.com", "b@example.com"]


def test_set_notify_emails_rejects_empty_list(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/notify-emails", json={"emails": []})
    assert resp.status_code == 422


def test_set_notify_emails_rejects_invalid_format(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/notify-emails", json={"emails": ["not-an-email"]})
    assert resp.status_code == 422


def test_set_notify_emails_normalizes_case_and_dedupes(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/notify-emails", json={"emails": ["A@example.com", " a@example.com "]})
    assert resp.status_code == 200
    assert resp.json()["notify_emails"] == ["a@example.com"]


def test_set_coaching_thresholds_overrides_and_persists(client, gmail_disconnected):
    payload = {
        "savings_rate_warn": 25,
        "savings_rate_critical": 15,
        "fixed_cost_ratio_warn": 45,
        "fixed_cost_ratio_critical": 55,
        "budget_warn_pct": 85,
        "budget_critical_pct": 95,
        "discretionary_ratio_warn": 20,
        "debt_ratio_warn": 35,
        "benchmark_food_warn_pct": 16,
        "benchmark_housing_warn_pct": 29,
        "benchmark_communication_warn_pct": 6,
        "benchmark_transport_warn_pct": 11,
        "benchmark_leisure_warn_pct": 11,
        "benchmark_healthcare_warn_pct": 7,
        "benchmark_education_warn_pct": 11,
        "benchmark_insurance_warn_pct": 9,
        "variable_trend_flag_pct": 30,
        "goal_pace_info_pct": 90,
        "goal_pace_critical_pct": 60,
        "savings_execution_warn_pct": 70,
        "savings_execution_critical_pct": 40,
        "emergency_fund_min_months": 2,
        "emergency_fund_target_months": 4,
        "big_expense_multiplier": 2.5,
        "big_expense_min_amount": 200000,
        "big_expense_no_history_amount": 700000,
    }
    resp = client.put("/api/v1/settings/coaching-thresholds", json=payload)
    assert resp.status_code == 200
    assert resp.json()["coaching_thresholds"] == payload

    # persists across a fresh GET
    assert client.get("/api/v1/settings").json()["coaching_thresholds"] == payload


def _thresholds(**overrides):
    """env 기본값(유효한 조합)에서 일부만 바꾼 임계값 payload."""
    defaults = {name: getattr(coaching_settings_service.settings, name) for name in coaching_settings_service.THRESHOLD_FIELDS}
    return {**defaults, **overrides}


@pytest.mark.parametrize(
    "overrides,message",
    [
        ({"budget_critical_pct": 150}, None),  # 0-100 범위 밖
        ({"savings_rate_warn": 10, "savings_rate_critical": 20}, "저축률"),  # 낮을수록 나쁨: warn > critical
        ({"budget_warn_pct": 100, "budget_critical_pct": 90}, "예산"),  # 높을수록 나쁨: warn < critical
        ({"fixed_cost_ratio_warn": 50, "fixed_cost_ratio_critical": 50}, "고정비율"),
        ({"goal_pace_info_pct": 60, "goal_pace_critical_pct": 70}, "목표 페이스"),
        ({"savings_execution_warn_pct": 40, "savings_execution_critical_pct": 50}, "저축 실행률"),
        ({"emergency_fund_min_months": 6, "emergency_fund_target_months": 6}, "비상금 개월"),
        ({"emergency_fund_target_months": 0}, None),  # 1~24개월
        ({"big_expense_multiplier": 1}, None),  # 1.5~20배
        ({"big_expense_min_amount": 100_000_001}, None),  # 1억까지
    ],
)
def test_set_coaching_thresholds_rejects_out_of_range_or_inverted_pairs(client, overrides, message, gmail_disconnected):
    resp = client.put("/api/v1/settings/coaching-thresholds", json=_thresholds(**overrides))
    assert resp.status_code == 422
    if message:
        assert message in str(resp.json()["detail"])


def test_set_coaching_thresholds_without_newer_fields_keeps_their_saved_values(client, gmail_disconnected):
    """배포 직후 옛 화면은 처음 16칸만 보낸다 — 422가 아니라 저장하고, 보내지 않은 칸은 그대로 둔다."""
    client.put("/api/v1/settings/coaching-thresholds", json=_thresholds(goal_pace_info_pct=90))
    old_screen = {k: v for k, v in _thresholds(savings_rate_warn=25).items() if k in _ORIGINAL_FIELDS}

    resp = client.put("/api/v1/settings/coaching-thresholds", json=old_screen)

    assert resp.status_code == 200
    saved = resp.json()["coaching_thresholds"]
    assert (saved["savings_rate_warn"], saved["goal_pace_info_pct"]) == (25, 90)


_ORIGINAL_FIELDS = coaching_settings_service.THRESHOLD_FIELDS[:16]


def test_test_weekly_email_without_google_returns_409(client, gmail_disconnected):
    # google_oauth_tokens에 행이 없는 (Google 미연결) 상태 - GoogleNotConnectedError -> 409
    resp = client.post("/api/v1/settings/test-weekly-email")
    assert resp.status_code == 409


@patch("app.services.notification_service.gmail_service.send_email")
def test_test_weekly_email_sends_when_connected(mock_send_email, client, gmail_connected):
    resp = client.post("/api/v1/settings/test-weekly-email")
    assert resp.status_code == 200
    assert resp.json()["sent"] is True
    mock_send_email.assert_called_once()


@patch("app.services.notification_service.gmail_service.send_email")
def test_test_email_does_not_block_scheduled_summary(mock_send_email, client, seeded_db, gmail_connected):
    """테스트 발송이 정규 발송 기록(log_sent)을 남기면 그 주·그 달 예약 발송이 dedup에 막힌다."""
    from datetime import date

    from app.models.notification_log import NotificationLog
    from app.services import notification_service

    assert client.post("/api/v1/settings/test-weekly-email").status_code == 200
    assert client.post("/api/v1/settings/test-monthly-email").status_code == 200
    db = seeded_db["db"]
    assert db.query(NotificationLog).count() == 0

    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 27)) is True
    assert notification_service.send_monthly_summary(db, today=date(2026, 8, 3)) is True
    assert mock_send_email.call_count == 4


@pytest.mark.parametrize("path", ["/api/v1/settings/test-weekly-email", "/api/v1/settings/test-monthly-email"])
def test_test_email_reports_gmail_failure(client, path, gmail_connected):
    """전에는 Gmail이 실패해도 "발송했습니다"로 응답했다 — 연동 확인용 버튼이라 실패를 그대로 보여 준다."""
    from app.services.gmail_service import GmailSendError

    with patch(
        "app.services.notification_service.gmail_service.send_email",
        side_effect=GmailSendError("Gmail 서버에 연결하지 못했습니다. 잠시 후 다시 시도해주세요."),
    ):
        resp = client.post(path)

    assert resp.status_code == 502
    assert "Gmail 서버에 연결하지 못했습니다" in resp.json()["detail"]


@patch("app.services.notification_service.gmail_service.send_email")
def test_test_email_without_recipients_returns_409(mock_send_email, client, gmail_connected):
    with patch("app.services.notification_service.notification_settings_service.get_recipients", return_value=[]):
        resp = client.post("/api/v1/settings/test-weekly-email")

    assert resp.status_code == 409
    mock_send_email.assert_not_called()


def test_get_settings_notification_prefs_default_all_on(client, gmail_disconnected):
    resp = client.get("/api/v1/settings")
    assert resp.status_code == 200
    assert all(resp.json()["notification_prefs"].values())


def test_set_notification_prefs_overrides_and_persists(client, gmail_disconnected):
    payload = {
        "email_weekly": False,
        "email_monthly": True,
        "threshold_alert": True,
        "goal_milestone": True,
        "challenge_success": True,
        "event_reminder": True,
        "savings_pace_reminder": False,
        "settlement_reminder": False,
        "insurance_renewal": False,
        "recurring_reminder": False,
        "savings_maturity": False,
        "loan_maturity": False,
        "low_balance": False,
        "deduction_deadline": False,
        "partner_saving": False,
        "partner_daily_spending": False,
        "todo": False,
        "transaction_question": False,
        "big_expense": False,
        "gift_event_upcoming": False,
        "wish_item": False,
    }
    resp = client.put("/api/v1/settings/notification-prefs", json=payload)
    assert resp.status_code == 200
    assert resp.json()["notification_prefs"] == payload

    # persists across a fresh GET
    assert client.get("/api/v1/settings").json()["notification_prefs"] == payload


def test_test_weekly_email_returns_409_when_pref_disabled(client, gmail_connected):
    client.put(
        "/api/v1/settings/notification-prefs",
        json={
            "email_weekly": False,
            "email_monthly": True,
            "threshold_alert": True,
            "goal_milestone": True,
            "challenge_success": True,
            "event_reminder": True,
        },
    )
    resp = client.post("/api/v1/settings/test-weekly-email")
    assert resp.status_code == 409


def test_get_settings_survives_photo_storage_outage(client, gmail_disconnected):
    """사진 스토리지 장애(네트워크·5xx)가 설정 화면 전체를 500으로 만들지 않고 "사진 없음"으로 내려간다."""
    from app.services import couple_photo_service

    with patch.object(
        couple_photo_service, "get_photo_url", side_effect=couple_photo_service.PhotoStorageError("down")
    ):
        resp = client.get("/api/v1/settings")
        bootstrap = client.get("/api/v1/dashboard/bootstrap")

    assert resp.status_code == 200
    assert resp.json()["couple_photo_url"] is None
    assert bootstrap.status_code == 200
    assert bootstrap.json()["settings"]["couple_photo_url"] is None


def test_versioned_couple_photo_is_cacheable(client):
    """사진 URL은 버전(?v=)이 바뀔 때만 바뀌므로 버전 붙은 요청만 오래 캐시한다."""
    from app.services import couple_photo_service

    with patch.object(couple_photo_service, "get_photo_bytes", return_value=(b"img", "image/jpeg")):
        versioned = client.get("/media/couple-photo?v=20261015090000")
        bare = client.get("/media/couple-photo")

    assert versioned.status_code == 200
    assert "immutable" in versioned.headers["cache-control"]
    assert "immutable" not in bare.headers.get("cache-control", "")


def test_couple_photo_storage_outage_is_502_and_missing_is_404(client):
    """라우터가 PhotoStorageError를 직접 잡지 않고 전역 핸들러(UpstreamError → 502)에 맡긴다."""
    from app.services import couple_photo_service

    with patch.object(
        couple_photo_service, "get_photo_bytes", side_effect=couple_photo_service.PhotoStorageError("스토리지 오류")
    ):
        assert client.get("/media/couple-photo").status_code == 502
    with patch.object(couple_photo_service, "get_photo_bytes", return_value=None):
        assert client.get("/media/couple-photo").status_code == 404


def test_insurance_targets_default_and_update(client, gmail_disconnected):
    from decimal import Decimal

    targets = client.get("/api/v1/settings").json()["insurance_targets"]
    assert Decimal(targets["cancer"]) == Decimal("30000000")

    payload = {**{k: str(v) for k, v in targets.items()}, "cancer": "50000000", "death": "0"}
    resp = client.put("/api/v1/settings/insurance-targets", json=payload)
    assert resp.status_code == 200
    assert Decimal(resp.json()["insurance_targets"]["cancer"]) == Decimal("50000000")
    assert Decimal(resp.json()["insurance_targets"]["death"]) == Decimal("0")

    assert client.put("/api/v1/settings/insurance-targets", json={**payload, "cancer": "-1"}).status_code == 422
    # 안내 문구용 감액 허용 %도 함께 내려간다.
    assert client.get("/api/v1/settings").json()["insurance_over_coverage_tolerance_pct"] == 20


def _configure_photo_storage(monkeypatch):
    from app.services import couple_photo_service

    monkeypatch.setattr(couple_photo_service.settings, "supabase_project_url", "https://example.supabase.co")
    monkeypatch.setattr(couple_photo_service.settings, "supabase_service_role_key", "service-role-key")


def _storage_ok(method):
    import httpx

    return httpx.Response(200, request=httpx.Request(method, "https://example.com"))


def test_upload_then_delete_couple_photo(client, monkeypatch, gmail_disconnected):
    _configure_photo_storage(monkeypatch)

    with patch("app.services.storage_client.httpx.put", return_value=_storage_ok("PUT")) as put:
        resp = client.post(
            "/api/v1/settings/couple-photo", files={"file": ("us.jpg", b"jpeg-bytes", "image/jpeg")}
        )
    assert resp.status_code == 200
    assert resp.json()["couple_photo_url"].startswith("/media/couple-photo?v=")
    assert put.call_args.kwargs["content"] == b"jpeg-bytes"

    with patch("app.services.storage_client.httpx.request", return_value=_storage_ok("DELETE")):
        resp = client.delete("/api/v1/settings/couple-photo")
    assert resp.status_code == 200
    assert resp.json()["couple_photo_url"] is None


def test_upload_couple_photo_over_limit_is_rejected_before_storage(client, monkeypatch, gmail_disconnected):
    """라우터는 상한+1바이트까지만 읽고, 넘으면 스토리지에 보내지 않고 400."""
    from app.config import settings

    _configure_photo_storage(monkeypatch)
    monkeypatch.setattr(settings, "max_upload_size_mb", 0.001)  # ≈ 1KB
    with patch("app.services.storage_client.httpx.put") as put:
        resp = client.post(
            "/api/v1/settings/couple-photo", files={"file": ("big.jpg", b"x" * 5000, "image/jpeg")}
        )
    assert resp.status_code == 400
    put.assert_not_called()


def test_upload_couple_photo_rejects_non_image(client, monkeypatch, gmail_disconnected):
    _configure_photo_storage(monkeypatch)
    with patch("app.services.storage_client.httpx.put") as put:
        resp = client.post("/api/v1/settings/couple-photo", files={"file": ("a.txt", b"hello", "text/plain")})
    assert resp.status_code == 400
    put.assert_not_called()


def test_notify_emails_rejects_overlong_addresses(client):
    long_local = "a" * 250
    resp = client.put("/api/v1/settings/notify-emails", json={"emails": [f"{long_local}@example.com"]})
    assert resp.status_code == 422
    # 각각은 유효하지만 합치면 저장 칸(500자)을 넘는 목록
    emails = [f"{'b' * 95}{i}@example.com" for i in range(5)]
    assert client.put("/api/v1/settings/notify-emails", json={"emails": emails}).status_code == 422


def test_allowances_get_put_round_trip_and_validation(client, seeded_db):
    user = seeded_db["user"]
    assert client.get("/api/v1/settings/allowances").json() == [
        {"user_id": str(user.id), "display_name": user.display_name, "amount": "0", "rollover": False}
    ]

    resp = client.put("/api/v1/settings/allowances", json={"items": [{"user_id": str(user.id), "amount": "300000"}]})
    assert resp.status_code == 200
    assert resp.json()[0]["amount"] in ("300000", "300000.00")

    # 이월은 보낼 때만 바뀌고, 생략하면 그대로
    item = {"user_id": str(user.id), "amount": "300000"}
    assert client.put("/api/v1/settings/allowances", json={"items": [{**item, "rollover": True}]}).json()[0]["rollover"] is True
    assert client.put("/api/v1/settings/allowances", json={"items": [item]}).json()[0]["rollover"] is True
    assert client.put("/api/v1/settings/allowances", json={"items": [{**item, "rollover": False}]}).json()[0]["rollover"] is False

    # 가구 구성원이 아니면 400, 음수는 422
    stranger = "00000000-0000-0000-0000-000000000001"
    assert client.put("/api/v1/settings/allowances", json={"items": [{"user_id": stranger, "amount": "1"}]}).status_code == 400
    assert client.put("/api/v1/settings/allowances", json={"items": [{"user_id": str(user.id), "amount": "-1"}]}).status_code == 422


def test_export_household_data_downloads_json(client, seeded_db, frozen_today):
    import json

    resp = client.get("/api/v1/settings/export")

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.headers["content-disposition"] == 'attachment; filename="nestlio-backup-20260715.json"'
    data = json.loads(resp.content)
    assert data["app"] == "nestlio" and "google_oauth_tokens" not in data["tables"]
    assert {c["name"] for c in data["tables"]["categories"]} >= {"식비"}


def test_list_job_status_lists_every_registered_job(client, seeded_db):
    from datetime import datetime

    from app.scheduler.runner import JOB_REGISTRY
    from app.services import job_run_service

    job_run_service.record_success("weekly-backup", now=datetime(2026, 8, 10, 3, 0))

    resp = client.get("/api/v1/settings/jobs")

    assert resp.status_code == 200
    rows = {r["job_name"]: r for r in resp.json()}
    assert list(rows) == list(JOB_REGISTRY)
    assert rows["weekly-backup"]["last_succeeded_at"] == "2026-08-10T03:00:00"
    assert rows["event-reminder-check"]["last_succeeded_at"] is None


def test_card_deduction_profiles_round_trip_and_validation(client, seeded_db):
    user = seeded_db["user"]
    url = "/api/v1/settings/card-deduction"

    def put(**item):
        return client.put(url, json={"items": [{"user_id": str(user.id), "salary": "50000000", "children": 1, **item}]})

    assert client.get(url).json()[0]["salary"] == "0"
    assert put().status_code == 200
    [saved] = client.get(url).json()
    assert Decimal(saved["salary"]) == Decimal("50000000")
    assert saved["children"] == 1
    assert put(user_id="00000000-0000-0000-0000-000000000001").status_code == 400
    assert put(salary="-1").status_code == 422
    assert put(children=11).status_code == 422


def test_tax_simplified_save_and_read(client, seeded_db):
    user = seeded_db["user"]

    def put(**fields):
        return client.put(
            "/api/v1/settings/tax-simplified",
            json={"year": 2026, "user_id": str(user.id), "credit": "1200000", "medical": None, **fields},
        )

    res = put()
    assert res.status_code == 200
    [person] = res.json()["people"]
    credit = next(item for item in person["items"] if item["key"] == "credit")
    assert (Decimal(credit["simplified"]), credit["direction"], person["entered"]) == (Decimal("1200000"), "app_short", True)
    got = client.get("/api/v1/dashboard/tax-simplified", params={"year": 2026}).json()
    assert got["people"] == res.json()["people"]
    assert put(user_id="00000000-0000-0000-0000-000000000001").status_code == 400
    bad = put(credit="-1")
    assert bad.status_code == 422
    assert bad.json()["detail"][0]["msg"].startswith("신용카드: ")
    assert put(year=1999).status_code == 422
    assert client.get("/api/v1/dashboard/tax-simplified", params={"year": 2101}).status_code == 422


def test_list_recent_errors(client):
    from datetime import datetime

    from app.services import error_event_service

    assert client.get("/api/v1/settings/errors").json() == []
    error_event_service.record("job:weekly-backup", RuntimeError("bucket"), now=datetime(2026, 8, 10, 3, 0))

    (row,) = client.get("/api/v1/settings/errors").json()
    assert row["source"] == "job:weekly-backup"
    assert row["error_type"] == "RuntimeError" and row["last_message"] == "bucket" and row["count"] == 1
    assert row["last_seen_at"] == "2026-08-10T03:00:00"


def test_home_cards_are_saved_for_the_caller_and_returned_with_settings(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/home-cards", json={"hidden": ["coaching", "retrospective"]})
    assert resp.status_code == 200
    assert resp.json()["home_hidden_cards"] == ["retrospective", "coaching"]
    assert client.get("/api/v1/settings").json()["home_hidden_cards"] == ["retrospective", "coaching"]

    bootstrap = client.get("/api/v1/dashboard/bootstrap").json()
    assert bootstrap["settings"]["home_hidden_cards"] == ["retrospective", "coaching"]


def test_home_cards_reject_unknown_card(client, gmail_disconnected):
    resp = client.put("/api/v1/settings/home-cards", json={"hidden": ["goal_hero"]})
    assert resp.status_code == 422  # 대표 목표·이번 달 흐름은 숨길 수 없다
