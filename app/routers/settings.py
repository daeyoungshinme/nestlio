from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.settings import (
    AllowanceOut,
    AllowancesIn,
    CoachingThresholdsIn,
    InsuranceTargetsIn,
    JobStatusOut,
    NotificationPrefsIn,
    NotifyEmailsIn,
    SettingsOut,
    TestEmailResultOut,
)
from app.services import (
    allowance_service,
    backup_service,
    coaching_settings_service,
    couple_photo_service,
    insurance_target_service,
    job_run_service,
    notification_service,
    notification_settings_service,
    settings_service,
    user_service,
)
from app.utils.dates import now_kst, today_kst

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return settings_service.build_settings_out(db, current_user.id)


@router.get("/export")
def export_household_data(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """가구 데이터 전체(JSON) 내려받기 — 토큰·전송 큐는 빠진다(backup_service.EXCLUDED_TABLES)."""
    now = now_kst()
    return Response(
        content=backup_service.export_json_bytes(db, now=now),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="nestlio-backup-{now:%Y%m%d}.json"'},
    )


@router.get("/jobs", response_model=list[JobStatusOut])
def list_job_status(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """예약 작업별 마지막 시작·성공·실패 시각(등록 순)."""
    from app.routers.internal_jobs import JOB_REGISTRY  # 잡 목록의 정본 — 라우터 모듈 간 순환을 피해 지연 import

    return job_run_service.list_runs(db, list(JOB_REGISTRY))


@router.put("/notify-emails", response_model=SettingsOut)
def set_notify_emails(
    payload: NotifyEmailsIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification_settings_service.set_recipients(db, payload.emails, current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


@router.put("/coaching-thresholds", response_model=SettingsOut)
def set_coaching_thresholds(
    payload: CoachingThresholdsIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    coaching_settings_service.set_thresholds(db, payload.model_dump(), current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


@router.put("/insurance-targets", response_model=SettingsOut)
def set_insurance_targets(
    payload: InsuranceTargetsIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    insurance_target_service.set_targets(db, payload.model_dump(), current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


def _allowances_out(db: Session) -> list[dict]:
    names = {u.id: u.display_name for u in user_service.list_users(db)}
    return [
        {"user_id": user_id, "display_name": names[user_id], "amount": amount}
        for user_id, amount in sorted(allowance_service.get_allowances(db).items(), key=lambda kv: names[kv[0]])
    ]


@router.get("/allowances", response_model=list[AllowanceOut])
def get_allowances(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """부부 각자의 월 용돈액(가구 공유 설정)."""
    return _allowances_out(db)


@router.put("/allowances", response_model=list[AllowanceOut])
def set_allowances(
    payload: AllowancesIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    allowance_service.set_allowances(db, {item.user_id: item.amount for item in payload.items}, current_user.id)
    return _allowances_out(db)


@router.put("/notification-prefs", response_model=SettingsOut)
def set_notification_prefs(
    payload: NotificationPrefsIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification_settings_service.set_prefs(db, payload.model_dump(), current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


@router.post("/couple-photo", response_model=SettingsOut)
def upload_couple_photo(
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    # async def가 아니라 def — 스토리지 업로드(httpx 동기, 최대 30초)와 DB 조회가 블로킹이라
    # 이벤트 루프에서 돌면 단일 프로세스(Render) 전체 요청이 그동안 멈춘다. def는 스레드풀에서 돈다.
    # 상한+1바이트까지만 읽는다 — 크기 초과 판정은 save_photo가 그대로 한다(전체를 메모리에 올리지 않음).
    raw = file.file.read(settings.max_upload_bytes + 1)
    couple_photo_service.save_photo(db, raw, file.content_type, current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


@router.delete("/couple-photo", response_model=SettingsOut)
def delete_couple_photo(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    couple_photo_service.delete_photo(db, current_user.id)
    return settings_service.build_settings_out(db, current_user.id)


@router.post("/test-weekly-email", response_model=TestEmailResultOut)
def test_weekly(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return notification_service.send_test_summary(db, "weekly", today=today_kst())


@router.post("/test-monthly-email", response_model=TestEmailResultOut)
def test_monthly(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return notification_service.send_test_summary(db, "monthly", today=today_kst())
