"""Supabase Storage REST 조각 — URL·헤더·"없음" 판정. HTTP는 patch로만 본다(tests/CLAUDE.md Mocking)."""

from unittest.mock import patch

import httpx
import pytest

from app.services import storage_client


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setattr(storage_client.settings, "supabase_project_url", "https://example.supabase.co")
    monkeypatch.setattr(storage_client.settings, "supabase_service_role_key", "service-role-key")
    monkeypatch.setattr(storage_client.settings, "supabase_storage_bucket", "nestlio-media")


def test_is_configured_needs_both_url_and_key(monkeypatch, configured):
    assert storage_client.is_configured()
    monkeypatch.setattr(storage_client.settings, "supabase_service_role_key", "")
    assert not storage_client.is_configured()


@pytest.mark.parametrize("status, missing", [(404, True), (400, True), (200, False), (403, False), (500, False)])
def test_is_not_found_treats_supabase_400_as_missing(status, missing):
    resp = httpx.Response(status, request=httpx.Request("HEAD", "https://example.com"))
    assert storage_client.is_not_found(resp) is missing


def test_put_upserts_with_service_role_headers(configured):
    ok = httpx.Response(200, request=httpx.Request("PUT", "https://example.com"))
    with patch("app.services.storage_client.httpx.put", return_value=ok) as put:
        storage_client.put("backups/2026-08-10.json.gz", b"x", "application/gzip", timeout=60)
    assert put.call_args.args[0] == "https://example.supabase.co/storage/v1/object/nestlio-media/backups/2026-08-10.json.gz"
    headers = put.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer service-role-key" and headers["apikey"] == "service-role-key"
    assert headers["x-upsert"] == "true" and put.call_args.kwargs["timeout"] == 60


def test_list_and_delete_use_bucket_endpoints(configured):
    ok = httpx.Response(200, json=[], request=httpx.Request("POST", "https://example.com"))
    with (
        patch("app.services.storage_client.httpx.post", return_value=ok) as post,
        patch("app.services.storage_client.httpx.request", return_value=ok) as request,
    ):
        storage_client.list_names("backups")
        storage_client.delete(["backups/a.json.gz"])
    assert post.call_args.args[0] == "https://example.supabase.co/storage/v1/object/list/nestlio-media"
    assert post.call_args.kwargs["json"]["prefix"] == "backups"
    assert request.call_args.args == ("DELETE", "https://example.supabase.co/storage/v1/object/nestlio-media")
    assert request.call_args.kwargs["json"] == {"prefixes": ["backups/a.json.gz"]}
