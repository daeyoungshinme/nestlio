import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings
from app.utils import query_stats
from app.utils.request_context import request_id_var

access_logger = logging.getLogger("app.access")
REQUEST_ID_HEADER = "X-Request-ID"
# 받은 값을 그대로 로그·헤더에 쓰므로 모양을 좁힌다(줄바꿈·긴 값으로 로그를 오염시키지 않게)
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
# 접근 로그를 남기지 않는 경로 — 헬스 체크(Render가 수시로 부름)와 해시 파일명 정적 자산
_QUIET_PATH_PREFIXES = ("/healthz", "/assets/")

# 정적 프론트(render.yaml `nestlio-web`의 headers)에도 같은 값을 적는다 — tests/test_dev_tooling.py가 대조한다.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self' https://*.supabase.co wss://*.supabase.co; "
        "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    ),
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    # 쓰지 않는 브라우저 기능은 끈다(사진 업로드는 파일 선택이라 camera 권한이 필요 없다)
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    # 로그인은 비밀번호(팝업 OAuth 없음)라 다른 오리진 창과 window를 공유할 이유가 없다
    "Cross-Origin-Opener-Policy": "same-origin",
}
ASSET_CACHE_CONTROL = "public, max-age=31536000, immutable"


async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/assets/") and response.status_code == 200:
        # Vite 빌드 산출물은 콘텐츠 해시 파일명이라 장기 캐시가 안전하다. 404는 캐시하지 않는다.
        response.headers["Cache-Control"] = ASSET_CACHE_CONTROL
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    return response


async def request_context(request: Request, call_next):
    """요청 ID를 정하고(받은 `X-Request-ID`가 안전하면 그대로) 응답 헤더로 돌려주며 접근 로그 한 줄을 남긴다.

    ID는 `request.state`(scope 공유 — 바깥 예외 핸들러도 읽는다)와 로그용 contextvar에 함께 둔다. 처리 안 된
    예외는 여기서 잡지 않는다 — 전역 핸들러(`app/exception_handlers.py`)가 기록한다."""
    incoming = request.headers.get(REQUEST_ID_HEADER)
    request_id = incoming if incoming and _REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex[:16]
    request.state.request_id = request_id
    request_id_var.set(request_id)
    stats = query_stats.start()
    started = time.perf_counter()
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    # 응답을 만들기까지의 DB 왕복(BackgroundTasks는 응답 뒤라 빠진다) — 브라우저 개발자 도구 Timing 탭에 보인다
    response.headers["Server-Timing"] = stats.server_timing()
    if not request.url.path.startswith(_QUIET_PATH_PREFIXES):
        route = request.scope.get("route")
        access_logger.info(
            "method=%s path=%s status=%s ms=%d queries=%d db_ms=%d",
            request.method,
            getattr(route, "path", None) or request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            stats.count,
            stats.seconds * 1000,
        )
    return response


def register_middleware(app: FastAPI) -> None:
    # Starlette `add_middleware`는 맨 앞에 끼워 넣으므로 **나중에 등록한 것이 가장 바깥**이다. GZip을 먼저 등록해
    # 가장 안쪽에 두면 앱 응답 바디를 압축하고, 바깥의 CORS·보안 헤더 미들웨어는 압축된 응답에 헤더만 붙인다.
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(add_security_headers)
    # 가장 바깥 — 안쪽 미들웨어 처리 시간까지 접근 로그에 들어간다
    app.middleware("http")(request_context)
