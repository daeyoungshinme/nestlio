"""요청 하나를 가리키는 ID — 접근 로그·앱 로그·오류 기록(`error_event_service`)을 같은 값으로 묶는다.

미들웨어(`app/middleware.py`의 `request_context`)가 요청마다 정한다. uvicorn은 요청마다 새 태스크를 만들므로
되돌리지(reset) 않아도 다음 요청으로 새지 않는다."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
