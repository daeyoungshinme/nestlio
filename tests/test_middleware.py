"""app/middleware.py — 보안 헤더·GZip/CORS 등록 순서. 실제 앱 대신 작은 앱에 같은 미들웨어를 등록해 본다."""

import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from app.config import settings
from app.middleware import register_middleware


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.get("/api/v1/ping")
    def ping():
        return {"ok": True}

    @app.get("/api/v1/big")
    def big():
        return PlainTextResponse("x" * 2000)

    register_middleware(app)
    return TestClient(app)


def test_security_headers_on_every_response(client):
    headers = client.get("/api/v1/ping").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert headers["Strict-Transport-Security"].startswith("max-age=")


def test_security_headers_include_clickjacking_and_object_csp(client):
    csp = client.get("/api/v1/ping").headers["Content-Security-Policy"]
    for directive in ("frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'"):
        assert directive in csp


def test_gzip_compresses_large_bodies(client):
    response = client.get("/api/v1/big", headers={"Accept-Encoding": "gzip"})
    assert response.headers["Content-Encoding"] == "gzip"
    # 압축 뒤에도 보안 헤더는 붙어 있다(GZip이 가장 안쪽).
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_cors_preflight_allows_configured_origin(client):
    origin = settings.cors_origins[0]
    response = client.options(
        "/api/v1/ping", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )
    assert response.headers["access-control-allow-origin"] == origin


def test_request_id_is_generated_or_passed_through(client):
    from app.middleware import REQUEST_ID_HEADER

    generated = client.get("/api/v1/ping").headers[REQUEST_ID_HEADER]
    assert len(generated) == 16
    assert client.get("/api/v1/ping", headers={REQUEST_ID_HEADER: "rid.1-a_b"}).headers[REQUEST_ID_HEADER] == "rid.1-a_b"
    # 로그·헤더에 그대로 쓰므로 모양이 이상하면 새로 만든다
    replaced = client.get("/api/v1/ping", headers={REQUEST_ID_HEADER: "x" * 65}).headers[REQUEST_ID_HEADER]
    assert replaced != "x" * 65 and len(replaced) == 16


def test_access_log_uses_route_template_and_skips_health(caplog):
    app = FastAPI()

    @app.get("/api/v1/things/{thing_id}")
    def thing(thing_id: int):
        return {"id": thing_id}

    @app.get("/healthz")
    def health():
        return {"ok": True}

    register_middleware(app)
    client = TestClient(app)
    with caplog.at_level("INFO", logger="app.access"):
        client.get("/api/v1/things/42")
        client.get("/healthz")

    messages = [r.getMessage() for r in caplog.records if r.name == "app.access"]
    assert len(messages) == 1
    assert messages[0].startswith("method=GET path=/api/v1/things/{thing_id} status=200 ms=")


def test_server_timing_counts_queries_of_this_request_only():
    """sync 라우트는 스레드풀에서 돈다 — 그래도 그 요청의 쿼리만 세어 `Server-Timing`에 싣는다."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import StaticPool

    from app.utils import query_stats

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    app = FastAPI()

    @app.get("/api/v1/two")
    def two():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            conn.execute(text("SELECT 2"))
        return {"ok": True}

    register_middleware(app)
    client = TestClient(app)

    with engine.connect() as conn:  # 요청 밖 쿼리는 세지 않는다
        conn.execute(text("SELECT 0"))
    assert query_stats.current() is None
    for _ in range(2):  # 요청마다 새로 센다
        timing = client.get("/api/v1/two").headers["Server-Timing"]
        assert timing.startswith("db;dur=") and timing.endswith('desc="2 queries"')
