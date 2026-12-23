import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import BackgroundTasks
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import ConflictError, PartialFailureError
from app.models.loan import Loan
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import (
    allowance_service,
    annual_plan_service,
    balance_forecast_service,
    budget_service,
    coaching_settings_service,
    dashboard_service,
    deduction_deadline_service,
    email_templates,
    gmail_service,
    goal_progress_service,
    goal_service,
    insurance_service,
    loan_projection_service,
    loan_service,
    month_outlook_service,
    month_pace_service,
    notification_log_service,
    notification_settings_service,
    recurring_service,
    savings_coaching_service,
    savings_maturity_service,
    savings_product_plan_service,
    settlement_service,
    transaction_report_service,
    transaction_trend_service,
    upcoming_expense_service,
    year_review_service,
)
from app.services.gmail_service import GmailSendError
from app.services.google_auth import GoogleAuthError, is_connected
from app.utils.dates import month_bounds, shift_month, today_kst, week_bounds, year_month_str
from app.utils.money import format_won

logger = logging.getLogger(__name__)

GOOGLE_REAUTH_NOTIF_TYPE = "google_reauth"
YEAR_REVIEW_NOTIF_TYPE = "year_review"


# "sent" = 발송함, "skipped" = 보낼 수 없는 상태(Google 미연결·토큰 만료·수신자 없음 — 재시도해도 같음),
# "failed" = Gmail API 오류(다음에 다시 시도할 가치가 있음).
MailResult = Literal["sent", "skipped", "failed"]


def send_email_best_effort(
    db: Session,
    subject: str,
    body: str,
    *,
    html_body: str | None = None,
    to: list[str] | None = None,
    today: date | None = None,
) -> MailResult:
    """모든 알림 메일의 단일 발송 경로. 알림 메일은 부가 채널이다 — 인앱 알림(NotificationLog)이 정본이라,
    메일 발송 실패가 호출부의 log_sent까지 막아 인앱 알림이 유실되거나 예약 잡이 500으로 끝나면 안 된다.
    그래서 예외를 던지지 않고 결과만 돌려준다. 토큰 만료는 부부가 알아야 고칠 수 있으므로 인앱 알림도
    (월 1회 — 날짜를 아는 호출부는 `today`를 넘긴다) 남긴다. `to`를 안 주면 설정된 수신자 전원
    (notification_settings_service.get_recipients)."""
    if not is_connected():
        return "skipped"
    recipients = to if to is not None else notification_settings_service.get_recipients(db)
    if not recipients:
        return "skipped"
    try:
        gmail_service.send_email(subject, body, to=recipients, html_body=html_body)
    except GoogleAuthError as exc:
        logger.warning("알림 메일 미발송 — 구글 재연결 필요: %s", subject)
        _log_google_reauth_needed(db, str(exc), today=today or today_kst())
        return "skipped"
    except GmailSendError:
        logger.warning("알림 메일 발송 실패: %s", subject, exc_info=True)
        return "failed"
    return "sent"


def queue_email_best_effort(
    db: Session,
    subject: str,
    body: str,
    *,
    background_tasks: BackgroundTasks | None,
    html_body: str | None = None,
    to: list[str] | None = None,
    today: date | None = None,
) -> None:
    """요청 처리 중에 부르는 알림 메일 — 수신자만 지금 정하고 Gmail 호출은 응답 뒤로 미룬다(BackgroundTasks).
    Gmail이 느리거나 응답하지 않아도 저장 요청이 그만큼 붙잡히지 않게. 응답 뒤에는 요청 세션이 닫히므로
    발송은 자체 세션으로 한다(`_send_email_detached`). background_tasks가 없으면(예약 잡·직접 호출) 바로 보낸다."""
    if background_tasks is None:
        send_email_best_effort(db, subject, body, html_body=html_body, to=to, today=today)
        return
    recipients = to if to is not None else notification_settings_service.get_recipients(db)
    if not recipients:
        return
    background_tasks.add_task(_send_email_detached, subject, body, html_body, recipients)


def _send_email_detached(subject: str, body: str, html_body: str | None, recipients: list[str]) -> None:
    """응답 뒤 BackgroundTasks로 도는 발송 — 자체 세션(토큰 만료 시 인앱 알림 기록용)을 열고 절대 raise하지 않는다."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        send_email_best_effort(db, subject, body, html_body=html_body, to=recipients)
    except Exception:
        db.rollback()
        logger.exception("알림 메일 백그라운드 발송 실패: %s", subject)
    finally:
        db.close()


def _log_google_reauth_needed(db: Session, message: str, *, today: date) -> None:
    period_key = year_month_str(today)
    if notification_log_service.already_sent(db, GOOGLE_REAUTH_NOTIF_TYPE, period_key):
        return
    notification_log_service.log_sent(db, GOOGLE_REAUTH_NOTIF_TYPE, period_key, detail=message)


def _savings_streak(db: Session, end: date, today: date) -> int:
    """대시보드(GET /dashboard)와 같은 계산(savings_coaching_service.savings_streak_months)을 재사용해
    주간/월간 요약 알림에도 "연속 몇 개월째 목표 페이스를 지키고 있는지"를 함께 보여준다. `end`가 속한 달이 아직
    진행 중이면(`today` 기준) 그 달은 달성했을 때만 센다."""
    goals = goal_service.list_goals(db)
    trend = transaction_trend_service.monthly_trend(db, months=6, anchor=end)
    return savings_coaching_service.savings_streak_months(
        savings_coaching_service.savings_pace_history(db, trend, goals), last_in_progress=month_bounds(end)[1] >= today
    )


def _weekly_period(today: date) -> tuple[date, date, str]:
    # 잡은 월요일 아침에 돈다 — 막 시작한 이번 주가 아니라 방금 끝난 지난주를 요약한다. dedup 키는 발송한 주의
    # 월요일이다(요약 대상인 지난주 월요일로 바꾸면 그날 옛 코드가 남긴 기록과 겹쳐 한 주가 빠진다).
    start, end = week_bounds(today - timedelta(days=7))
    return start, end, week_bounds(today)[0].isoformat()


def _weekly_mail(db: Session, today: date) -> tuple[str, str, str]:
    """주간 요약 메일의 (제목, 텍스트 본문, HTML 본문)."""
    start, end, _ = _weekly_period(today)
    snapshot = transaction_report_service.period_snapshot(db, start, end)
    totals, breakdown, owner_totals = snapshot["totals"], snapshot["breakdown"], snapshot["owner_totals"]
    streak = _savings_streak(db, end, today)
    body = email_templates.summary_text(
        "주간 가계부 요약", start, end, totals, breakdown, owner_totals=owner_totals, streak=streak
    )
    # 요약은 지난주지만 이번 달 흐름은 발송일(월요일) 기준 — 홈 "이번 달 흐름"과 같은 두 줄
    month_lines = [
        line
        for line in (
            email_templates.month_pace_line(month_pace_service.build(db, today)),
            email_templates.month_outlook_line(month_outlook_service.build(db, today)),
        )
        if line
    ]
    if month_lines:
        body += "\n\n이번 달 지금까지:\n  - " + "\n  - ".join(month_lines)
    # 막 시작한 이번 주(발송일부터 이레)에 자동으로 적힐 반복 수입·지출 — 통장에 돈을 맞춰 둘 수 있게
    week_recurring = email_templates.week_recurring_lines(
        sorted(
            (day, recurring.name, recurring.type, recurring.amount, recurring.amount_varies)
            for recurring, days in recurring_service.pending_occurrences(db, today, today + timedelta(days=6))
            for day in days
        )
    )
    if week_recurring:
        body += "\n\n" + "\n  - ".join(week_recurring)
    html = email_templates.build_weekly_summary_html(
        start,
        end,
        totals,
        breakdown,
        owner_totals=owner_totals,
        streak=streak,
        month_lines=month_lines,
        week_recurring=week_recurring,
    )
    return f"[Nestlio] 주간 요약 ({start} ~ {end})", body, html


def _monthly_mail(db: Session, today: date) -> tuple[str, str, str]:
    """월간 요약 메일의 (제목, 텍스트 본문, HTML 본문)."""
    r = dashboard_service.build_retrospective(db, today)
    start, end, period_key = r["start"], r["end"], r["year_month"]
    totals, breakdown, owner_totals, insights = r["totals"], r["breakdown"], r["owner_totals"], r["insights"]
    streak = _savings_streak(db, end, today)
    body = email_templates.summary_text(
        "월간 가계부 요약", start, end, totals, breakdown, owner_totals=owner_totals, streak=streak, insights=insights
    )
    overspent = r["overspent_categories"]
    # 지난달까지 올해 누적 — 1월 1일 메일은 지난해 한 해(12월까지)
    annual_progress = email_templates.annual_progress_line(annual_plan_service.progress_to_date(db, end))
    if annual_progress:
        body += f"\n\n{annual_progress}"
    # 요약은 지난달이지만 준비할 돈은 막 시작한 이번 달 것
    big_expenses = email_templates.big_expense_lines(today.month, upcoming_expense_service.month_items(db, today))
    if big_expenses:
        body += "\n\n" + "\n  - ".join(big_expenses)
    links = email_templates.retrospective_links(period_key, overspent, settings.app_base_url)
    settlement = settlement_service.pending_message(db, period_key)
    if settlement:
        body += f"\n\n부부 정산: {settlement}"
        links.append(("정산하기", email_templates.settlement_ledger_link(settings.app_base_url, period_key)))
    html = email_templates.build_monthly_summary_html(
        start,
        end,
        totals,
        breakdown,
        insights,
        owner_totals=owner_totals,
        streak=streak,
        plan_summary=r["plan_summary"],
        overspent=overspent,
        links=links,
        settlement=settlement,
        annual_progress=annual_progress,
        big_expenses=big_expenses,
    )
    return f"[Nestlio] {period_key} 월간 요약", body, html


def send_weekly_summary(db: Session, today: date | None = None) -> bool:
    today = today or today_kst()
    _, _, period_key = _weekly_period(today)
    return _send_summary(db, "email_weekly", period_key, _weekly_mail, today)


def send_monthly_summary(db: Session, today: date | None = None) -> bool:
    today = today or today_kst()
    _, _, period_key = dashboard_service.retrospective_period(today)
    return _send_summary(db, "email_monthly", period_key, _monthly_mail, today)


def send_year_review(db: Session, today: date | None = None) -> bool:
    """1월(월간 요약 잡)에 지난해 연말 부부 결산 — 해마다 한 번(키 = 그해). 켜고 끄기는 월간 요약(`email_monthly`)을
    따른다. 기록이 없는 해는 보내지 않는다. 메일은 best-effort, 알림함 기록은 항상 남긴다."""
    today = today or today_kst()
    if today.month != 1 or not notification_settings_service.is_enabled(db, "email_monthly"):
        return False
    year = today.year - 1
    if notification_log_service.already_sent(db, YEAR_REVIEW_NOTIF_TYPE, str(year)):
        return False
    review = year_review_service.build(db, year, today=today)
    if review["months_with_records"] == 0:
        return False
    link = email_templates.year_review_link(settings.app_base_url, year)
    # 1월인데 올해 연간계획이 비어 있으면 결산에서 새해 계획으로 이어 준다
    plan_link = (
        email_templates.annual_plan_link(settings.app_base_url, today.year)
        if annual_plan_service.plan_year_to_start(db, today) == today.year
        else None
    )
    subject, body, html = email_templates.year_review_message(review, link, plan_link)
    send_email_best_effort(db, subject, body, html_body=html, today=today)
    notification_log_service.log_sent(db, YEAR_REVIEW_NOTIF_TYPE, str(year), detail=body[:500])
    return True


def _send_summary(
    db: Session, setting_key: str, period_key: str, build: Callable[[Session, date], tuple[str, str, str]], today: date
) -> bool:
    """정기 요약 발송 — 켜짐·중복 여부를 먼저 본다(회고 집계(코칭 인사이트 포함)는 매일 도는 예약 잡에서 대부분
    버려진다). 메일은 best-effort, 인앱 기록(log_sent)은 항상 남긴다."""
    if not notification_settings_service.is_enabled(db, setting_key):
        return False
    if notification_log_service.already_sent(db, setting_key, period_key):
        return False
    subject, body, html = build(db, today)
    send_email_best_effort(db, subject, body, html_body=html, today=today)
    notification_log_service.log_sent(db, setting_key, period_key, detail=body[:500])
    return True


def _send_threshold_alert(
    db: Session, row: dict, year_month: str, background_tasks: BackgroundTasks | None = None
) -> bool:
    """Send an alert for this already-computed budget_vs_actual row if it just crossed the
    warn/critical threshold, deduped so each status level fires at most once per category per month."""
    category_id = row["category_id"]
    if row["status"] not in ("warn", "critical") or row["budget"] <= 0:
        return False
    if not notification_settings_service.is_enabled(db, "threshold_alert"):
        return False
    period_key = f"{year_month}:{row['status']}"
    if notification_log_service.already_sent(db, "threshold_alert", period_key, related_id=category_id):
        return False
    subject, body = email_templates.threshold_alert_message(row)
    queue_email_best_effort(db, subject, body, background_tasks=background_tasks)
    notification_log_service.log_sent(db, "threshold_alert", period_key, related_id=category_id, detail=body[:200])
    return True


def check_and_alert_budget_threshold(
    db: Session,
    category_id: int,
    year_month: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> bool:
    """Send an alert if this category just crossed the warn/critical budget threshold this month.

    거래 저장 직후 라우터가 호출하는 부가 작업이라, 실패하면 세션을 롤백한 뒤 다시 던진다 —
    라우터는 예외를 로그만 남기고 같은 세션으로 응답을 만들기 때문에 오염된 세션이 남으면
    이미 저장된 거래까지 500으로 응답된다."""
    try:
        year_month = year_month or year_month_str(today_kst())
        warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
        rows = budget_service.budget_vs_actual(db, year_month, warn_pct, critical_pct, with_suggested=False)
        row = next((r for r in rows if r["category_id"] == category_id), None)
        if row is None:
            return False
        return _send_threshold_alert(db, row, year_month, background_tasks)
    except Exception:
        db.rollback()
        raise


def _celebrate_goal_milestone(
    db: Session, goal, today: date | None = None, current_amount: Decimal | None = None
) -> bool:
    """Send a celebration email the first time this goal's progress crosses a milestone,
    deduped per goal per milestone so re-saving the same goal doesn't re-send. If progress
    jumped past multiple milestones at once, only the highest is sent. Milestone-crossing +
    dedup bookkeeping lives in notification_log_service. 일반 목표(kind="goal")는 25/50/75/100% 각각
    축하하고, 챌린지(kind="challenge")는 옛 Challenge 모델과 동일하게 100% 한 번만 축하한다.
    current_amount는 일괄 확인(check_all_goal_milestones)이 미리 계산해 넘기는 값이다."""
    today = today or today_kst()
    if goal is None or not goal.required_amount:
        return False
    is_challenge = goal.kind == "challenge"
    if goal.archived_at is not None:
        return False  # 보관한 목표는 더 축하하지 않는다
    if current_amount is None:
        current_amount = goal_progress_service.compute_current_amount(db, goal)
    # 달성 기록은 알림 켜짐과 무관하게 남긴다(목표 화면의 "달성" 배너·보관 흐름이 이 값을 본다).
    if goal_service.record_achievement(goal, current_amount, today):
        db.commit()
    progress_pct = goal_progress_service.compute_progress_pct(current_amount, goal.required_amount)
    milestone = notification_log_service.highest_crossed_milestone(
        progress_pct, milestones=(100,) if is_challenge else notification_log_service.MILESTONES
    )
    if milestone is None:
        return False
    notif_type = "challenge_success" if is_challenge else "goal_milestone"
    related_type = "challenge" if is_challenge else "goal"
    if not notification_settings_service.is_enabled(db, notif_type):
        return False
    if notification_log_service.milestone_already_logged(db, notif_type, goal.id, milestone):
        return False
    subject, body = email_templates.goal_milestone_message(goal, milestone, current_amount, today)
    send_email_best_effort(db, subject, body, today=today)
    notification_log_service.log_milestone(db, notif_type, related_type, goal.id, milestone, body)
    return True


def check_and_celebrate_goal_milestone(db: Session, goal_id: int, today: date | None = None) -> bool:
    """목표 저장 직후 라우터가 호출한다. 실패 시 롤백 후 다시 던지는 이유는
    check_and_alert_budget_threshold와 같다."""
    try:
        return _celebrate_goal_milestone(db, goal_service.get_goal(db, goal_id), today)
    except Exception:
        db.rollback()
        raise


def check_all_goal_milestones(db: Session, today: date | None = None) -> int:
    goals = goal_service.list_goals(db)
    # 진행금액은 한 번에 계산한다(goal_progress_service.current_amounts) — 목표마다 조회하면 N+1이 된다.
    amounts = goal_progress_service.current_amounts(db, goals)
    sent = failed = 0
    for goal in goals:
        try:
            if _celebrate_goal_milestone(db, goal, today, current_amount=amounts[goal.id]):
                sent += 1
        except Exception:
            # 한 목표의 실패가 세션을 오염시켜 이후 log_sent 커밋이 연쇄 실패하지 않도록 롤백.
            db.rollback()
            failed += 1
            logger.exception("goal_milestone_alert_failed goal_id=%s", goal.id)
    if failed:
        raise PartialFailureError("목표 달성 알림", failed, sent)
    return sent


def check_all_categories_threshold(db: Session, year_month: str | None = None) -> int:
    year_month = year_month or year_month_str(today_kst())
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    rows = budget_service.budget_vs_actual(db, year_month, warn_pct, critical_pct)
    sent = failed = 0
    for row in rows:
        try:
            if _send_threshold_alert(db, row, year_month):
                sent += 1
        except Exception:
            db.rollback()
            failed += 1
            logger.exception("threshold_alert_failed category_id=%s", row["category_id"])
    if failed:
        raise PartialFailureError("예산 초과 알림", failed, sent)
    return sent


SAVINGS_REMINDER_DAYS_BEFORE_MONTH_END = 3


def check_savings_pace_reminder(db: Session, today: date | None = None) -> bool:
    """월말 3일 전부터, 이번 달 저축·투자 계획(savings_product_plan_service)을 아직 다 채우지 못했으면 "N원 남았어요"를
    한 번(월 1회, dedup) 알린다 — 연속 달성(streak)이 끊기기 전에 부부가 함께 채울 수 있게. 계획이 없거나 이미
    채웠으면 보내지 않는다. 이메일은 Google 연결 시에만, 인앱 알림은 항상 남는다."""
    today = today or today_kst()
    _, month_end = month_bounds(today)
    if (month_end - today).days >= SAVINGS_REMINDER_DAYS_BEFORE_MONTH_END:
        return False
    if not notification_settings_service.is_enabled(db, "savings_pace_reminder"):
        return False
    year_month = year_month_str(today)
    if notification_log_service.already_sent(db, "savings_pace_reminder", year_month):
        return False
    planned, deposits = savings_product_plan_service.plan_totals_for_month(db, year_month)
    remaining = planned - deposits
    if planned <= 0 or remaining <= 0:
        return False
    streak = _savings_streak(db, today, today)
    subject, body = email_templates.savings_pace_reminder_message(planned, remaining, streak)
    send_email_best_effort(db, subject, body, today=today)
    notification_log_service.log_sent(db, "savings_pace_reminder", year_month, detail=body)
    return True


# 1일 아침 월간 요약 메일이 지난달 정산을 이미 알린다 — 사흘 안에 정산하지 않았으면 한 번 더 알린다.
SETTLEMENT_REMINDER_DAY = 3


def check_settlement_reminder(db: Session, today: date | None = None) -> bool:
    """지난달 부부 정산이 남았으면(정산 기록이 없거나 그 뒤 차액) 매달 3일부터 한 번(지난달 키로 dedup) 알린다.
    메일은 Google 연결 시에만, 인앱 알림은 항상 남는다. 두 사람이 아니거나 보낼 돈이 없으면 보내지 않는다."""
    today = today or today_kst()
    if today.day < SETTLEMENT_REMINDER_DAY:
        return False
    if not notification_settings_service.is_enabled(db, "settlement_reminder"):
        return False
    year_month = year_month_str(shift_month(today, -1))
    if notification_log_service.already_sent(db, "settlement_reminder", year_month):
        return False
    message = settlement_service.pending_message(db, year_month)
    if message is None:
        return False
    link = email_templates.settlement_ledger_link(settings.app_base_url, year_month)
    subject, body = email_templates.settlement_reminder_message(message, link)
    send_email_best_effort(db, subject, body, today=today)
    notification_log_service.log_sent(db, "settlement_reminder", year_month, detail=message)
    return True


def _notify_each_once(
    db: Session,
    notif_type: str,
    label: str,
    related_type: str,
    items: list[tuple[int, str, tuple[str, str, str]]],
    today: date,
    email: bool = True,
) -> int:
    """(대상 id, 기간 키, (제목, 메일 본문, 알림함 문구))마다 한 번 알린다 — 메일은 Google 연결 시에만(`email=False`면
    보내지 않는다), 인앱 알림은 항상.
    하나가 실패해도 나머지를 보내고 끝에 PartialFailureError. 중간에 롤백하면 ORM 행이 만료되므로 값만 받는다."""
    sent = failed = 0
    for related_id, period_key, (subject, body, detail) in items:
        try:
            if notification_log_service.already_sent(db, notif_type, period_key, related_id):
                continue
            if email:
                send_email_best_effort(db, subject, body, today=today)
            notification_log_service.log_sent(db, notif_type, period_key, related_id, related_type, detail)
            sent += 1
        except Exception:
            db.rollback()
            failed += 1
            logger.exception("%s_alert_failed related_id=%s", notif_type, related_id)
    if failed:
        raise PartialFailureError(label, failed, sent)
    return sent


def check_insurance_renewals(db: Session, today: date | None = None) -> int:
    """갱신일이 `settings.insurance_renewal_alert_days`일 안으로 들어온 갱신형 계약을 계약마다 한 번 알린다. 키가
    갱신일이라 다음 해 날짜로 고치면 그때 다시 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "insurance_renewal"):
        return 0
    link = email_templates.insurance_review_link(settings.app_base_url)
    items = []
    for policy in insurance_service.list_policies(db):
        if not policy.is_renewable or policy.next_renewal_date is None:
            continue
        days_left = (policy.next_renewal_date - today).days
        if 0 <= days_left <= settings.insurance_renewal_alert_days:
            message = email_templates.insurance_renewal_message(
                policy.name, policy.next_renewal_date, days_left, policy.policy_type == "auto", link
            )
            items.append((policy.id, policy.next_renewal_date.isoformat(), message))
    return _notify_each_once(db, "insurance_renewal", "보험 갱신 알림", "insurance_policy", items, today)


# 반복 내역의 "며칠 전에 알릴까"(reminder_days_before)는 이만큼까지만 본다 — 입력 칸에 상한이 없어 큰 값이면 몇 달 전에
# 알리게 된다.
RECURRING_REMINDER_MAX_DAYS = 31


def check_recurring_reminders(db: Session, today: date | None = None) -> int:
    """반복 내역이 실제로 적힐 날(주말·공휴일이면 옮긴 날)의 `reminder_days_before`일 전부터 회차마다 한 번 알림함에
    알린다(0이면 안 알림). 메일은 보내지 않는다 — 주간 요약 메일이 이번 주 예정 반복 내역을 이미 싣는다. 미리 적거나
    건너뛴 회차는 빠진다(`pending_occurrences`). 키가 적힐 날이라 알림함이 그날 가계부로 잇는다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "recurring_reminder"):
        return 0
    items = []
    start, end = today + timedelta(days=1), today + timedelta(days=RECURRING_REMINDER_MAX_DAYS)
    for recurring, days in recurring_service.pending_occurrences(db, start, end):
        lead = min(recurring.reminder_days_before or 0, RECURRING_REMINDER_MAX_DAYS)
        for day in days:
            days_left = (day - today).days
            if 1 <= days_left <= lead:
                message = email_templates.recurring_reminder_message(
                    recurring.name,
                    recurring.type,
                    recurring.amount,
                    recurring.amount_varies,
                    day,
                    days_left,
                    recurring.account.name if recurring.account is not None and recurring.card_id is None else None,
                    paid_by_card=recurring.card_id is not None,
                )
                items.append((recurring.id, day.isoformat(), message))
    return _notify_each_once(db, "recurring_reminder", "반복 내역 미리 알림", "recurring_expense", items, today, email=False)


# 잡이 며칠 밀려도 만기 당일 알림은 이 기간까지 보낸다. 더 오래된 만기(처음부터 지난 날짜로 넣은 것)는 화면 안내로 충분하다.
MATURITY_CATCH_UP_DAYS = 7


def check_savings_maturity(db: Session, today: date | None = None) -> int:
    """예적금 만기를 `settings.savings_maturity_alert_days`일 전과 만기일에 한 번씩 알린다. 키가 만기일 + 단계라 다시
    맡기고 만기일을 새로 넣으면 그 만기도 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "savings_maturity"):
        return 0
    link = email_templates.savings_section_link(settings.app_base_url)
    items = []
    for row in savings_maturity_service.list_maturities(db, today):
        days_left = row["days_left"]
        if not -MATURITY_CATCH_UP_DAYS <= days_left <= settings.savings_maturity_alert_days:
            continue
        stage = "soon" if days_left > 0 else "due"
        total = row["estimate"].total_after_tax if row["estimate"] else None
        message = email_templates.savings_maturity_message(row["name"], row["maturity_date"], days_left, total, link)
        items.append((row["product_id"], f"{row['maturity_date'].isoformat()}:{stage}", message))
    return _notify_each_once(db, "savings_maturity", "예적금 만기 알림", "savings_product", items, today)


def check_loan_maturity(db: Session, today: date | None = None) -> int:
    """만기에 원금을 한꺼번에 갚거나 연장해야 하는 대출을 `settings.loan_maturity_alert_months`달 전부터 한 번, 한 달
    전부터 또 한 번 알린다. 키가 만기 달 + 단계라 연장해서 대출기간을 고치면 새 만기도 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "loan_maturity"):
        return 0
    link = email_templates.loans_section_link(settings.app_base_url)
    items = []
    for loan in loan_service.list_loans(db):
        months_left = loan_projection_service.remaining_months(loan, today)
        if months_left is None or not loan_projection_service.has_lump_at_maturity(loan):
            continue
        if not 0 <= months_left <= settings.loan_maturity_alert_months:
            continue
        maturity_month = shift_month(today, months_left)
        stage = "soon" if months_left > 1 else "near"
        message = email_templates.loan_maturity_message(loan.name, maturity_month, months_left, loan.balance, link)
        items.append((loan.id, f"{year_month_str(maturity_month)}:{stage}", message))
    return _notify_each_once(db, "loan_maturity", "대출 만기 알림", "loan", items, today)


def check_low_balance(db: Session, today: date | None = None) -> int:
    """일주일 안에 모자라게 될 통장(홈 "통장 잔액"과 같은 계산)을 통장마다 한 번 알린다. 키는 모자라게 되는 날이고, 알린 날이
    지나기 전에는 그 통장을 다시 알리지 않는다 — 잔액이 바뀔 때마다 예상 날짜가 움직여 매일 울리지 않게."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "low_balance"):
        return 0
    rows = balance_forecast_service.build(db, today)
    if not rows:
        return 0
    already = notification_log_service.ids_with_key_from(db, "low_balance", today.isoformat())
    link = email_templates.accounts_section_link(settings.app_base_url)
    items = [
        (row["account_id"], row["short_on"].isoformat(), email_templates.low_balance_message(row, link))
        for row in rows
        if row["account_id"] not in already
    ]
    return _notify_each_once(db, "low_balance", "통장 잔액 부족 알림", "account", items, today)


def check_loan_paid_off(db: Session, today: date | None = None) -> int:
    """잔액이 0이 된 대출에 켜진 상환 반복거래가 남아 있으면 한 번 알린다 — 그대로 두면 갚지 않는 돈이 계속 지출로
    적힌다. 대출을 이미 비활성화했어도 알린다(반복거래는 따로 남는다). 키가 마지막 상환 날짜라 잔액을 고쳐 다시 갚아 나가다 또 0이 되면 그때도 알린다. 설정 토글은 없다(고쳐야
    할 기록이라 `app_error`처럼 항상)."""
    today = today or today_kst()
    link = email_templates.recurring_manage_link(settings.app_base_url)
    names: dict[tuple[int, str], list[str]] = defaultdict(list)
    for recurring in (
        db.query(RecurringExpense)
        .join(Loan, RecurringExpense.loan_id == Loan.id)
        .filter(RecurringExpense.is_active.is_(True), Loan.balance <= 0)
        .order_by(RecurringExpense.id)
    ):
        names[(recurring.loan_id, recurring.loan.name)].append(recurring.name)
    items = []
    for (loan_id, loan_name), recurring_names in names.items():
        last_paid = (
            db.query(func.max(Transaction.transaction_date))
            .filter(Transaction.loan_id == loan_id, Transaction.loan_principal > 0)
            .scalar()
        )
        if last_paid is None:  # 상환이 아니라 처음부터 0원으로 적은 대출
            continue
        message = email_templates.loan_paid_off_message(loan_name, recurring_names, link)
        items.append((loan_id, last_paid.isoformat(), message))
    return _notify_each_once(db, "loan_paid_off", "대출 완납 알림", "loan", items, today)


DEDUCTION_DEADLINE_LAST_CALL_DAY = 26  # 이날부터는 "곧 마감"으로 한 번 더


def check_deduction_deadline(db: Session, today: date | None = None) -> bool:
    """12월에 연금저축·IRP·청약저축 공제 한도가 남았으면 알린다 — 12월 1일부터 한 번, 26일부터 한 번 더(그 사이 다 채웠으면
    보내지 않는다). 키가 해 + 단계라 해마다 다시 알린다. 메일은 Google 연결 시에만, 인앱 알림은 항상 남는다."""
    today = today or today_kst()
    if today.month != 12 or not notification_settings_service.is_enabled(db, "deduction_deadline"):
        return False
    period_key = f"{today.year}:{'last' if today.day >= DEDUCTION_DEADLINE_LAST_CALL_DAY else 'soon'}"
    if notification_log_service.already_sent(db, "deduction_deadline", period_key):
        return False
    pension, subscription = deduction_deadline_service.remaining(db, today)
    if not pension and not subscription:
        return False
    link = email_templates.deduction_review_link(settings.app_base_url)
    subject, body, detail = email_templates.deduction_deadline_message(31 - today.day, pension, subscription, link)
    send_email_best_effort(db, subject, body, today=today)
    notification_log_service.log_sent(db, "deduction_deadline", period_key, detail=detail)
    return True


ALLOWANCE_ALERT_NOTIF_TYPE = "allowance_alert"


def check_allowance_alert(db: Session, owner_user_id, year_month: str) -> bool:
    """그 사람의 그 달 용돈이 경고/위험 기준을 넘었으면 알림함에 한 번 남긴다(단계마다 월 1회, 메일 없음 — 용돈은
    개인 몫이라 메일까지 보낼 일이 아니다). 켜고 끄기는 예산 경보(`threshold_alert`) 토글을 같이 쓴다."""
    if owner_user_id is None or not notification_settings_service.is_enabled(db, "threshold_alert"):
        return False
    row = next((r for r in allowance_service.month_status(db, year_month) if r["user_id"] == owner_user_id), None)
    if row is None or row["status"] not in ("warn", "critical"):
        return False
    # String(20) 안: "YYYY-MM:w:<id 앞 8자>"
    period_key = f"{year_month}:{row['status'][0]}:{owner_user_id.hex[:8]}"
    if notification_log_service.already_sent(db, ALLOWANCE_ALERT_NOTIF_TYPE, period_key):
        return False
    detail = (
        f"{row['display_name']}님 {int(year_month[5:])}월 용돈 {row['pct']:.0f}% 사용 "
        f"({format_won(row['spent'])} / {format_won(row['allowance'])})"
    )
    notification_log_service.log_sent(db, ALLOWANCE_ALERT_NOTIF_TYPE, period_key, related_type="user", detail=detail)
    return True


def alert_budget_after_transaction_save(db: Session, tx, background_tasks: BackgroundTasks | None = None) -> None:
    """지출 거래 저장 직후 그 카테고리 예산 임계치 알림 — 실패해도 거래는 이미 저장됐으니 로그만 남긴다
    (check_and_alert_budget_threshold가 실패 시 롤백까지 하므로 호출자는 같은 세션으로 응답을 만들 수 있다).
    과거 날짜 지출이면 그 달 예산을 본다(이번 달 기준이면 엉뚱한 달을 검사한다). 메일은 응답 뒤에 보낸다."""
    if tx.type != "expense" or tx.amount < 0:  # 환불은 지출을 줄인다 — 이미 넘은 예산을 환불했다고 다시 알리지 않는다
        return
    try:
        check_and_alert_budget_threshold(
            db, tx.category_id, year_month_str(tx.transaction_date), background_tasks=background_tasks
        )
    except Exception:
        logger.exception("예산 초과 알림 발송 실패 (거래는 정상 저장됨)")
    try:
        check_allowance_alert(db, tx.owner_user_id, year_month_str(tx.transaction_date))
    except Exception:
        db.rollback()  # 같은 세션으로 응답을 직렬화하므로 오염된 세션을 남기지 않는다
        logger.exception("용돈 알림 기록 실패 (거래는 정상 저장됨)")


def celebrate_goal_milestone_best_effort(db: Session, goal_id: int, today: date | None = None) -> None:
    """목표 생성·수정·월별 실적 입력 직후 호출 — 축하 알림 실패가 목표 저장 응답을 막지 않게 로그만 남긴다."""
    try:
        check_and_celebrate_goal_milestone(db, goal_id, today)
    except Exception:
        logger.exception("목표 달성 축하 알림 처리 실패 (목표는 정상 저장됨)")


_TEST_SUMMARY = {
    "weekly": ("email_weekly", "주간", _weekly_mail),
    "monthly": ("email_monthly", "월간", _monthly_mail),
}


def send_test_summary(db: Session, kind: Literal["weekly", "monthly"], today: date | None = None) -> dict:
    """설정 화면의 테스트 발송 버튼. "Google 연동이 실제로 동작하는지" 확인하는 QA용이라, 일반 알림
    파이프라인과 달리 미연동/꺼짐/수신자 없음은 ConflictError(409)로 알리고, Gmail 실패·토큰 만료도 흡수하지 않고
    올린다(전역 핸들러가 502/409로 변환). 정규 발송 기록(log_sent)을 남기지 않는다 — 남기면 그 주·그 달의 예약
    발송이 dedup에 막힌다."""
    setting_key, label, build = _TEST_SUMMARY[kind]
    if not is_connected():
        raise ConflictError("Google 계정이 연결되어 있지 않습니다.")
    if not notification_settings_service.is_enabled(db, setting_key):
        raise ConflictError(f"{label} 요약 알림이 꺼져 있습니다. 설정에서 켜주세요.")
    recipients = notification_settings_service.get_recipients(db)
    if not recipients:
        raise ConflictError("알림 메일을 받을 사람이 없습니다. 설정에서 수신자를 확인해주세요.")
    subject, body, html = build(db, today or today_kst())
    gmail_service.send_email(subject, body, to=recipients, html_body=html)
    return {"sent": True, "message": f"{label} 요약 이메일을 발송했습니다."}
