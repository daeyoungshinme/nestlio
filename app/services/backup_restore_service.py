"""가구 백업(`backup_service.export_household`) 되살리기 — **같은 스키마의 빈 DB**에 넣는다.

운영 DB를 덮어쓰는 도구가 아니다. 새 Supabase 프로젝트(또는 임베디드 Postgres)를 백업 시점의 리비전까지
`alembic upgrade`한 뒤 `scripts/restore_backup.py`로 부른다. 지킬 것:
- 대상의 `household` 테이블이 모두 비어 있어야 한다(섞이면 id가 부딪치거나 중복이 생긴다).
- 백업의 `alembic_revision`과 대상 리비전이 같아야 한다(형식 1 백업엔 리비전이 없어 사람이 맞춘다).
- 값은 칸 타입대로 되돌린다(`_jsonable`의 역: 금액 Decimal, 날짜·시각 ISO, UUID).
- 같은 테이블을 가리키는 FK(배우자 제거자·환불 원 거래·이전 할일)는 먼저 비워 넣고 나중에 채운다 — PK 순서와
  참조 순서가 달라도 즉시 검사하는 FK에 걸리지 않게.
- 백업에서 뺀 것은 돌아오지 않는다: Google 토큰(재연결 필요), growlio 전송 큐, 초대 토큰(새 무작위 값 — 옛 링크는 무효).
- Postgres면 정수 PK 시퀀스를 최댓값으로 맞춘다(안 하면 다음 INSERT가 id 1부터 부딪친다).

커밋은 호출자가 한다(스크립트는 한 트랜잭션으로 넣고 끝에 커밋)."""

import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, DateTime, Integer, Numeric, Table, Uuid, func, select, text, update
from sqlalchemy.orm import Session

import app.models  # noqa: F401 — 모든 모델을 메타데이터에 올린다
from app.database import Base
from app.errors import ConflictError, InvalidInputError
from app.services import backup_service

SUPPORTED_FORMATS = frozenset({1, 2})
# 백업에서 뺀 칸 중 NOT NULL인 것 — 되살릴 때 채울 값
EXCLUDED_COLUMN_FILLERS: dict[str, dict[str, Callable[[], Any]]] = {
    "invites": {"token": lambda: secrets.token_urlsafe(32)},
}
INSERT_CHUNK = 500


class InvalidBackupError(InvalidInputError):
    pass


class RestoreTargetNotEmptyError(ConflictError):
    pass


class RevisionMismatchError(ConflictError):
    pass


@dataclass
class RestoreResult:
    inserted: dict[str, int]
    skipped_tables: list[str] = field(default_factory=list)  # 백업엔 있는데 대상 스키마에 없는 테이블
    dropped_columns: dict[str, list[str]] = field(default_factory=dict)  # 백업엔 있는데 대상 테이블에 없는 칸


def _parse(column_type: Any, value: Any) -> Any:
    if value is None:
        return None
    # DateTime을 Date보다 먼저 — 서로 하위 타입은 아니지만 순서를 고정해 둔다
    if isinstance(column_type, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(column_type, Date):
        return date.fromisoformat(value)
    if isinstance(column_type, Numeric) and not isinstance(column_type, Integer):
        return Decimal(value)
    if isinstance(column_type, Uuid):
        return uuid.UUID(value)
    return value


def _self_referencing_columns(table: Table) -> list[str]:
    return [column.name for column in table.columns if any(fk.column.table is table for fk in column.foreign_keys)]


def validate_backup(data: Any) -> None:
    if not isinstance(data, dict) or data.get("app") != "nestlio" or not isinstance(data.get("tables"), dict):
        raise InvalidBackupError("nestlio 백업 파일이 아닙니다.")
    if data.get("format") not in SUPPORTED_FORMATS:
        raise InvalidBackupError(f"모르는 백업 형식입니다: {data.get('format')!r}")


def non_empty_tables(db: Session) -> list[str]:
    return [
        table.name
        for table in Base.metadata.sorted_tables
        if db.execute(select(func.count()).select_from(table)).scalar()
    ]


def restore_household(db: Session, data: dict, *, allow_revision_mismatch: bool = False) -> RestoreResult:
    """백업을 대상 DB에 넣는다(커밋하지 않음). 대상이 비어 있지 않거나 리비전이 다르면 아무것도 넣지 않고 예외."""
    validate_backup(data)
    backup_revision = data.get("alembic_revision")
    target_revision = backup_service.current_revision(db)
    if backup_revision and target_revision and backup_revision != target_revision and not allow_revision_mismatch:
        raise RevisionMismatchError(
            f"백업은 리비전 {backup_revision}인데 대상 DB는 {target_revision}입니다 — "
            f"대상을 `alembic upgrade {backup_revision}`으로 맞춘 뒤 다시 실행하세요."
        )
    if occupied := non_empty_tables(db):
        raise RestoreTargetNotEmptyError("대상 DB가 비어 있지 않습니다: " + ", ".join(occupied))

    tables_by_name = {table.name: table for table in Base.metadata.sorted_tables}
    result = RestoreResult(inserted={}, skipped_tables=sorted(set(data["tables"]) - set(tables_by_name)))
    deferred: list[tuple[Table, dict]] = []

    for table in Base.metadata.sorted_tables:
        rows = data["tables"].get(table.name)
        if not rows:
            continue
        known = {column.name: column for column in table.columns}
        extra = sorted({key for row in rows for key in row} - set(known))
        if extra:
            result.dropped_columns[table.name] = extra
        self_refs = _self_referencing_columns(table)
        fillers = EXCLUDED_COLUMN_FILLERS.get(table.name, {})
        prepared = []
        for row in rows:
            values = {name: _parse(known[name].type, value) for name, value in row.items() if name in known}
            for name, make in fillers.items():
                values.setdefault(name, make())
            later = {name: values.pop(name) for name in self_refs if values.get(name) is not None}
            if later:
                pk = {column.name: values[column.name] for column in table.primary_key.columns}
                # 나중 UPDATE가 onupdate(updated_at=now_kst)를 다시 찍지 않게 원래 값을 함께 넣는다
                kept = {column.name: values.get(column.name) for column in table.columns if column.onupdate is not None}
                deferred.append((table, {"pk": pk, "values": later | kept}))
                values.update(dict.fromkeys(later))
            prepared.append(values)
        for start in range(0, len(prepared), INSERT_CHUNK):
            db.execute(table.insert(), prepared[start : start + INSERT_CHUNK])
        result.inserted[table.name] = len(prepared)

    for table, item in deferred:
        condition = [table.c[name] == value for name, value in item["pk"].items()]
        db.execute(update(table).where(*condition).values(**item["values"]))

    if db.get_bind().dialect.name == "postgresql":
        _reset_sequences(db)
    return result


def _reset_sequences(db: Session) -> None:
    """정수 단일 PK 테이블의 시퀀스를 최댓값 다음으로 — 시퀀스가 없는 PK(지운 거래 스냅샷처럼 id를 직접 넣는 표)는 건너뛴다."""
    for table in Base.metadata.sorted_tables:
        pk = list(table.primary_key.columns)
        if len(pk) != 1 or not isinstance(pk[0].type, Integer):
            continue
        qualified = f"{table.schema}.{table.name}" if table.schema else table.name
        sequence = db.execute(
            text("SELECT pg_get_serial_sequence(:table, :column)"), {"table": qualified, "column": pk[0].name}
        ).scalar()
        if sequence is None:
            continue
        db.execute(
            text(
                f"SELECT setval(:sequence, COALESCE((SELECT MAX({pk[0].name}) FROM {qualified}), 1),"  # noqa: S608 — 모델 이름만
                f" (SELECT MAX({pk[0].name}) FROM {qualified}) IS NOT NULL)"
            ),
            {"sequence": sequence},
        )
