import gzip
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest

from app.models.google_oauth_token import GoogleOAuthToken
from app.models.invite import Invite
from app.services import backup_service, transaction_service

NOW = datetime(2026, 8, 10, 3, 0)


def _configure_storage(monkeypatch):
    monkeypatch.setattr(backup_service.storage_client.settings, "supabase_project_url", "https://example.supabase.co")
    monkeypatch.setattr(backup_service.storage_client.settings, "supabase_service_role_key", "service-role-key")


def _resp(method, status=200, payload=None):
    return httpx.Response(status, json=payload, request=httpx.Request(method, "https://example.com"))


def test_export_includes_household_rows_and_drops_secrets(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12000.50"), transaction_date=date(2026, 8, 1)
    )
    db.add(GoogleOAuthToken(access_token="secret-access", token_uri="https://t", scopes="a"))
    db.add(Invite(email="spouse@example.com", token="secret-invite-token", invited_by_id=user.id, expires_at=NOW + timedelta(days=7)))
    db.commit()

    data = backup_service.export_household(db, now=NOW)

    assert (data["app"], data["format"], data["exported_at"]) == ("nestlio", 1, NOW.isoformat())
    tables = data["tables"]
    assert "google_oauth_tokens" not in tables and "growlio_push_queue" not in tables
    assert tables["invites"][0]["email"] == "spouse@example.com" and "token" not in tables["invites"][0]
    [tx] = tables["transactions"]
    assert (tx["amount"], tx["transaction_date"], tx["user_id"]) == ("12000.50", "2026-08-01", str(user.id))
    assert {c["name"] for c in tables["categories"]} >= {"식비", "급여"}
    # 바이트 직렬화도 JSON으로 되돌릴 수 있고, 비밀 값은 어디에도 없다
    raw = backup_service.export_json_bytes(db, now=NOW)
    assert json.loads(raw)["tables"]["transactions"][0]["amount"] == "12000.50"
    assert b"secret-access" not in raw and b"secret-invite-token" not in raw


def test_upload_fails_loudly_when_storage_not_configured(seeded_db, monkeypatch):
    """성공으로 끝내면 설정 › 자동 작업 기록에 "백업 성공"으로 보이는데 아무것도 안 올라간다."""
    monkeypatch.setattr(backup_service.storage_client.settings, "supabase_service_role_key", "")
    with patch("app.services.storage_client.httpx") as mock_httpx:
        with pytest.raises(backup_service.BackupNotConfiguredError):
            backup_service.upload_weekly_backup(seeded_db["db"], now=NOW)
    assert mock_httpx.mock_calls == []


def test_upload_puts_gzip_and_keeps_latest_eight(seeded_db, monkeypatch):
    _configure_storage(monkeypatch)
    names = [{"name": f"2026-0{m}-0{d}.json.gz"} for m in (6, 7) for d in (1, 2, 3, 4, 5)] + [{"name": "readme.txt"}]
    with (
        patch("app.services.storage_client.httpx.put", return_value=_resp("PUT")) as put,
        patch("app.services.storage_client.httpx.post", return_value=_resp("POST", payload=names)),
        patch("app.services.storage_client.httpx.request", return_value=_resp("DELETE")) as delete,
    ):
        key = backup_service.upload_weekly_backup(seeded_db["db"], now=NOW)

    assert key == "backups/2026-08-10.json.gz"
    assert put.call_args.args[0].endswith("/backups/2026-08-10.json.gz")
    assert json.loads(gzip.decompress(put.call_args.kwargs["content"]))["app"] == "nestlio"
    assert delete.call_args.kwargs["json"] == {"prefixes": ["backups/2026-06-01.json.gz", "backups/2026-06-02.json.gz"]}


def test_upload_failure_raises_storage_error(seeded_db, monkeypatch):
    _configure_storage(monkeypatch)
    with patch("app.services.storage_client.httpx.put", return_value=_resp("PUT", status=500)):
        with pytest.raises(backup_service.BackupStorageError):
            backup_service.upload_weekly_backup(seeded_db["db"], now=NOW)
    with patch("app.services.storage_client.httpx.put", side_effect=httpx.ConnectError("boom")):
        with pytest.raises(backup_service.BackupStorageError):
            backup_service.upload_weekly_backup(seeded_db["db"], now=NOW)


def test_prune_failure_after_upload_keeps_the_backup(seeded_db, monkeypatch):
    """업로드가 끝났으면 오래된 백업 정리 실패(목록 오류·이상한 응답)는 경고만 — 잡 전체를 실패로 만들지 않는다."""
    _configure_storage(monkeypatch)
    with (
        patch("app.services.storage_client.httpx.put", return_value=_resp("PUT")),
        patch("app.services.storage_client.httpx.post", return_value=_resp("POST", status=500)),
    ):
        assert backup_service.upload_weekly_backup(seeded_db["db"], now=NOW) == "backups/2026-08-10.json.gz"
