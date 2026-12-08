import uuid
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.invite import Invite
from app.models.user import User
from app.services import backup_restore_service, backup_service, tag_service, todo_service, transaction_refund_service
from tests.factories import make_transaction

NOW = datetime(2026, 8, 10, 3, 0)


@pytest.fixture
def empty_target():
    """conftest `db_session`과 같은 방식의 빈 DB(FK 강제) — 되살릴 대상."""
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    ).execution_options(schema_translate_map={"household": None})
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _household(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    # PK(UUID) 순서로 넣으면 제거자보다 제거된 사람이 먼저 들어간다 — 자기참조 FK는 나중에 채워야 한다
    remover = User(id=uuid.UUID("ffffffff-0000-0000-0000-000000000000"), email="b@example.com", display_name="B")
    removed = User(
        id=uuid.UUID("0aaaaaaa-0000-0000-0000-000000000000"),  # 숫자만이면 SQLite가 정수로 바꾼다
        email="c@example.com",
        display_name="C",
        removed_at=NOW,
        removed_by_id=remover.id,
    )
    db.add_all([remover, removed])
    db.commit()
    original = make_transaction(db, user, food, "12000.50", date(2026, 8, 1), owner_user_id=remover.id)
    original.tags = tag_service.resolve_tags(db, ["여행", "제주"])  # 복합 PK 연결 표도 되살아나야 한다
    db.commit()
    transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("2000"), transaction_date=date(2026, 8, 3)
    )
    first = todo_service.create_todo(db, user.id, "분리수거", frequency="weekly", due_date=date(2026, 8, 3))
    todo_service.set_completed(db, first.id, True, user.id, now=NOW)  # 다음 회차가 previous_todo_id로 잇는다
    db.add(Invite(email="x@example.com", token="secret", invited_by_id=user.id, expires_at=NOW))
    db.commit()
    return db


def test_restored_household_exports_the_same(seeded_db, empty_target):
    source = _household(seeded_db)
    data = backup_service.export_household(source, now=NOW)

    result = backup_restore_service.restore_household(empty_target, data)
    empty_target.commit()

    assert result.inserted["users"] == 3 and result.inserted["transactions"] == 2
    assert (result.inserted["tags"], result.inserted["transaction_tags"]) == (2, 4)  # 환불도 원 거래 태그를 따라 받는다
    assert result.skipped_tables == [] and result.dropped_columns == {}
    restored = backup_service.export_household(empty_target, now=NOW)
    assert restored["tables"] == data["tables"]
    # 빠진 초대 토큰은 새 무작위 값(옛 링크는 무효)
    invite = empty_target.query(Invite).one()
    assert invite.token and invite.token != "secret"


def test_refuses_target_that_is_not_empty(seeded_db):
    data = backup_service.export_household(seeded_db["db"], now=NOW)
    with pytest.raises(backup_restore_service.RestoreTargetNotEmptyError, match="users"):
        backup_restore_service.restore_household(seeded_db["db"], data)


def test_refuses_revision_mismatch_unless_allowed(seeded_db, empty_target):
    data = backup_service.export_household(seeded_db["db"], now=NOW) | {"alembic_revision": "aaa"}
    with patch.object(backup_service, "current_revision", return_value="bbb"):
        with pytest.raises(backup_restore_service.RevisionMismatchError, match="alembic upgrade aaa"):
            backup_restore_service.restore_household(empty_target, data)
        result = backup_restore_service.restore_household(empty_target, data, allow_revision_mismatch=True)
    assert result.inserted["categories"] == 4


def test_unknown_tables_and_columns_are_reported_not_inserted(seeded_db, empty_target):
    data = backup_service.export_household(seeded_db["db"], now=NOW)
    data["tables"]["dropped_table"] = [{"id": 1}]
    for row in data["tables"]["categories"]:
        row["old_column"] = "x"

    result = backup_restore_service.restore_household(empty_target, data)

    assert result.skipped_tables == ["dropped_table"]
    assert result.dropped_columns == {"categories": ["old_column"]}


@pytest.mark.parametrize(
    "data",
    [None, {"app": "other", "format": 2, "tables": {}}, {"app": "nestlio", "format": 99, "tables": {}}],
)
def test_rejects_files_that_are_not_nestlio_backups(empty_target, data):
    with pytest.raises(backup_restore_service.InvalidBackupError):
        backup_restore_service.restore_household(empty_target, data)


def test_export_carries_revision_and_row_counts(seeded_db):
    data = backup_service.export_household(seeded_db["db"], now=NOW)
    assert data["format"] == 2
    assert data["alembic_revision"] is None  # 테스트 SQLite엔 버전 테이블이 없다
    assert data["row_counts"]["categories"] == 4 and data["row_counts"]["users"] == 1


def test_script_refuses_the_configured_app_database(monkeypatch, capsys):
    from scripts import restore_backup

    monkeypatch.setattr(restore_backup.settings, "database_url", "postgresql+psycopg2://u:p@prod-host:5432/postgres")
    code = restore_backup.main(["x.json", "--database-url", "postgresql://u:other@prod-host:5432/postgres"])

    assert code == 2
    assert "운영 DB" in capsys.readouterr().err
