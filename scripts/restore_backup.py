"""가구 백업을 **빈** DB에 되살린다 — 절차는 .claude/rules/deploy.md "백업 되살리기".

    # 1) 대상 DB를 백업 시점 리비전까지 올린다(백업 JSON의 alembic_revision)
    DATABASE_URL=<대상> alembic upgrade <리비전>
    # 2) 되살리기 — 로컬 파일(.json 또는 .json.gz) 또는 Storage 키
    python scripts/restore_backup.py --database-url <대상> backups/2026-12-07.json.gz --from-storage
    python scripts/restore_backup.py --database-url <대상> nestlio-backup-20261207.json

안전장치: 대상이 앱 설정의 DATABASE_URL(로컬 .env = 운영 DB)과 같으면 거부, 대상 테이블이 하나라도 차 있으면 거부,
리비전이 다르면 거부(`--allow-revision-mismatch`로만 넘어감). 전부 한 트랜잭션이라 실패하면 아무것도 남지 않는다.
Storage에서 받을 때만 .env의 SUPABASE_* 설정을 쓴다(읽기만)."""

import argparse
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import settings  # noqa: E402
from app.services import backup_restore_service, backup_service, storage_client  # noqa: E402


def _same_database(a: str, b: str) -> bool:
    ua, ub = make_url(a), make_url(b)
    return (ua.host, ua.port, ua.database, ua.username) == (ub.host, ub.port, ub.database, ub.username)


def load_backup(source: str, *, from_storage: bool) -> dict:
    if from_storage:
        if not storage_client.is_configured():
            sys.exit("Storage 설정(SUPABASE_PROJECT_URL·SUPABASE_SERVICE_ROLE_KEY)이 없습니다.")
        resp = storage_client.get(source, timeout=60)
        if resp.status_code >= 400:
            sys.exit(f"Storage에서 {source}를 받지 못했습니다 (상태 {resp.status_code}).")
        raw = resp.content
    else:
        raw = Path(source).read_bytes()
    if raw[:2] == backup_service.GZIP_MAGIC:
        raw = gzip.decompress(raw)
    return json.loads(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="nestlio 가구 백업을 빈 DB에 되살린다")
    parser.add_argument("source", help="백업 파일 경로 또는 --from-storage면 Storage 키(backups/YYYY-MM-DD.json.gz)")
    parser.add_argument("--database-url", required=True, help="되살릴 대상 DB(빈 household 스키마, 백업과 같은 리비전)")
    parser.add_argument("--from-storage", action="store_true", help="source를 Supabase Storage 키로 읽는다")
    parser.add_argument("--allow-revision-mismatch", action="store_true", help="리비전이 달라도 진행(칸이 맞는지 직접 확인)")
    args = parser.parse_args(argv)

    if _same_database(args.database_url, settings.database_url):
        print("대상이 앱 설정의 DATABASE_URL과 같습니다 — 운영 DB에는 되살리지 않습니다.", file=sys.stderr)
        return 2

    data = load_backup(args.source, from_storage=args.from_storage)
    backup_restore_service.validate_backup(data)
    print(f"백업: 형식 {data['format']}, {data.get('exported_at')}, 리비전 {data.get('alembic_revision') or '(없음)'}")

    engine = create_engine(args.database_url)
    with Session(engine) as db:
        try:
            result = backup_restore_service.restore_household(
                db, data, allow_revision_mismatch=args.allow_revision_mismatch
            )
        except (backup_restore_service.RestoreTargetNotEmptyError, backup_restore_service.RevisionMismatchError) as exc:
            db.rollback()
            print(str(exc), file=sys.stderr)
            return 1
        db.commit()

    for name, count in result.inserted.items():
        print(f"  {name}: {count}")
    if result.skipped_tables:
        print("대상 스키마에 없어 건너뛴 테이블: " + ", ".join(result.skipped_tables))
    for name, columns in result.dropped_columns.items():
        print(f"대상 테이블 {name}에 없어 버린 칸: {', '.join(columns)}")
    print(f"완료 — {sum(result.inserted.values())}행. Google 연결(scripts/google_auth_setup.py)은 다시 해야 합니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
