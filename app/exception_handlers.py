from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from app.errors import DomainError
from app.middleware import REQUEST_ID_HEADER
from app.services import error_event_service
from app.utils.dates import now_kst
from app.validation_messages import translate_errors

INTERNAL_ERROR_DETAIL = "서버 오류가 났어요. 잠시 뒤 다시 시도해 주세요."


def register_exception_handlers(app: FastAPI) -> None:
    """도메인 예외(app/errors.py) → HTTP 응답 매핑을 앱 전역에서 한 번만 처리한다. 하위 클래스도 MRO로 이
    핸들러에 걸린다.

    FastAPI의 기본 HTTPException 핸들러와 같은 응답 형식({"detail": ...})을 직접 반환한다 - exception_handler
    안에서 HTTPException을 raise하면 그 핸들러 밖으로 예외가 그대로 전파되어 500으로 떨어지므로 쓰지 않는다.
    """

    @app.exception_handler(DomainError)
    def _domain_error(request: Request, exc: DomainError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    @app.exception_handler(RequestValidationError)
    def _validation_error(request: Request, exc: RequestValidationError):
        """422 — FastAPI 기본과 같은 형식({"detail": [{type, loc, msg, ...}]})에 msg만 한국어로(화면이 그대로 띄운다)."""
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(translate_errors(exc.errors()))})

    @app.exception_handler(Exception)
    def _unhandled_error(request: Request, exc: Exception):
        """처리 안 된 예외(500) — 오류 기록을 남기고, 그날 처음 본 오류면 응답 뒤 메일을 보낸다.

        Starlette는 이 핸들러를 가장 바깥(ServerErrorMiddleware)에서 부르고 응답 뒤 예외를 다시 올려 uvicorn이
        트레이스백을 남긴다. 그래서 안쪽 미들웨어가 붙이는 요청 ID·보안 헤더가 없으니 요청 ID는 여기서 붙인다."""
        route = request.scope.get("route")
        source = f"{request.method} {getattr(route, 'path', None) or request.url.path}"
        request_id = getattr(request.state, "request_id", None)
        notice = error_event_service.record(source, exc, now=now_kst(), request_id=request_id)
        return JSONResponse(
            status_code=500,
            content={"detail": INTERNAL_ERROR_DETAIL},
            headers={REQUEST_ID_HEADER: request_id} if request_id else None,
            background=BackgroundTask(error_event_service.send_notice_best_effort, notice) if notice else None,
        )
