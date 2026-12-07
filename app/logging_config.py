"""앱 로그 설정 — `app/main.py`가 부팅 때 한 번 부른다.

설정이 없으면 root가 WARNING이라 `logger.info`가 전부 버려지고, 경고도 형식 없이 stderr로만 나간다. 한 줄
`key=value` 형식에 요청 ID(`rid`)를 붙여 Render 로그에서 한 요청의 줄을 모아 볼 수 있게 한다. uvicorn 자체
로거(`uvicorn`, `uvicorn.access`)는 uvicorn 설정이 따로 맡는다 — 여기선 건드리지 않는다."""

import logging
import logging.config

from app.utils.request_context import request_id_var

LOG_FORMAT = "%(asctime)s level=%(levelname)s logger=%(name)s rid=%(request_id)s %(message)s"
# 요청마다 INFO를 남기는 라이브러리 — 외부 URL(Supabase·growlio)까지 찍혀 로그만 키운다.
QUIET_LOGGERS = ("httpx", "httpcore", "urllib3", "googleapiclient", "google_auth_httplib2")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


def configure_logging(level: str) -> None:
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": RequestIdFilter}},
            "formatters": {"kv": {"format": LOG_FORMAT}},
            "handlers": {
                "stderr": {"class": "logging.StreamHandler", "formatter": "kv", "filters": ["request_id"]},
            },
            "root": {"level": level.upper(), "handlers": ["stderr"]},
            "loggers": {name: {"level": "WARNING"} for name in QUIET_LOGGERS},
        }
    )
