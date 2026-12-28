import functools
import logging
from collections.abc import Callable

from app.database import SessionLocal
from app.scheduler.due import last_daily
from app.services import (
    backup_service,
    event_reminder_service,
    goal_service,
    net_worth_service,
    notification_inbox_service,
    notification_reminder_service,
    notification_service,
    recurring_service,
    tag_service,
    transaction_trash_service,
)
from app.utils.dates import now_kst, today_kst, year_month_str

logger = logging.getLogger("scheduler")


def _job(fail_message: str) -> Callable[[Callable[..., None]], Callable[[], None]]:
    """잡 본문 공통 래퍼: 자체 DB 세션을 열고(요청 스코프가 없으므로), 실패 시 로그를 남기고
    재던진 뒤(GitHub Actions가 실패로 표시), finally에서 세션을 닫는다. 감싼 함수는 `db`
    하나를 인자로 받는다. 다단계 에러 누적(daily_threshold_safety_net)이나 진입 가드가
    복잡한 잡은 이 래퍼를 쓰지 않고 직접 구현한다."""

    def decorator(fn: Callable[..., None]) -> Callable[[], None]:
        @functools.wraps(fn)
        def wrapper() -> None:
            db = SessionLocal()
            try:
                fn(db)
            except Exception:
                logger.exception(fail_message)
                raise
            finally:
                db.close()

        return wrapper

    return decorator


@_job("고정지출 거래 생성 실패")
def daily_due_date_check(db) -> None:
    """Post transactions for any recurring expense whose due date has arrived. 먼저 보관 기간(30일)이 지난
    지운 거래 스냅샷과 어디에도 안 붙은 태그를 정리한다 — 반복거래 생성이 부분 실패(PartialFailureError)해도 정리는
    끝나 있게. 정리가 실패해도 반복거래는 만들고(그날 월세·월급이 빠지는 쪽이 훨씬 아프다), 잡은 실패로 끝낸다."""
    purge_error: Exception | None = None
    try:
        transaction_trash_service.purge_deleted(db, now=now_kst())
        tag_service.purge_unused(db, now=now_kst())
    except Exception as exc:
        db.rollback()
        logger.exception("지운 거래 스냅샷·안 쓰는 태그 정리 실패 — 반복거래 생성은 계속한다")
        purge_error = exc
    recurring_service.generate_due_transactions(db, today=today_kst())
    if purge_error is not None:
        raise purge_error


@_job("주간 요약 알림 처리 실패")
def weekly_summary_email(db) -> None:
    """`notification_service.send_weekly_summary`는 Google이 연결되어 있지 않아도 인앱
    알림함(NotificationLog)에는 항상 기록하고, 실제 이메일 발송만 내부적으로 건너뛴다."""
    notification_service.send_weekly_summary(db, today=today_kst())


@_job("월간 요약 알림 처리 실패")
def monthly_summary_email(db) -> None:
    """weekly_summary_email과 동일하게, Google 미연결이어도 인앱 알림은 항상 남는다. 1월에는 지난해 연말 결산도
    보낸다(`send_year_review` — 해마다 한 번)."""
    today = today_kst()
    notification_service.send_monthly_summary(db, today=today)
    notification_service.send_year_review(db, today=today)


def daily_threshold_safety_net() -> None:
    """Catches any budget-threshold breaches the synchronous per-transaction check missed,
    and any goal milestones missed by the synchronous per-goal-save check. 챌린지 상태
    (status/completed_at)도 함께 재평가한다 — 저장 이벤트 없이 연동 잔액만 자연히 목표액을
    넘는 경우를 잡기 위함(goal_service.sync_challenge_statuses). Google 미연결이어도 인앱
    알림함에는 항상 기록된다 (이메일만 조건부)."""
    # 시각은 잡이 읽어 단계마다 주입한다(서비스 안에서 today_kst()를 다시 읽지 않게 — app/services/CLAUDE.md "시간 결정론").
    now = now_kst()
    today = now.date()
    # 하루를 마감하는 단계는 "가장 최근에 지난 20:00"의 날짜로 돈다 — 새벽에 밀려 돌면 어제분이다.
    closed_day = last_daily(now, notification_inbox_service.PARTNER_DAILY_SPENDING_CUTOFF).date()
    db = SessionLocal()
    errors: list[str] = []
    try:
        for step_name, step in (
            ("예산 초과 체크", lambda: notification_service.check_all_categories_threshold(db, year_month=year_month_str(closed_day))),
            ("챌린지 상태 재평가", lambda: goal_service.sync_challenge_statuses(db, now=now)),
            ("목표 달성 체크", lambda: notification_service.check_all_goal_milestones(db, today=today)),
            ("지출 상한 챌린지 알림", lambda: notification_service.check_cap_challenge_alerts(db, today=today)),
            ("월말 저축 리마인더", lambda: notification_reminder_service.check_savings_pace_reminder(db, today=today)),
            ("지난달 정산 알림", lambda: notification_reminder_service.check_settlement_reminder(db, today=today)),
            ("반복 내역 미리 알림", lambda: notification_reminder_service.check_recurring_reminders(db, today=today)),
            (
                "경조사 전날 알림",
                lambda: notification_reminder_service.check_gift_event_upcoming(db, today=today, closed_day=closed_day),
            ),
            ("보험 갱신 알림", lambda: notification_reminder_service.check_insurance_renewals(db, today=today)),
            ("예적금 만기 알림", lambda: notification_reminder_service.check_savings_maturity(db, today=today)),
            ("대출 만기 알림", lambda: notification_reminder_service.check_loan_maturity(db, today=today)),
            ("통장 잔액 부족 알림", lambda: notification_reminder_service.check_low_balance(db, today=today)),
            ("연말 공제 마감 알림", lambda: notification_reminder_service.check_deduction_deadline(db, today=today)),
            ("대출 완납 알림", lambda: notification_reminder_service.check_loan_paid_off(db, today=today)),
            ("배우자 지출 하루 요약", lambda: notification_inbox_service.log_missed_partner_daily_spending(db, last_day=closed_day, now=now)),
        ):
            try:
                step()
            except Exception:
                # 실패한 단계가 세션을 오염시키면(부분 flush 등) 다음 단계가 PendingRollbackError로
                # 연쇄 실패해 원인 하나가 에러 3개로 보이므로 롤백하고 넘어간다.
                db.rollback()
                logger.exception("안전망 체크 실패: %s", step_name)
                errors.append(step_name)
    finally:
        db.close()
    if errors:
        raise RuntimeError(f"안전망 체크 일부 실패: {', '.join(errors)}")


@_job("순자산 스냅샷 기록 실패")
def monthly_net_worth_snapshot(db) -> None:
    """Records this month's net worth (accounts + savings - loans) for the growth-over-time chart."""
    net_worth_service.record_snapshot(db, today=today_kst())


@_job("일정 리마인더 발송 실패")
def event_reminder_check(db) -> None:
    """Sends reminder emails for shared events whose reminder time has arrived (트리거가 부를 때마다 실행).

    리마인더 시각을 10분 앞까지 당겨 본다 — 트리거(pg_cron `household.tick_due`)가 리마인더 10분 전부터 부르는 창과
    맞춰, 다른 잡 때문에 깨어난 틱에서도 최대 10분만 일찍 나간다. 밀린 틱(GitHub 예비 6시간 등)은 창과 무관하게 잡는다 —
    리마인더 시각이 지났어도 일정이 아직 미래면 보낸다(`_due_occurrences`). 중복 발송은 NotificationLog dedup이 막는다.
    Google 미연결이어도 돌린다 — 인앱 리마인더는 남고 메일만 건너뛴다(다른 잡과 같은 규칙)."""
    event_reminder_service.send_due_reminders(db, now=now_kst(), window_minutes=10)


@_job("주간 백업 실패")
def weekly_backup(db) -> None:
    """가구 데이터 전체를 Supabase Storage `backups/YYYY-MM-DD.json.gz`에 올리고 최근 8개만 남긴다(같은 날 재실행은
    덮어쓰기라 멱등). Storage가 설정되지 않았으면 실패로 끝난다(설정 › 자동 작업 기록에 실패로 보이게)."""
    backup_service.upload_weekly_backup(db, now=now_kst())
