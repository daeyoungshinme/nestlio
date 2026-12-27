"""날짜가 다가오면 알리는 것들 — 월말 저축·지난달 정산·반복 내역·경조사 전날·보험 갱신·예적금 만기·대출 만기·통장 잔액 부족·대출 완납·
연말 공제 마감. 매일 20시 안전망 잡(`daily_threshold_safety_net`)이 부른다.

메일은 `notification_service.send_email_best_effort`로만 보낸다(이 모듈 → notification_service 단방향). 대상마다 한 번씩
알리는 새 알림은 `_notify_each_once`에 얹는다."""

import logging
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import PartialFailureError
from app.models.loan import Loan
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import (
    balance_forecast_service,
    deduction_deadline_service,
    email_messages,
    gift_ledger_service,
    insurance_service,
    loan_projection_service,
    loan_service,
    notification_log_service,
    notification_service,
    notification_settings_service,
    recurring_service,
    savings_maturity_service,
    savings_product_plan_service,
    settlement_service,
)
from app.utils.dates import month_bounds, shift_month, today_kst, year_month_str

logger = logging.getLogger(__name__)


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
    streak = notification_service.savings_streak(db, today, today)
    subject, body = email_messages.savings_pace_reminder_message(planned, remaining, streak)
    notification_service.send_email_best_effort(db, subject, body, today=today)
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
    link = email_messages.settlement_ledger_link(settings.app_base_url, year_month)
    subject, body = email_messages.settlement_reminder_message(message, link)
    notification_service.send_email_best_effort(db, subject, body, today=today)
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
                notification_service.send_email_best_effort(db, subject, body, today=today)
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
    link = email_messages.insurance_review_link(settings.app_base_url)
    items = []
    for policy in insurance_service.list_policies(db):
        if not policy.is_renewable or policy.next_renewal_date is None:
            continue
        days_left = (policy.next_renewal_date - today).days
        if 0 <= days_left <= settings.insurance_renewal_alert_days:
            message = email_messages.insurance_renewal_message(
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
                message = email_messages.recurring_reminder_message(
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


def check_gift_event_upcoming(db: Session, today: date | None = None, closed_day: date | None = None) -> int:
    """`closed_day`(20시 안전망이 마감하는 날 — 없으면 오늘) 다음 날의 경조사 일정을 일정마다 한 번 알림함에 알린다.
    그 사람에게 지난번 받은 돈(없으면 낸 돈)을 함께 적는다. 메일은 보내지 않는다. 같은 사람에게 낸 돈을 이미 장부에
    적었으면 빠진다. 잡이 자정을 넘겨 밀려 돌면 행사가 오늘이 되므로 문구도 "오늘"로 바꾼다. 키가 행사 날짜라 일정 날짜를
    옮기면 새 날 전날에 다시 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "gift_event_upcoming"):
        return 0
    day = (closed_day or today) + timedelta(days=1)
    items = [
        (
            row["event_id"],
            day.isoformat(),
            email_messages.gift_event_upcoming_message(
                row["person_name"],
                gift_ledger_service.EVENT_KIND_OCCASION.get(row["event_kind"], "경조사"),
                (day - today).days,
                row["last_received_amount"],
                row["last_given_amount"],
            ),
        )
        for row in gift_ledger_service.upcoming_events(db, day)
    ]
    return _notify_each_once(db, "gift_event_upcoming", "경조사 전날 알림", "event", items, today, email=False)


# 잡이 며칠 밀려도 만기 당일 알림은 이 기간까지 보낸다. 더 오래된 만기(처음부터 지난 날짜로 넣은 것)는 화면 안내로 충분하다.
MATURITY_CATCH_UP_DAYS = 7


def check_savings_maturity(db: Session, today: date | None = None) -> int:
    """예적금 만기를 `settings.savings_maturity_alert_days`일 전과 만기일에 한 번씩 알린다. 키가 만기일 + 단계라 다시
    맡기고 만기일을 새로 넣으면 그 만기도 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "savings_maturity"):
        return 0
    link = email_messages.savings_section_link(settings.app_base_url)
    items = []
    for row in savings_maturity_service.list_maturities(db, today):
        days_left = row["days_left"]
        if not -MATURITY_CATCH_UP_DAYS <= days_left <= settings.savings_maturity_alert_days:
            continue
        stage = "soon" if days_left > 0 else "due"
        total = row["estimate"].total_after_tax if row["estimate"] else None
        message = email_messages.savings_maturity_message(row["name"], row["maturity_date"], days_left, total, link)
        items.append((row["product_id"], f"{row['maturity_date'].isoformat()}:{stage}", message))
    return _notify_each_once(db, "savings_maturity", "예적금 만기 알림", "savings_product", items, today)


def check_loan_maturity(db: Session, today: date | None = None) -> int:
    """만기에 원금을 한꺼번에 갚거나 연장해야 하는 대출을 `settings.loan_maturity_alert_months`달 전부터 한 번, 한 달
    전부터 또 한 번 알린다. 키가 만기 달 + 단계라 연장해서 대출기간을 고치면 새 만기도 알린다."""
    today = today or today_kst()
    if not notification_settings_service.is_enabled(db, "loan_maturity"):
        return 0
    link = email_messages.loans_section_link(settings.app_base_url)
    items = []
    for loan in loan_service.list_loans(db):
        months_left = loan_projection_service.remaining_months(loan, today)
        if months_left is None or not loan_projection_service.has_lump_at_maturity(loan):
            continue
        if not 0 <= months_left <= settings.loan_maturity_alert_months:
            continue
        maturity_month = shift_month(today, months_left)
        stage = "soon" if months_left > 1 else "near"
        message = email_messages.loan_maturity_message(loan.name, maturity_month, months_left, loan.balance, link)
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
    link = email_messages.accounts_section_link(settings.app_base_url)
    items = [
        (row["account_id"], row["short_on"].isoformat(), email_messages.low_balance_message(row, link))
        for row in rows
        if row["account_id"] not in already
    ]
    return _notify_each_once(db, "low_balance", "통장 잔액 부족 알림", "account", items, today)


def check_loan_paid_off(db: Session, today: date | None = None) -> int:
    """잔액이 0이 된 대출에 켜진 상환 반복거래가 남아 있으면 한 번 알린다 — 그대로 두면 갚지 않는 돈이 계속 지출로
    적힌다. 대출을 이미 비활성화했어도 알린다(반복거래는 따로 남는다). 키가 마지막 상환 날짜라 잔액을 고쳐 다시 갚아 나가다 또 0이 되면 그때도 알린다. 설정 토글은 없다(고쳐야
    할 기록이라 `app_error`처럼 항상)."""
    today = today or today_kst()
    link = email_messages.recurring_manage_link(settings.app_base_url)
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
        message = email_messages.loan_paid_off_message(loan_name, recurring_names, link)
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
    link = email_messages.deduction_review_link(settings.app_base_url)
    subject, body, detail = email_messages.deduction_deadline_message(31 - today.day, pension, subscription, link)
    notification_service.send_email_best_effort(db, subject, body, today=today)
    notification_log_service.log_sent(db, "deduction_deadline", period_key, detail=detail)
    return True
