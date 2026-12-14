"""모델 ↔ 마이그레이션 드리프트 가드 (CI에서 실행).

`tests/test_migrations.py`는 체인 무결성(head 1개, down_revision 연결, base 1개)만 본다.
컬럼을 추가하고 리비전 생성을 잊어도 그 테스트는 통과하고, 배포(`alembic upgrade head`)
후에야 런타임에서 터진다. 이 스크립트가 그 공백을 메운다:

  1. 임베디드 PostgreSQL(`pgserver`)에 빈 DB를 만들고 `alembic upgrade head`
  2. `alembic revision --autogenerate` 가 비어 있는 마이그레이션을 만드는지 확인
     (= 현재 모델 == 마이그레이션 head)
  3. 하나라도 `op.*` 작업이 나오면 non-zero exit + 그 작업 목록 출력
  4. pg_cron 트리거 조건 함수(`scripts/sql/setup_pg_cron.sql`의 `household.tick_due`)가 이 스키마에서 맞게 도는지 확인
  5. 가구 백업을 다른 빈 DB에 되살려 다시 내보낸 값이 같은지(`backup_restore_service` 리허설)

SQLite로는 대체할 수 없다 — 모델·마이그레이션이 `household` 스키마와 raw SQL을 쓴다.

    pip install pgserver   # requirements-dev.txt 에 포함
    python scripts/check_migration_drift.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = ROOT / "migrations" / "versions"

try:
    import pgserver
except ImportError:
    sys.exit("pgserver가 필요합니다:  pip install pgserver  (requirements-dev.txt)")


def _alembic(db_uri: str, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["DATABASE_URL"] = db_uri.replace("postgresql://", "postgresql+psycopg2://")
    env["PYTHONPATH"] = str(ROOT)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def _drift_ops(probe_body: str) -> list[str]:
    """autogenerate가 만든 리비전 파일의 upgrade() 본문에서 실제 스키마 변경 라인을 추출한다.

    render_as_batch=True 라 변경은 `with op.batch_alter_table(...)` / `batch_op.*` 형태로도
    나온다. `# ###` 주석·빈 줄·`pass` 를 걷어내고, env.py가 항상 넣는 CREATE SCHEMA 는 뺀다.
    남는 게 있으면 드리프트."""
    up = probe_body.split("def upgrade")[1].split("def downgrade")[0]
    ops = []
    for raw in up.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#") or ln in ("pass", '"""', "):"):
            continue
        if "CREATE SCHEMA" in ln:
            continue
        if ln.startswith(("op.", "batch_op.", "with op.")):
            ops.append(ln)
    return ops


# (이름, 일정 행 또는 None, 지금, 앱을 깨워야 하나). 행 = start_at, frequency, recurrence_end_date, 리마인더 분, completed_at, created_at
_OLD = "2026-01-01 09:00"
_TICK_DUE_CASES = [
    ("정해진 시각", None, "2026-12-07 07:10", True),
    ("정해진 시각 재시도", None, "2026-12-07 20:20", True),
    ("정해진 시각 전", None, "2026-12-07 07:00", False),
    ("평시", None, "2026-12-07 15:10", False),
    ("단건 리마인더 10분 전", ("2026-12-07 16:20", "once", None, 60, None, _OLD), "2026-12-07 15:10", True),
    ("단건 리마인더 아직", ("2026-12-07 16:30", "once", None, 60, None, _OLD), "2026-12-07 15:10", False),
    ("단건 완료함", ("2026-12-07 16:20", "once", None, 60, "2026-12-07 10:00", _OLD), "2026-12-07 15:10", False),
    ("이미 시작함", ("2026-12-07 15:05", "once", None, 0, None, _OLD), "2026-12-07 15:10", False),
    ("리마인더 시각 뒤에 방금 만듦", ("2026-12-07 16:00", "once", None, 180, None, "2026-12-07 15:05"), "2026-12-07 15:10", True),
    ("리마인더 없음", ("2026-12-07 15:15", "once", None, None, None, _OLD), "2026-12-07 15:10", False),
    ("매주 같은 요일, 하루 전", ("2026-11-03 15:10", "weekly", None, 1440, None, _OLD), "2026-12-07 15:10", True),
    ("매주 다른 요일", ("2026-11-04 15:10", "weekly", None, 1440, None, _OLD), "2026-12-07 15:10", False),
    ("매주 종료됨", ("2026-11-03 15:10", "weekly", "2026-12-07", 1440, None, _OLD), "2026-12-07 15:10", False),
    ("매월 31일 → 11월 30일", ("2026-08-31 16:10", "monthly", None, 60, None, _OLD), "2026-11-30 15:10", True),
    ("매월 다른 날", ("2026-08-31 16:10", "monthly", None, 60, None, _OLD), "2026-11-29 15:10", False),
    ("매주 자정을 넘긴 회차", ("2026-12-01 00:05", "weekly", None, 10, None, _OLD), "2026-12-07 23:50", True),
]


def _tick_due_failures(db_uri: str) -> list[str]:
    import psycopg2

    sql = (ROOT / "scripts" / "sql" / "setup_pg_cron.sql").read_text(encoding="utf-8")
    function_sql = sql.split("-- [tick_due:begin]")[1].split("-- [tick_due:end]")[0]
    failures = []
    conn = psycopg2.connect(db_uri)
    try:
        with conn.cursor() as cur:
            cur.execute(function_sql)
            user_id = "00000000-0000-0000-0000-000000000001"
            cur.execute(
                "insert into household.users (id, email, display_name) values (%s, 'tick@example.com', 'tick')", (user_id,)
            )
            for name, event, now, expected in _TICK_DUE_CASES:
                cur.execute("delete from household.events")
                if event is not None:
                    cur.execute(
                        "insert into household.events (title, all_day, start_at, frequency, recurrence_end_date,"
                        " reminder_minutes_before, completed_at, created_at, created_by)"
                        " values ('t', false, %s, %s, %s, %s, %s, %s, %s)",
                        (*event, user_id),
                    )
                cur.execute("select household.tick_due(%s::timestamp)", (now,))
                if cur.fetchone()[0] is not expected:
                    failures.append(f"{name} ({now}): {expected}여야 한다")
    finally:
        conn.rollback()
        conn.close()
    return failures


def _sqlalchemy_uri(db_uri: str) -> str:
    return db_uri.replace("postgresql://", "postgresql+psycopg2://")


def _restore_rehearsal_failures(source_uri: str, target_uri: str) -> list[str]:
    """백업 → 빈 DB 되살리기 리허설(`backup_restore_service`) — Postgres에서만 보이는 것(UUID·Numeric 왕복, 즉시 검사
    FK, 시퀀스 재설정, 버전 테이블 리비전)을 본다. 앱 설정은 로컬 .env를 읽지 않게 하고 엔진은 여기서 따로 만든다."""
    os.environ["NESTLIO_ENV_FILE"] = ""
    os.environ["DATABASE_URL"] = _sqlalchemy_uri(source_uri)
    sys.path.insert(0, str(ROOT))
    import uuid
    from datetime import date, datetime
    from decimal import Decimal

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.models.category import Category
    from app.models.todo import Todo
    from app.models.transaction import Transaction
    from app.models.user import User
    from app.services import backup_restore_service, backup_service

    now = datetime(2026, 12, 7, 3, 0)
    failures = []
    with Session(create_engine(_sqlalchemy_uri(source_uri))) as src:
        remover = User(id=uuid.UUID("ffffffff-0000-0000-0000-000000000000"), email="b@example.com", display_name="B")
        removed = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            email="c@example.com",
            display_name="C",
            removed_at=now,
            removed_by_id=remover.id,
        )
        food = Category(name="식비", type="variable", color="#14b8a6", sort_order=0)
        src.add_all([remover, removed, food])
        src.flush()
        original = Transaction(
            user_id=remover.id, category_id=food.id, type="expense", amount=Decimal("12000.50"),
            transaction_date=date(2026, 12, 1),
        )
        src.add(original)
        src.flush()
        src.add(Transaction(
            user_id=remover.id, category_id=food.id, type="expense", amount=Decimal("-2000.00"),
            transaction_date=date(2026, 12, 3), refund_of_id=original.id,
        ))
        src.add(Transaction(
            user_id=remover.id, category_id=food.id, type="expense", amount=Decimal("3000.00"),
            transaction_date=date(2026, 12, 1), split_of_id=original.id,
        ))
        first = Todo(title="분리수거", created_by=remover.id)
        src.add(first)
        src.flush()
        src.add(Todo(title="분리수거", created_by=remover.id, previous_todo_id=first.id))
        src.commit()
        data = backup_service.export_household(src, now=now)

    if not data["alembic_revision"]:
        failures.append("백업에 alembic_revision이 없다(버전 테이블을 못 읽음)")
    with Session(create_engine(_sqlalchemy_uri(target_uri))) as dst:
        backup_restore_service.restore_household(dst, data)
        dst.commit()
        restored = backup_service.export_household(dst, now=now)
        if restored["tables"] != data["tables"]:
            changed = [name for name in data["tables"] if restored["tables"].get(name) != data["tables"][name]]
            failures.append("되살린 뒤 다시 내보낸 값이 다르다: " + ", ".join(changed))
        # 시퀀스를 맞췄으면 새 행이 기존 id와 부딪치지 않는다
        dst.add(Category(name="새 카테고리", type="variable", color="#14b8a6", sort_order=1))
        dst.commit()
        try:
            backup_restore_service.restore_household(dst, data)
            failures.append("차 있는 DB에 되살리기를 거부하지 않았다")
        except backup_restore_service.RestoreTargetNotEmptyError:
            dst.rollback()
    return failures


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        srv = pgserver.get_server(d)
        try:
            # get_uri(database=...) 로 받아야 한다 — Linux의 pgserver는 unix 소켓 URI라
            # 문자열을 rsplit("/")로 자르면 소켓 경로가 깨진다.
            srv.psql("DROP DATABASE IF EXISTS drift_db WITH (FORCE);")
            srv.psql("CREATE DATABASE drift_db;")
            srv.psql("\\c drift_db\nCREATE SCHEMA IF NOT EXISTS household;")
            db_uri = srv.get_uri(database="drift_db")

            r = _alembic(db_uri, "upgrade", "head")
            if r.returncode:
                sys.exit(f"alembic upgrade head 실패:\n{r.stderr}")

            probe = _alembic(db_uri, "revision", "--autogenerate", "-m", "_drift_probe")
            generated = list(VERSIONS.glob("*_drift_probe.py"))
            ops: list[str] = []
            try:
                for g in generated:
                    ops += _drift_ops(g.read_text(encoding="utf-8"))
            finally:
                for g in generated:
                    g.unlink()
            if probe.returncode:
                sys.exit(f"alembic revision --autogenerate 실패:\n{probe.stderr}")

            if ops:
                joined = "\n    ".join(ops)
                sys.exit(
                    "[drift] 모델과 마이그레이션 head가 어긋납니다. autogenerate가 만든 작업:\n"
                    f"    {joined}\n\n"
                    "→ `alembic revision --autogenerate -m \"...\"` 로 리비전을 만들고 커밋하세요."
                )
            print("[ok] 모델 == 마이그레이션 head (autogenerate diff 없음)")

            if failures := _tick_due_failures(db_uri):
                sys.exit("[tick_due] pg_cron 트리거 조건이 어긋납니다:\n    " + "\n    ".join(failures))
            print(f"[ok] household.tick_due {len(_TICK_DUE_CASES)}건")

            srv.psql("DROP DATABASE IF EXISTS restore_db WITH (FORCE);")
            srv.psql("CREATE DATABASE restore_db;")
            srv.psql("\\c restore_db\nCREATE SCHEMA IF NOT EXISTS household;")
            restore_uri = srv.get_uri(database="restore_db")
            r = _alembic(restore_uri, "upgrade", "head")
            if r.returncode:
                sys.exit(f"되살리기 대상 alembic upgrade head 실패:\n{r.stderr}")
            if failures := _restore_rehearsal_failures(db_uri, restore_uri):
                sys.exit("[restore] 백업 되살리기 리허설 실패:\n    " + "\n    ".join(failures))
            print("[ok] 백업 → 빈 DB 되살리기 리허설")
        finally:
            srv.cleanup()


if __name__ == "__main__":
    main()
