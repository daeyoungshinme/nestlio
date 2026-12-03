import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.config import settings
from app.scheduler import runner
from app.schemas.internal import JobRunOut, TickOut

router = APIRouter(prefix="/internal/jobs", tags=["internal"])


def _verify_secret(x_internal_job_secret: str | None = Header(default=None)) -> None:
    configured = settings.internal_job_secret
    if not configured or not x_internal_job_secret or not hmac.compare_digest(
        x_internal_job_secret, configured
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid job secret")


def _raise_if_failed(results: list[runner.JobResult]) -> None:
    """예외 클래스명만 detail에 싣는다 — 트리거 로그만으로 원인 갈래를 알 수 있게. 메시지 본문은 싣지 않는다
    (시크릿 보호 엔드포인트지만 내부 상세가 로그에 남는 것을 피함)."""
    failed = [f"job '{r.job}' failed: {type(r.error).__name__}" for r in results if r.status == "failed"]
    if failed:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="; ".join(failed))


# "/{job_name}"보다 먼저 선언해야 "tick"이 잡 이름으로 잡히지 않는다.
@router.post("/tick", dependencies=[Depends(_verify_secret)], response_model=TickOut)
def tick():
    """트리거가 부르는 유일한 주소 — 예정 시각이 지났는데 아직 성공하지 않은 작업을 모두 돌린다(app/scheduler/due.py)."""
    results = runner.run_due()
    _raise_if_failed(results)
    return {"results": results}


@router.post("/{job_name}", dependencies=[Depends(_verify_secret)], response_model=JobRunOut)
def run_job(job_name: str):
    """잡 하나를 예정 시각과 무관하게 바로 돌린다(수동 실행·동작 확인용)."""
    if job_name not in runner.JOB_REGISTRY:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown job")
    # 겹친 호출은 200 skipped — 먼저 돌던 실행이 일을 끝내므로 워크플로를 실패로 만들지 않는다.
    result = runner.run(job_name)
    _raise_if_failed([result])
    return result
