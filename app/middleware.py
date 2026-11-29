from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings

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
