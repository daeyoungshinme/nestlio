from typing import Literal

from pydantic import BaseModel, ConfigDict


class JobRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job: str
    # skipped: 같은 잡의 이전 실행이 아직 도는 중이거나(app/scheduler/job_lock.py) 방금 끝나 건너뜀
    status: Literal["ok", "skipped"]


class TickOut(BaseModel):
    # 이번에 밀려 있던 작업만(없으면 일정 리마인더 하나)
    results: list[JobRunOut]
