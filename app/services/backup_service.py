"""가구 데이터 전체 내보내기(JSON)와 주간 자동 백업(Supabase Storage).

내보내기는 `household` 스키마의 모델 테이블을 메타데이터 순회로 전부 담는다 — 새 테이블도 따로 손대지 않아도 들어간다.
시크릿·운영 큐는 뺀다: Google OAuth 토큰, 초대 토큰(수락 링크 자체), growlio 전송 큐(되돌릴 데이터가 아니라 보낼 동작).
되살리기는 `backup_restore_service`(+ `scripts/restore_backup.py`) — 형식 2부터 백업 시점의 마이그레이션 리비전을 담아,
같은 스키마의 빈 DB에만 넣는다."""

import gzip
import hashlib
import json
import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import Column, MetaData, String, Table, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import app.models  # noqa: F401 — 모든 모델을 메타데이터에 올린다(순회 대상)
from app.database import Base
from app.errors import UpstreamError
from app.services import storage_client

logger = logging.getLogger(__name__)

# 2: alembic_revision·row_counts 추가(2026-12). 1은 리비전이 없어 복원할 때 대상 스키마를 사람이 맞춘다.
FORMAT_VERSION = 2
EXCLUDED_TABLES = frozenset({"google_oauth_tokens", "growlio_push_queue"})
EXCLUDED_COLUMNS: dict[str, frozenset[str]] = {"invites": frozenset({"token"})}

GZIP_MAGIC = b"\x1f\x8b"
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


# alembic이 관리하는 버전 테이블(모델 메타데이터 밖) — env.py의 version_table_schema="household"
_ALEMBIC_VERSION = Table("alembic_version", MetaData(schema="household"), Column("version_num", String(32)))


def current_revision(db: Session) -> str | None:
    """DB에 적용된 마이그레이션 리비전 — 버전 테이블이 없으면(테스트 SQLite) None. 실패를 savepoint 안에 가둬 Postgres
    트랜잭션이 aborted 상태로 남지 않게 한다."""
    try:
        with db.begin_nested():
            return db.execute(select(_ALEMBIC_VERSION.c.version_num)).scalar()
    except SQLAlchemyError:
        return None


def export_household(db: Session, *, now: datetime) -> dict:
    """{app, format, exported_at, alembic_revision, row_counts, tables: {테이블명: [행 dict]}} — 행은 PK 순, 금액은 문자열,
    날짜·시각은 ISO, UUID는 문자열."""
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
    return {
        "app": "nestlio",
        "format": FORMAT_VERSION,
        "exported_at": now.isoformat(),
        "alembic_revision": current_revision(db),
        "row_counts": {name: len(rows) for name, rows in tables.items()},
        "tables": tables,
    }


def export_json_bytes(db: Session, *, now: datetime) -> bytes:
    return json.dumps(export_household(db, now=now), ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def backup_key(day: date) -> str:
    return f"{BACKUP_PREFIX}/{day.isoformat()}.json.gz"


def _check(resp: httpx.Response, action: str) -> None:
    if resp.status_code >= 400:
        logger.warning("backup_storage_error action=%s status=%s body=%s", action, resp.status_code, resp.text[:500])
        raise BackupStorageError(f"백업 {action}에 실패했습니다 (스토리지 오류 {resp.status_code})")


def upload_weekly_backup(db: Session, *, now: datetime) -> str | None:
    """전체 내보내기를 gzip으로 `backups/YYYY-MM-DD.json.gz`에 올리고 다시 내려받아 같은지 확인한 뒤(`_verify_upload`)
    최근 `KEEP_BACKUPS`개만 남긴다.
    같은 날 다시 돌면 같은 키를 덮어쓴다(멱등). Storage가 설정되지 않았으면 `BackupNotConfiguredError` — 성공으로
    끝내면 설정 › 자동 작업 기록에 "자동 백업 성공"으로 보이는데 실제로는 아무것도 올라가지 않는다. 오래된 백업 정리가
    실패해도 업로드는 끝났으므로 경고만 남긴다(다음 주에 다시 정리한다)."""
    if not storage_client.is_configured():
        raise BackupNotConfiguredError("Supabase Storage가 설정되지 않아 백업을 올리지 못했습니다.")
    key = backup_key(now.date())
    raw = export_json_bytes(db, now=now)
    body = gzip.compress(raw, mtime=0)
    try:
        _check(storage_client.put(key, body, "application/gzip", timeout=60), "업로드")
        _verify_upload(key, raw)
    except httpx.HTTPError as exc:
        raise BackupStorageError("백업 중 네트워크 오류가 발생했습니다.") from exc
    try:
        _prune_old_backups()
    except (BackupStorageError, httpx.HTTPError, ValueError, TypeError):
        logger.warning("weekly_backup_prune_failed", exc_info=True)
    return key


def _verify_upload(key: str, raw: bytes) -> None:
    """올린 파일을 내려받아 압축을 푼 내용이 같은지 본다 — 버킷 설정(형식·크기 제한)이 조용히 다른 내용을 남기는 경우를
    잡는다. 스토리지가 `Content-Encoding: gzip`으로 주면 httpx가 이미 풀어 주므로 gzip 머리가 있을 때만 푼다. 다르면 실패로
    끝내 잡 실패 알림이 가게 한다(오래된 백업은 정리하지 않는다)."""
    resp = storage_client.get(key, timeout=60)
    _check(resp, "확인")
    content = resp.content
    try:
        if content[:2] == GZIP_MAGIC:
            content = gzip.decompress(content)
    except (OSError, EOFError) as exc:
        raise BackupStorageError("올린 백업을 다시 받아 보니 압축이 깨져 있었습니다.") from exc
    if hashlib.sha256(content).digest() != hashlib.sha256(raw).digest():
        raise BackupStorageError("올린 백업을 다시 받아 보니 내용이 달랐습니다.")


def _prune_old_backups() -> None:
    resp = storage_client.list_names(BACKUP_PREFIX)
    _check(resp, "목록 조회")
    names = sorted(
        item["name"] for item in resp.json() if isinstance(item, dict) and str(item.get("name", "")).endswith(".json.gz")
    )
    stale = names[:-KEEP_BACKUPS]
    if stale:
        _check(storage_client.delete([f"{BACKUP_PREFIX}/{name}" for name in stale]), "정리")
