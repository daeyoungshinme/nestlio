"""가구 데이터 전체 내보내기(JSON)와 주간 자동 백업(Supabase Storage).

내보내기는 `household` 스키마의 모델 테이블을 메타데이터 순회로 전부 담는다 — 새 테이블도 따로 손대지 않아도 들어간다.
시크릿·운영 큐는 뺀다: Google OAuth 토큰, 초대 토큰(수락 링크 자체), growlio 전송 큐(되돌릴 데이터가 아니라 보낼 동작).
복원 도구는 아직 없다 — 이 파일은 "사라지지 않게" 남겨 두는 용도다(형식은 `format`으로 구분)."""

import gzip
import json
import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401 — 모든 모델을 메타데이터에 올린다(순회 대상)
from app.database import Base
from app.errors import UpstreamError
from app.services import storage_client

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1
EXCLUDED_TABLES = frozenset({"google_oauth_tokens", "growlio_push_queue"})
EXCLUDED_COLUMNS: dict[str, frozenset[str]] = {"invites": frozenset({"token"})}

BACKUP_PREFIX = "backups"
KEEP_BACKUPS = 8


class BackupNotConfiguredError(UpstreamError):
    pass


class BackupStorageError(UpstreamError):
    pass


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def export_household(db: Session, *, now: datetime) -> dict:
    """{app, format, exported_at, tables: {테이블명: [행 dict]}} — 행은 PK 순, 금액은 문자열, 날짜·시각은 ISO."""
    tables: dict[str, list[dict]] = {}
    for table in Base.metadata.sorted_tables:
        if table.name in EXCLUDED_TABLES:
            continue
        skip = EXCLUDED_COLUMNS.get(table.name, frozenset())
        columns = [column for column in table.columns if column.name not in skip]
        rows = db.execute(select(*columns).order_by(*table.primary_key.columns)).all()
        tables[table.name] = [
            {column.name: _jsonable(value) for column, value in zip(columns, row, strict=True)} for row in rows
        ]
    return {"app": "nestlio", "format": FORMAT_VERSION, "exported_at": now.isoformat(), "tables": tables}


def export_json_bytes(db: Session, *, now: datetime) -> bytes:
    return json.dumps(export_household(db, now=now), ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def backup_key(day: date) -> str:
    return f"{BACKUP_PREFIX}/{day.isoformat()}.json.gz"


def _check(resp: httpx.Response, action: str) -> None:
    if resp.status_code >= 400:
        logger.warning("backup_storage_error action=%s status=%s body=%s", action, resp.status_code, resp.text[:500])
        raise BackupStorageError(f"백업 {action}에 실패했습니다 (스토리지 오류 {resp.status_code})")


def upload_weekly_backup(db: Session, *, now: datetime) -> str | None:
    """전체 내보내기를 gzip으로 `backups/YYYY-MM-DD.json.gz`에 올리고 최근 `KEEP_BACKUPS`개만 남긴다.
    같은 날 다시 돌면 같은 키를 덮어쓴다(멱등). Storage가 설정되지 않았으면 `BackupNotConfiguredError` — 성공으로
    끝내면 설정 › 자동 작업 기록에 "자동 백업 성공"으로 보이는데 실제로는 아무것도 올라가지 않는다. 오래된 백업 정리가
    실패해도 업로드는 끝났으므로 경고만 남긴다(다음 주에 다시 정리한다)."""
    if not storage_client.is_configured():
        raise BackupNotConfiguredError("Supabase Storage가 설정되지 않아 백업을 올리지 못했습니다.")
    key = backup_key(now.date())
    body = gzip.compress(export_json_bytes(db, now=now), mtime=0)
    try:
        _check(storage_client.put(key, body, "application/gzip", timeout=60), "업로드")
    except httpx.HTTPError as exc:
        raise BackupStorageError("백업 중 네트워크 오류가 발생했습니다.") from exc
    try:
        _prune_old_backups()
    except (BackupStorageError, httpx.HTTPError, ValueError, TypeError):
        logger.warning("weekly_backup_prune_failed", exc_info=True)
    return key


def _prune_old_backups() -> None:
    resp = storage_client.list_names(BACKUP_PREFIX)
    _check(resp, "목록 조회")
    names = sorted(
        item["name"] for item in resp.json() if isinstance(item, dict) and str(item.get("name", "")).endswith(".json.gz")
    )
    stale = names[:-KEEP_BACKUPS]
    if stale:
        _check(storage_client.delete([f"{BACKUP_PREFIX}/{name}" for name in stale]), "정리")
