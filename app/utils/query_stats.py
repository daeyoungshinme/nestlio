"""요청 하나가 DB에 보낸 쿼리 수·시간 — 응답 헤더 `Server-Timing`과 접근 로그에 싣는다(홈처럼 쿼리가 많은 화면의 회귀를
배포 전에 보려고, `tests/test_query_budget.py`가 상한을 고정한다).

미들웨어(`app/middleware.py`의 `request_context`)가 요청마다 `start()`로 빈 `QueryStats`를 contextvar에 넣는다. sync
라우터는 스레드풀에서 돌고 거기서 contextvar에 **새 값을 넣으면** 미들웨어로 돌아오지 않으므로, 값은 바꾸지 않고 같은
객체를 고친다(스레드풀·BackgroundTasks는 컨텍스트를 복사해 같은 객체를 본다). 요청 밖(예약 잡·스크립트)에서는
contextvar가 비어 세지 않는다."""

import time
from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import event
from sqlalchemy.engine import Engine


@dataclass
class QueryStats:
    count: int = 0
    seconds: float = 0.0

    def server_timing(self) -> str:
        return f'db;dur={self.seconds * 1000:.1f};desc="{self.count} queries"'


_current: ContextVar[QueryStats | None] = ContextVar("query_stats", default=None)
_STARTED_KEY = "query_stats_started"


def start() -> QueryStats:
    stats = QueryStats()
    _current.set(stats)
    return stats


def current() -> QueryStats | None:
    return _current.get()


@event.listens_for(Engine, "before_cursor_execute")
def _before(conn, cursor, statement, parameters, context, executemany):
    if _current.get() is not None:
        conn.info.setdefault(_STARTED_KEY, []).append(time.perf_counter())


@event.listens_for(Engine, "after_cursor_execute")
def _after(conn, cursor, statement, parameters, context, executemany):
    stats = _current.get()
    started = conn.info.get(_STARTED_KEY)
    if stats is None or not started:
        return
    stats.count += 1
    stats.seconds += time.perf_counter() - started.pop()
