import os
import sys
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import String, create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# 로컬 .env(코칭 임계값·CORS 등)를 읽지 않는다 — 기본값 기준으로 쓴 경계값 테스트가 개발자 PC에서만 실패하지 않게.
# app을 import하기 전에 정해야 한다(app.config가 import 시점에 settings를 만든다).
os.environ["NESTLIO_ENV_FILE"] = ""

import app.models  # noqa: F401 ensures all models are registered on Base.metadata
from app.database import Base, get_db
from app.dependencies import get_bearer_token, get_current_user, get_token_payload
from app.main import app as fastapi_app
from app.models.category import Category
from app.models.user import User


def _enforce_string_lengths(mapper, connection, target):
    """SQLite는 VARCHAR(n) 길이를 강제하지 않아 운영 Postgres에서만 터지는 길이 초과(예: String(20)에
    26자 ISO datetime)가 테스트를 통과해 버린다 — flush 직전에 String(n) 컬럼 값 길이를 대신 검사한다."""
    for attr in mapper.column_attrs:
        for column in attr.columns:
            length = getattr(column.type, "length", None)
            if not isinstance(column.type, String) or length is None:
                continue
            value = getattr(target, attr.key, None)
            if isinstance(value, str) and len(value) > length:
                raise AssertionError(
                    f"{mapper.class_.__name__}.{attr.key}: {len(value)}자 > String({length}) — Postgres에서 실패한다"
                )


@compiles(postgresql.UUID, "sqlite")
def _uuid_as_text_on_sqlite(type_, compiler, **kw):
    """SQLite에선 `UUID` 컬럼 타입명이 NUMERIC 친화도라, 숫자와 `e` 하나로만 된 hex(예: `123e4567…`)를
    실수로 바꿔 저장한다 — 읽을 때 `UUID(inf)`로 실패하는 드문 플래키. TEXT 친화도(`CHAR(32)`)로 만든다."""
    return "CHAR(32)"


event.listen(Base, "before_insert", _enforce_string_lengths, propagate=True)
event.listen(Base, "before_update", _enforce_string_lengths, propagate=True)


def _guard_for_update_outer_join(conn, clauseelement, multiparams, params, execution_options):
    """SQLite는 FOR UPDATE를 무시하지만 Postgres는 OUTER JOIN의 nullable 쪽에 잠금을 걸면 거부한다 — `lazy="joined"`
    관계가 있는 모델을 엔티티째 `with_for_update()`로 고르면 운영에서만 500이 난다(지운 거래 되돌리기가 그랬다).
    실행되는 모든 FOR UPDATE 문장을 Postgres 방언으로 컴파일해 OUTER JOIN이 섞였으면 실패시킨다 — 잠글 땐
    `select(Model.id)`로 id만 고른다."""
    if getattr(clauseelement, "_for_update_arg", None) is None:
        return
    sql = str(clauseelement.compile(dialect=postgresql.dialect()))
    if "OUTER JOIN" in sql:
        raise AssertionError(f"FOR UPDATE + OUTER JOIN은 Postgres에서 실패한다 — id만 잠그세요: {sql}")


@pytest.fixture()
def db_session():
    # SQLite has no real schema support - translate the "household" schema (used
    # against the shared Supabase Postgres) to the default schema for tests.
    # StaticPool is required (not just check_same_thread=False): FastAPI's TestClient
    # runs sync route handlers in worker threads, and SQLite's default pool for
    # ":memory:" hands each thread its own separate (table-less) connection otherwise.
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    ).execution_options(schema_translate_map={"household": None})
    # SQLite는 기본으로 FK를 강제하지 않아 없는 id가 그대로 저장된다 — Postgres에서만 500이 나던 버그가 숨는다.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    event.listen(engine, "before_execute", _guard_for_update_outer_join)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def _google_auth_test_db(monkeypatch, db_session):
    """google_auth.py opens its own SessionLocal() rather than using the request-scoped
    get_db() override (see app/services/CLAUDE.md's documented exception for it) - left
    unpatched, is_connected()/get_credentials() would hit the real DATABASE_URL (the
    production Supabase Postgres shared with growlio in local dev) on every call, instead
    of this test's isolated in-memory DB. Route it at the same engine db_session uses."""
    test_session_factory = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr("app.services.google_auth.SessionLocal", test_session_factory)
    # 스케줄러 잡(app/scheduler/jobs.py)도 같은 이유로 자체 SessionLocal()을 연다.
    monkeypatch.setattr("app.scheduler.jobs.SessionLocal", test_session_factory)
    # net_worth_service.refresh_stale_growlio_links(GET /net-worth·/dashboard/bootstrap의 백그라운드
    # 태스크)처럼 함수 안에서 `from app.database import SessionLocal`로 늦게 import하는 곳은 모듈 속성
    # 자체를 바꿔야 잡힌다 — TestClient가 백그라운드 태스크까지 실행하므로 빠지면 운영 DB에 붙는다.
    monkeypatch.setattr("app.database.SessionLocal", test_session_factory)
    # POST /internal/jobs/*의 job_lock은 세션이 아니라 엔진에 직접 advisory lock을 건다 — 빠지면 테스트가
    # 운영 Postgres에 접속하고, 실제 잡이 잠금을 쥐고 있는 동안엔 "skipped"를 받아 실패한다.
    # SQLite 엔진이면 job_lock은 잠금 없이 통과한다.
    monkeypatch.setattr("app.scheduler.job_lock.default_engine", db_session.get_bind())


@pytest.fixture()
def seeded_db(db_session):
    user = User(email="spouse1@example.com", display_name="Spouse 1")
    db_session.add(user)
    food = Category(name="식비", type="variable", color="#14b8a6", sort_order=0)
    rent = Category(name="주거비", type="fixed", color="#6366f1", sort_order=0)
    events = Category(name="경조사비", type="irregular", color="#e11d48", sort_order=0)
    salary = Category(name="급여", kind="income", type="fixed", color="#22c55e", sort_order=0)
    db_session.add_all([food, rent, events, salary])
    db_session.commit()
    db_session.refresh(user)
    db_session.refresh(food)
    db_session.refresh(rent)
    db_session.refresh(events)
    db_session.refresh(salary)
    return {"db": db_session, "user": user, "food": food, "rent": rent, "events": events, "salary": salary}


# 날짜 파라미터가 없는 엔드포인트(대시보드·보고서 등)는 라우터가 today_kst()를 읽는다 — 이 픽스처가 그 "오늘"을
# 고정해 월말·자정·월초에 결과가 바뀌는 테스트를 막는다. 서비스 함수는 이것 대신 today=/now= 인자로 고정한다.
FROZEN_TODAY = date(2026, 7, 15)


@pytest.fixture()
def frozen_today(monkeypatch) -> date:
    """로드된 app.* 모듈이 `from app.utils.dates import today_kst/now_kst`로 들고 있는 이름을 전부 FROZEN_TODAY(정오)로
    바꾼다(모듈마다 이름을 따로 들고 있어 app.utils.dates만 패치하면 안 먹는다). 모델 컬럼 default=now_kst는 함수 객체를
    이미 잡고 있어 그대로 실제 시각이다."""
    from app.utils import dates

    real_today, real_now = dates.today_kst, dates.now_kst
    frozen_now = datetime.combine(FROZEN_TODAY, time(12, 0))
    for name, module in list(sys.modules.items()):
        if not (name == "app" or name.startswith("app.")):
            continue
        if getattr(module, "today_kst", None) is real_today:
            monkeypatch.setattr(module, "today_kst", lambda: FROZEN_TODAY)
        if getattr(module, "now_kst", None) is real_now:
            monkeypatch.setattr(module, "now_kst", lambda: frozen_now)
    return FROZEN_TODAY


@pytest.fixture()
def client(seeded_db):
    """TestClient for router-level tests. Auth is bypassed via dependency override
    (seeded_db's user is treated as already-authenticated) rather than minting a real
    Supabase JWT - JWKS verification itself is covered separately in test_dependencies.py."""

    def _override_get_db():
        yield seeded_db["db"]

    def _override_get_current_user():
        return seeded_db["user"]

    def _override_get_token_payload():
        return {"sub": str(seeded_db["user"].id), "email": seeded_db["user"].email}

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    fastapi_app.dependency_overrides[get_current_user] = _override_get_current_user
    fastapi_app.dependency_overrides[get_token_payload] = _override_get_token_payload
    fastapi_app.dependency_overrides[get_bearer_token] = lambda: "test-bearer-token"
    try:
        yield TestClient(fastapi_app)
    finally:
        fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def count_selects(db_session):
    """`with count_selects() as n:` 블록 안에서 실행된 SELECT 수를 `n[0]`으로 센다 — N+1 회귀 테스트용."""
    from sqlalchemy import event  # 파일 상단 import 줄은 다른 픽스처 변경과 겹치지 않게 둔다

    engine = db_session.get_bind()

    @contextmanager
    def _count():
        counter = [0]

        def _on_execute(conn, cursor, statement, *_args):
            if statement.lstrip().upper().startswith("SELECT"):
                counter[0] += 1

        event.listen(engine, "before_cursor_execute", _on_execute)
        try:
            yield counter
        finally:
            event.remove(engine, "before_cursor_execute", _on_execute)

    return _count


# google_auth.is_connected를 이름으로 import한 모듈들 — 테스트가 Gmail 연결 여부를 고정할 때 전부 같이 바꾼다
# (모듈마다 따로 patch하던 데코레이터가 86개였다). 새 모듈이 is_connected를 import하면 여기에 추가한다.
_IS_CONNECTED_IMPORTERS = (
    "app.services.notification_service.is_connected",
    "app.services.settings_service.is_connected",
    "app.services.invite_service.is_connected",
)


def _patch_is_connected(monkeypatch, connected: bool) -> None:
    for target in _IS_CONNECTED_IMPORTERS:
        monkeypatch.setattr(target, lambda: connected)


@pytest.fixture
def gmail_connected(monkeypatch):
    """Gmail이 연결된 것으로 고정한다(실제 발송은 `gmail_service.send_email`을 따로 patch)."""
    _patch_is_connected(monkeypatch, True)


@pytest.fixture
def gmail_disconnected(monkeypatch):
    """Gmail 미연결로 고정한다 — 메일은 건너뛰고 인앱 알림만 남는 경로."""
    _patch_is_connected(monkeypatch, False)

