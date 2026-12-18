from datetime import date, datetime
from decimal import Decimal
from functools import partial
from unittest.mock import patch

import pytest

from app.errors import PartialFailureError
from app.models.insurance_policy import InsurancePolicy
from app.models.notification_log import NotificationLog
from app.services import (
    account_service,
    annual_plan_service,
    cashflow_plan_service,
    goal_service,
    notification_inbox_service,
    notification_log_service,
    notification_service,
    notification_settings_service,
    recurring_service,
    settlement_service,
    transaction_service,
)
from app.services.gmail_service import GmailSendError
from app.services.google_auth import GoogleAuthError
from tests.factories import make_challenge, make_transaction, make_user

# 마일스톤 축하 문구에 날짜가 들어간다 — 실제 시계를 읽지 않게 고정한다.
_TODAY = date(2026, 7, 15)


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_on_monday_covers_the_week_that_just_ended(mock_send, seeded_db, gmail_connected):
    """잡은 월요일 아침에 돈다 — 막 시작한 이번 주를 집계하면 메일이 빈다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "111000", date(2026, 7, 19))  # 지지난주 일요일
    make_transaction(db, user, food, "300000", date(2026, 7, 20))  # 지난주 월요일
    make_transaction(db, user, food, "50000", date(2026, 7, 26))  # 지난주 일요일
    make_transaction(db, user, food, "7000", date(2026, 7, 27))  # 발송일(월요일)

    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 27)) is True

    subject, body = mock_send.call_args.args[:2]
    assert "2026-07-20 ~ 2026-07-26" in subject
    assert "350,000" in body


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_adds_this_month_so_far(mock_send, seeded_db, gmail_connected):
    """요약은 지난주지만 "이번 달 지금까지"는 발송일 기준 — 지난달 같은 날까지와 견준 생활비, 앞으로 쓸 수 있는 돈."""
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    make_transaction(db, user, food, "100000", date(2026, 7, 10))
    make_transaction(db, user, food, "180000", date(2026, 8, 5))
    make_transaction(db, user, salary, "3000000", date(2026, 8, 1), type_="income")

    assert notification_service.send_weekly_summary(db, today=date(2026, 8, 10)) is True

    body, html = mock_send.call_args.args[1], mock_send.call_args.kwargs["html_body"]
    assert "지난달 10일까지보다 생활비를 80,000원 더 썼어요 (식비 +80,000원)" in body
    assert "이번 달 앞으로 쓸 수 있는 돈 2,820,000원" in body
    assert "이번 달 지금까지" in html


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_lists_recurring_due_this_week(mock_send, seeded_db, gmail_connected):
    """월요일 메일에 그 주(월~일) 자동으로 적힐 반복 수입·지출 — 이미 미리 적은 회차·다음 주 회차는 빠진다."""
    db, user, rent, salary = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["salary"]

    def recurring(name, category, amount, start, **kw):
        return recurring_service.create_recurring(db, name, category.id, Decimal(amount), "monthly", start, user.id, **kw)

    recurring("월세", rent, "800000", date(2026, 8, 12))
    recurring("월급", salary, "3000000", date(2026, 8, 14), type_="income")
    recurring("통신비", rent, "55000", date(2026, 8, 17))  # 다음 주 월요일
    recurring("관리비", rent, "230000", date(2026, 8, 15), amount_varies=True)
    early = recurring("보험료", rent, "120000", date(2026, 8, 13))
    recurring_service.record_early(
        db, early.id, date(2026, 8, 13), user_id=user.id, amount=Decimal("120000"),
        transaction_date=date(2026, 8, 10), today=date(2026, 8, 10),
    )

    assert notification_service.send_weekly_summary(db, today=date(2026, 8, 10)) is True

    body, html = mock_send.call_args.args[1], mock_send.call_args.kwargs["html_body"]
    # 관리비는 금액이 매번 달라 예상 금액 — 그 항목과 나갈 돈 합계에 표시한다
    assert "이번 주 예정된 고정 수입·지출: 나갈 돈 약 1,030,000원 · 들어올 돈 3,000,000원" in body
    assert "8/12(수) 월세 -800,000원" in body and "8/14(금) 월급 +3,000,000원" in body
    assert "8/15(토) 관리비 -230,000원(예상)" in body
    assert "통신비" not in body and "보험료" not in body
    assert "8/12(수) 월세" in html


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_skips_month_lines_without_a_comparison(mock_send, seeded_db, gmail_connected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "50000", date(2026, 7, 28))

    assert notification_service.send_weekly_summary(db, today=date(2026, 8, 3)) is True

    assert "이번 달 지금까지" not in mock_send.call_args.args[1]


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_dedup_key_stays_the_sending_weeks_monday(mock_send, seeded_db, gmail_connected):
    """키가 지난주 월요일이면 배포 직전 주에 옛 코드가 남긴 같은 키에 막혀 첫 주 메일이 빠진다."""
    db = seeded_db["db"]
    notification_log_service.log_sent(db, "email_weekly", "2026-07-20")  # 옛 코드가 7/20 월요일에 남긴 기록

    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 27)) is True
    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 29)) is False  # 같은 주 재실행
    assert notification_service.send_weekly_summary(db, today=date(2026, 8, 3)) is True  # 다음 주


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_sent_once_per_week(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    anchor = date(2026, 7, 29)

    first = notification_service.send_weekly_summary(db, today=anchor)
    second = notification_service.send_weekly_summary(db, today=anchor)  # same week, should skip

    assert first is True
    assert second is False
    assert mock_send.call_count == 1


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_sends_to_resolved_recipients(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = _second_user(db)

    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))

    assert mock_send.call_args.kwargs["to"] == [user.email, spouse.email]


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_logs_even_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]

    sent = notification_service.send_weekly_summary(db, today=date(2026, 7, 29))

    assert sent is True
    mock_send.assert_not_called()
    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["notif_type"] == "email_weekly"


@patch(
    "app.services.notification_service.gmail_service.send_email",
    side_effect=GoogleAuthError("구글 연동이 만료됐어요."),
)
def test_summaries_survive_expired_google_token_and_flag_reauth_once(mock_send, seeded_db, gmail_connected):
    """운영 장애 회귀: 리프레시 토큰이 만료되면 send_email이 GoogleAuthError를 던져 예약 잡이 500으로
    끝나고 인앱 알림(log_sent)까지 유실됐다. 메일은 best-effort, 인앱 알림은 항상 남아야 한다."""
    db, user = seeded_db["db"], seeded_db["user"]

    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 29)) is True
    assert notification_service.send_monthly_summary(db, today=date(2026, 7, 31)) is True

    types = [n["notif_type"] for n in notification_inbox_service.list_notifications(db, user.id)]
    assert sorted(types) == ["email_monthly", "email_weekly", notification_service.GOOGLE_REAUTH_NOTIF_TYPE]
    assert mock_send.call_count == 2


@patch("app.services.notification_service.gmail_service.send_email", side_effect=GoogleAuthError("만료"))
def test_reauth_notice_is_monthly_by_the_injected_date(mock_send, seeded_db, gmail_connected):
    """재연결 알림은 달마다 한 번 — 달은 실제 시계가 아니라 넘긴 날짜로 정한다."""
    db = seeded_db["db"]
    for day in (date(2026, 7, 29), date(2026, 7, 30), date(2026, 8, 3)):
        notification_service.send_email_best_effort(db, "제목", "본문", today=day)

    logs = db.query(NotificationLog).filter(
        NotificationLog.notif_type == notification_service.GOOGLE_REAUTH_NOTIF_TYPE
    )
    assert sorted(log.year_month for log in logs) == ["2026-07", "2026-08"]


@patch(
    "app.services.notification_service.gmail_service.send_email",
    side_effect=GmailSendError("Gmail 발송에 실패했습니다 (HTTP 503)."),
)
def test_weekly_summary_logs_in_app_when_gmail_api_fails(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]

    assert notification_service.send_weekly_summary(db, today=date(2026, 7, 29)) is True

    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["notif_type"] == "email_weekly"  # 일시 장애는 재연결 알림 대상이 아니다


@patch("app.services.notification_service.gmail_service.send_email")
def test_monthly_summary_sent_once_per_month(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    anchor = date(2026, 8, 3)  # summarizes July

    first = notification_service.send_monthly_summary(db, today=anchor)
    second = notification_service.send_monthly_summary(db, today=date(2026, 8, 20))  # still July's summary period

    assert first is True
    assert second is False
    assert mock_send.call_count == 1


@patch("app.services.notification_service.gmail_service.send_email")
def test_threshold_alert_fires_once_per_status_per_month(mock_send, seeded_db, gmail_connected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.services import transaction_service

    ym = "2026-07"
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, ym, user.id, category_id=food.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("95000"), transaction_date=date(2026, 7, 10))

    sent_first = notification_service.check_and_alert_budget_threshold(db, food.id, ym)
    sent_again = notification_service.check_and_alert_budget_threshold(db, food.id, ym)

    assert sent_first is True
    assert sent_again is False  # still 'warn' status - already alerted
    assert mock_send.call_count == 1

    # crossing into 'critical' should fire a *new* alert (different status = different dedupe key)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 15))
    sent_critical = notification_service.check_and_alert_budget_threshold(db, food.id, ym)

    assert sent_critical is True
    assert mock_send.call_count == 2


@patch("app.services.notification_service.gmail_service.send_email")
def test_threshold_alert_logs_even_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.services import transaction_service

    ym = "2026-07"
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, ym, user.id, category_id=food.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("95000"), transaction_date=date(2026, 7, 10))

    sent = notification_service.check_and_alert_budget_threshold(db, food.id, ym)

    assert sent is True
    mock_send.assert_not_called()
    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["notif_type"] == "threshold_alert"


@patch("app.services.notification_service.gmail_service.send_email")
def test_threshold_alert_uses_household_thresholds(mock_send, seeded_db, gmail_disconnected):
    """알림은 계획 화면과 같은 가구 임계값으로 판정한다 — env 기본값(90%)을 쓰면 화면은 "정상"인데
    "주의" 메일이 오거나 그 반대가 된다."""
    from app.services import coaching_settings_service, transaction_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = "2026-07"
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("100000"), 0, ym, user.id, category_id=food.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("95000"), transaction_date=date(2026, 7, 10))
    coaching_settings_service.set_thresholds(db, {"budget_warn_pct": 97.0}, user.id)

    assert notification_service.check_and_alert_budget_threshold(db, food.id, ym) is False
    assert notification_service.check_all_categories_threshold(db, ym) == 0

    coaching_settings_service.set_thresholds(db, {"budget_warn_pct": 80.0}, user.id)
    assert notification_service.check_and_alert_budget_threshold(db, food.id, ym) is True


@patch("app.services.notification_service.gmail_service.send_email")
def test_goal_milestone_fires_once_per_milestone(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("250000"))  # 25%

    sent_first = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)
    sent_again = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)  # still 25% - already celebrated

    assert sent_first is True
    assert sent_again is False
    assert mock_send.call_count == 1

    # progress advances past 50% - a *new* celebration fires (different milestone = different dedupe key)
    goal_service.update_goal(db, goal.id, 1, "내집마련", 40, Decimal("1000000"), Decimal("100000"), Decimal("600000"))
    sent_next = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)

    assert sent_next is True
    assert mock_send.call_count == 2


@patch("app.services.notification_service.gmail_service.send_email")
def test_goal_milestone_skips_when_no_milestone_reached(mock_send, seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("100000"))  # 10%

    sent = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)

    assert sent is False
    mock_send.assert_not_called()


@patch("app.services.notification_service.gmail_service.send_email")
def test_goal_milestone_jumping_past_multiple_milestones_sends_only_highest(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("1000000"))  # 100%

    sent = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)

    assert sent is True
    assert mock_send.call_count == 1
    assert "100%" in mock_send.call_args.args[0]


@patch("app.services.notification_service.gmail_service.send_email")
def test_goal_milestone_logs_even_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("250000"))  # 25%

    sent = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)

    assert sent is True
    mock_send.assert_not_called()
    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["notif_type"] == "goal_milestone"


def test_check_all_goal_milestones_counts_only_newly_celebrated(seeded_db):
    db = seeded_db["db"]
    goal_service.create_goal(db, priority=1, name="목표1", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("300000"))  # 30%
    goal_service.create_goal(db, priority=2, name="목표2", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("0"))  # 0%

    with patch("app.services.notification_service.gmail_service.send_email"):
        sent = notification_service.check_all_goal_milestones(db, today=_TODAY)
        sent_again = notification_service.check_all_goal_milestones(db, today=_TODAY)

    assert sent == 1
    assert sent_again == 0


@patch("app.services.notification_service.gmail_service.send_email")
def test_goal_milestone_skipped_when_pref_disabled(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_settings_service.set_prefs(db, {"goal_milestone": False}, user.id)
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("1000000"))

    sent = notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)

    assert sent is False
    mock_send.assert_not_called()


@patch("app.services.notification_service.gmail_service.send_email")
def test_weekly_summary_skipped_when_pref_disabled(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_settings_service.set_prefs(db, {"email_weekly": False}, user.id)

    sent = notification_service.send_weekly_summary(db, today=date(2026, 7, 29))

    assert sent is False
    mock_send.assert_not_called()


@patch("app.services.notification_service.gmail_service.send_email")
def test_threshold_alert_skips_categories_without_budget(mock_send, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.services import transaction_service

    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("999999"), transaction_date=date(2026, 7, 10))

    sent = notification_service.check_and_alert_budget_threshold(db, food.id, "2026-07")

    assert sent is False
    mock_send.assert_not_called()


@patch("app.services.notification_service.gmail_service.send_email")
def test_challenge_success_celebration_fires_once(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, current=Decimal("300000"))  # 100%, already succeeded on create

    sent_first = notification_service.check_and_celebrate_goal_milestone(db, challenge.id, today=_TODAY)
    sent_again = notification_service.check_and_celebrate_goal_milestone(db, challenge.id, today=_TODAY)

    assert sent_first is True
    assert sent_again is False
    assert mock_send.call_count == 1
    assert "외식비 줄이기" in mock_send.call_args.args[0]


@patch("app.services.notification_service.gmail_service.send_email")
def test_challenge_success_logs_even_when_google_not_connected(mock_send, seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, current=Decimal("300000"))

    sent = notification_service.check_and_celebrate_goal_milestone(db, challenge.id, today=_TODAY)

    assert sent is True
    mock_send.assert_not_called()
    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["notif_type"] == "challenge_success"


@patch("app.services.notification_service.gmail_service.send_email")
def test_challenge_success_celebration_skips_while_active(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, current=Decimal("150000"))  # 50%, still active

    sent = notification_service.check_and_celebrate_goal_milestone(db, challenge.id, today=_TODAY)

    assert sent is False
    mock_send.assert_not_called()


def test_savings_streak_counts_consecutive_months_meeting_goal_pace(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.services import transaction_service

    goal_service.create_goal(db, priority=1, name="비상금", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"))
    # 최근 2개월(6/7월)은 저축액(400,000)이 목표(100,000)를 넘지만, 그 이전 달(5월)은 못 미친다.
    for month, income, expense in [(5, 200000, 190000), (6, 500000, 100000), (7, 500000, 100000)]:
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal(income), transaction_date=date(2026, month, 1)
        )
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal(expense), transaction_date=date(2026, month, 15)
        )

    streak = notification_service._savings_streak(db, date(2026, 7, 31), date(2026, 8, 3))

    assert streak == 2


def test_savings_streak_skips_month_in_progress_until_it_meets_the_plan(seeded_db):
    """달 초 납입 전에는 이번 달이 미달이라 연속 기록이 0으로 보였다 — 진행 중인 달은 달성했을 때만 센다."""
    db, user, _food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.services import transaction_service

    goal_service.create_goal(db, priority=1, name="비상금", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"))
    for month in (5, 6):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("500000"), transaction_date=date(2026, month, 1)
        )
    # 7월은 아직 아무것도 없음(수입−지출 0 < 목표 100,000)

    assert notification_service._savings_streak(db, date(2026, 7, 3), date(2026, 7, 3)) == 2
    assert notification_service._savings_streak(db, date(2026, 7, 31), date(2026, 8, 3)) == 0  # 끝난 달이면 끊긴다


_second_user = partial(make_user)


@patch("app.services.notification_service.gmail_service.send_email")
def test_list_notifications_reflects_read_state_independently_per_user(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = _second_user(db)
    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))

    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["is_read"] is False
    assert notification_inbox_service.unread_count(db, user.id) == 1

    notification_inbox_service.mark_read(db, user.id, log["id"], now=datetime(2026, 7, 29, 12, 0))

    [log_after] = notification_inbox_service.list_notifications(db, user.id)
    assert log_after["is_read"] is True
    assert notification_inbox_service.unread_count(db, user.id) == 0

    # the other spouse's read state is unaffected
    [spouse_view] = notification_inbox_service.list_notifications(db, spouse.id)
    assert spouse_view["is_read"] is False
    assert notification_inbox_service.unread_count(db, spouse.id) == 1


@patch("app.services.notification_service.gmail_service.send_email")
def test_mark_read_is_idempotent(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))
    [log] = notification_inbox_service.list_notifications(db, user.id)

    notification_inbox_service.mark_read(db, user.id, log["id"])
    notification_inbox_service.mark_read(db, user.id, log["id"])  # should not raise / double-insert

    assert notification_inbox_service.unread_count(db, user.id) == 0


def test_mark_read_unknown_id_raises(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(notification_inbox_service.NotificationNotFoundError):
        notification_inbox_service.mark_read(db, user.id, 999999)


@patch("app.services.notification_service.gmail_service.send_email")
def test_mark_all_read(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))
    notification_service.send_monthly_summary(db, today=date(2026, 8, 3))

    marked = notification_inbox_service.mark_all_read(db, user.id)
    marked_again = notification_inbox_service.mark_all_read(db, user.id)

    assert marked == 2
    assert marked_again == 0
    assert notification_inbox_service.unread_count(db, user.id) == 0


@patch("app.services.notification_service.gmail_service.send_email")
def test_add_reaction_and_list_notifications_includes_it(mock_send, seeded_db, gmail_connected):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = _second_user(db)
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("250000"))  # 25%
    notification_service.check_and_celebrate_goal_milestone(db, goal.id, today=_TODAY)
    [log] = notification_inbox_service.list_notifications(db, user.id)
    assert log["reactions"] == []

    notification_inbox_service.add_reaction(db, spouse.id, log["id"], "🎉", "축하해요!")

    [log_after] = notification_inbox_service.list_notifications(db, user.id)
    assert len(log_after["reactions"]) == 1
    reaction = log_after["reactions"][0]
    assert reaction["emoji"] == "🎉"
    assert reaction["message"] == "축하해요!"
    assert reaction["display_name"] == "Spouse 2"


@patch("app.services.notification_service.gmail_service.send_email")
def test_add_reaction_overwrites_previous_reaction_from_same_user(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))
    [log] = notification_inbox_service.list_notifications(db, user.id)

    notification_inbox_service.add_reaction(db, user.id, log["id"], "🎉")
    notification_inbox_service.add_reaction(db, user.id, log["id"], "👏")

    [log_after] = notification_inbox_service.list_notifications(db, user.id)
    assert len(log_after["reactions"]) == 1
    assert log_after["reactions"][0]["emoji"] == "👏"


@patch("app.services.notification_service.gmail_service.send_email")
def test_add_reaction_rejects_unknown_emoji(mock_send, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    notification_service.send_weekly_summary(db, today=date(2026, 7, 29))
    [log] = notification_inbox_service.list_notifications(db, user.id)

    with pytest.raises(notification_inbox_service.InvalidReactionError):
        notification_inbox_service.add_reaction(db, user.id, log["id"], "😈")


def test_add_reaction_unknown_notification_raises(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(notification_inbox_service.NotificationNotFoundError):
        notification_inbox_service.add_reaction(db, user.id, 999999, "🎉")


def test_check_and_alert_budget_threshold_rolls_back_and_reraises_on_failure(seeded_db):
    """라우터는 이 예외를 로그만 남기고 같은 세션으로 응답을 만들므로, 서비스가 먼저 롤백해야 한다."""
    db, food = seeded_db["db"], seeded_db["food"]
    with (
        patch("app.services.notification_service.budget_service.budget_vs_actual", side_effect=RuntimeError("boom")),
        patch.object(db, "rollback") as rollback,
        pytest.raises(RuntimeError),
    ):
        notification_service.check_and_alert_budget_threshold(db, food.id, "2026-07")
    rollback.assert_called_once()


def test_check_and_celebrate_goal_milestone_rolls_back_and_reraises_on_failure(seeded_db):
    db = seeded_db["db"]
    with (
        patch("app.services.notification_service.goal_service.get_goal", side_effect=RuntimeError("boom")),
        patch.object(db, "rollback") as rollback,
        pytest.raises(RuntimeError),
    ):
        notification_service.check_and_celebrate_goal_milestone(db, 1, today=_TODAY)
    rollback.assert_called_once()


def _plan_product(db, monthly="500000"):
    from app.models.category import Category
    from app.services import savings_product_service

    cat = Category(name="저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(cat)
    db.commit()
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal(monthly))
    return cat, product


def test_savings_pace_reminder_sends_once_near_month_end_when_plan_not_met(seeded_db, gmail_disconnected):
    from app.models.notification_log import NotificationLog

    db, user = seeded_db["db"], seeded_db["user"]
    cat, product = _plan_product(db)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=cat.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 9, 5), savings_product_id=product.id
    )

    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 20)) is False  # 아직 이르다
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is True
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 29)) is False  # 월 1회
    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "savings_pace_reminder").all()
    assert "300,000원이 남았어요" in log.detail


def test_savings_pace_reminder_skips_when_plan_already_met(seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    cat, product = _plan_product(db)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=cat.id, type_="expense", amount=Decimal("500000"), transaction_date=date(2026, 9, 5), savings_product_id=product.id
    )
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is False


def test_savings_pace_reminder_window_starts_three_days_before_month_end(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    _plan_product(db)
    # 9월 말일은 30일 — 27일은 3일 전이라 아직, 28일부터 창이 열린다.
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 27)) is False
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is True


def test_savings_pace_reminder_respects_disabled_pref(seeded_db, gmail_disconnected):
    from app.services import notification_settings_service

    db, user = seeded_db["db"], seeded_db["user"]
    _plan_product(db)
    notification_settings_service.set_prefs(db, {"savings_pace_reminder": False}, updated_by=user.id)
    assert notification_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is False


def test_savings_pace_reminder_skips_without_any_plan(seeded_db, gmail_disconnected):
    assert notification_service.check_savings_pace_reminder(seeded_db["db"], today=date(2026, 9, 28)) is False


@pytest.mark.parametrize(
    "connected,side_effect,expected",
    [
        (True, None, "sent"),
        (False, None, "skipped"),
        (True, GoogleAuthError("만료"), "skipped"),  # 재시도해도 같다 — 재연결 알림만 남긴다
        (True, GmailSendError("HTTP 503"), "failed"),  # 일시 장애 — 호출부가 재시도를 고를 수 있다
    ],
)
def test_send_email_best_effort_reports_result(seeded_db, connected, side_effect, expected):
    db = seeded_db["db"]
    with (
        patch("app.services.notification_service.is_connected", return_value=connected),
        patch("app.services.notification_service.gmail_service.send_email", side_effect=side_effect),
    ):
        assert notification_service.send_email_best_effort(db, "제목", "본문") == expected


@patch("app.services.notification_service.gmail_service.send_email")
def test_send_email_best_effort_explicit_recipients(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]

    assert notification_service.send_email_best_effort(db, "제목", "본문", to=["a@example.com"]) == "sent"
    assert mock_send.call_args.kwargs["to"] == ["a@example.com"]

    mock_send.reset_mock()
    assert notification_service.send_email_best_effort(db, "제목", "본문", to=[]) == "skipped"
    mock_send.assert_not_called()


@patch("app.services.notification_service.dashboard_service.build_retrospective")
def test_monthly_summary_checks_pref_and_dedup_before_aggregating(mock_build, seeded_db):
    """매일 도는 예약 잡이 이미 보낸 달·꺼진 설정이면 회고 집계(코칭 인사이트 포함)를 돌리지 않는다."""
    db = seeded_db["db"]
    notification_service.notification_log_service.log_sent(db, "email_monthly", "2026-07")
    assert notification_service.send_monthly_summary(db, today=date(2026, 8, 3)) is False

    notification_settings_service.set_prefs(db, {"email_monthly": False}, seeded_db["user"].id)
    assert notification_service.send_monthly_summary(db, today=date(2026, 9, 3)) is False

    mock_build.assert_not_called()


@patch("app.services.notification_service.gmail_service.send_email")
def test_queue_email_defers_gmail_until_after_response(mock_send, seeded_db, gmail_connected):
    """요청 처리 중에는 Gmail을 부르지 않는다 — 수신자만 정해 BackgroundTasks에 올리고, 응답 뒤 자체 세션으로 보낸다."""
    from fastapi import BackgroundTasks

    db = seeded_db["db"]
    tasks = BackgroundTasks()

    notification_service.queue_email_best_effort(db, "제목", "본문", to=["a@example.com"], background_tasks=tasks)

    mock_send.assert_not_called()
    assert len(tasks.tasks) == 1
    task = tasks.tasks[0]
    with patch("app.database.SessionLocal", return_value=db), patch.object(db, "close"):
        task.func(*task.args, **task.kwargs)
    mock_send.assert_called_once_with("제목", "본문", to=["a@example.com"], html_body=None)


def test_queue_email_skips_when_no_recipients(seeded_db):
    from fastapi import BackgroundTasks

    tasks = BackgroundTasks()
    notification_service.queue_email_best_effort(seeded_db["db"], "제목", "본문", to=[], background_tasks=tasks)
    assert tasks.tasks == []


def test_detached_email_never_raises(seeded_db):
    db = seeded_db["db"]
    with (
        patch("app.database.SessionLocal", return_value=db),
        patch.object(db, "close"),
        patch.object(notification_service, "send_email_best_effort", side_effect=RuntimeError("bug")),
    ):
        notification_service._send_email_detached("제목", "본문", None, ["a@example.com"])


@patch("app.services.notification_service.gmail_service.send_email")
def test_budget_alert_with_background_tasks_defers_mail(mock_send, seeded_db, gmail_connected):
    from fastapi import BackgroundTasks

    db, food = seeded_db["db"], seeded_db["food"]
    row = {"category_id": food.id, "status": "critical", "budget": Decimal("100000"), "actual": Decimal("120000"),
           "category_name": "식비", "pct": 120.0}
    tasks = BackgroundTasks()
    with patch.object(notification_service.email_templates, "threshold_alert_message", return_value=("제목", "본문")):
        assert notification_service._send_threshold_alert(db, row, "2026-07", tasks) is True

    mock_send.assert_not_called()
    assert len(tasks.tasks) == 1
    # 인앱 기록은 요청 안에서 남는다(dedup도 즉시 적용)
    assert notification_log_service.already_sent(db, "threshold_alert", "2026-07:critical", related_id=food.id)


def _couple_with_unsettled_july(seeded_db):
    """배우자를 더하고 7월 공통 지출 30,000원을 내 통장으로 낸다 → 배우자가 15,000원을 보내야 한다."""
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    mine = account_service.create_account(db, "내 통장", "bank", Decimal("0"), owner_user_id=me.id)
    make_transaction(db, me, seeded_db["food"], "30000", date(2026, 7, 10), account_id=mine.id)
    return db, me, spouse


@patch("app.services.notification_service.gmail_service.send_email")
def test_settlement_reminder_from_the_3rd_once_for_last_month(mock_send, seeded_db, gmail_connected):
    db, _me, _spouse = _couple_with_unsettled_july(seeded_db)

    assert notification_service.check_settlement_reminder(db, today=date(2026, 8, 2)) is False  # 월간 메일이 먼저 알린다
    assert notification_service.check_settlement_reminder(db, today=date(2026, 8, 3)) is True
    assert notification_service.check_settlement_reminder(db, today=date(2026, 8, 4)) is False  # 달마다 한 번

    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "settlement_reminder").all()
    assert log.year_month == "2026-07" and "15,000원" in log.detail
    subject, body = mock_send.call_args.args[:2]
    assert "정산" in subject and "/transactions?settlement=2026-07" in body


def test_settlement_reminder_skips_settled_month_and_respects_toggle(seeded_db, gmail_disconnected):
    db, me, spouse = _couple_with_unsettled_july(seeded_db)
    notification_settings_service.set_prefs(db, {"settlement_reminder": False}, me.id)
    assert notification_service.check_settlement_reminder(db, today=date(2026, 8, 5)) is False

    notification_settings_service.set_prefs(db, {"settlement_reminder": True}, me.id)
    settlement_service.settle(
        db, "2026-07", settlement_service.Transfer(spouse.id, me.id, Decimal("15000")), user_id=me.id, now=datetime(2026, 8, 1, 9)
    )
    assert notification_service.check_settlement_reminder(db, today=date(2026, 8, 5)) is False
    assert db.query(NotificationLog).filter(NotificationLog.notif_type == "settlement_reminder").count() == 0


def _renewable(db, name, renewal_date, **kw):
    policy = InsurancePolicy(
        name=name,
        policy_type=kw.pop("policy_type", "diagnosis"),
        premium_amount=Decimal("30000"),
        is_renewable=kw.pop("is_renewable", True),
        next_renewal_date=renewal_date,
        **kw,
    )
    db.add(policy)
    db.commit()
    return policy


@patch("app.services.notification_service.gmail_service.send_email")
def test_insurance_renewal_alerts_once_per_renewal_date(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    policy = _renewable(db, "자동차보험", date(2026, 8, 14), policy_type="auto")

    assert notification_service.check_insurance_renewals(db, today=date(2026, 7, 14)) == 0  # 31일 전
    assert notification_service.check_insurance_renewals(db, today=_TODAY) == 1  # 30일 전
    assert notification_service.check_insurance_renewals(db, today=date(2026, 7, 16)) == 0  # 같은 갱신일은 한 번

    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "insurance_renewal").all()
    assert (log.year_month, log.related_type, log.related_id) == ("2026-08-14", "insurance_policy", policy.id)
    assert "30일 남았어요" in log.detail and "다이렉트" in log.detail
    subject, body = mock_send.call_args.args[:2]
    assert "자동차보험" in subject and "/review?tab=" in body

    policy.next_renewal_date = date(2027, 8, 14)
    db.commit()
    assert notification_service.check_insurance_renewals(db, today=date(2027, 8, 14)) == 1  # 다음 해 갱신일, 당일


def test_insurance_renewal_skips_irrelevant_policies_and_respects_toggle(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    soon = date(2026, 7, 20)
    _renewable(db, "비갱신", soon, is_renewable=False)
    _renewable(db, "해지", soon, is_active=False)
    _renewable(db, "지난 갱신일", date(2026, 7, 14))
    _renewable(db, "갱신일 없음", None)
    assert notification_service.check_insurance_renewals(db, today=_TODAY) == 0

    _renewable(db, "암보험", soon)
    notification_settings_service.set_prefs(db, {"insurance_renewal": False}, me.id)
    assert notification_service.check_insurance_renewals(db, today=_TODAY) == 0
    notification_settings_service.set_prefs(db, {"insurance_renewal": True}, me.id)
    assert notification_service.check_insurance_renewals(db, today=_TODAY) == 1


def test_insurance_renewal_failure_does_not_block_other_policies(seeded_db, gmail_disconnected, monkeypatch):
    db = seeded_db["db"]
    bad = _renewable(db, "가보험", date(2026, 7, 20))
    _renewable(db, "나보험", date(2026, 7, 20))
    bad_id, original = bad.id, notification_log_service.log_sent

    def flaky(db, notif_type, key, related_id, *args, **kw):
        if related_id == bad_id:
            raise RuntimeError("boom")
        original(db, notif_type, key, related_id, *args, **kw)

    monkeypatch.setattr(notification_log_service, "log_sent", flaky)
    with pytest.raises(PartialFailureError):
        notification_service.check_insurance_renewals(db, today=_TODAY)
    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "insurance_renewal").all()
    assert [log.detail.split()[0] for log in logs] == ["나보험"]


@patch("app.services.notification_service.gmail_service.send_email")
def test_monthly_summary_carries_last_months_settlement(mock_send, seeded_db, gmail_connected):
    db, _me, _spouse = _couple_with_unsettled_july(seeded_db)

    assert notification_service.send_monthly_summary(db, today=date(2026, 8, 1)) is True

    _subject, body = mock_send.call_args.args[:2]
    html = mock_send.call_args.kwargs["html_body"]
    assert "부부 정산: 7월 부부 정산" in body and "15,000원" in body
    assert "부부 정산" in html and "/transactions?settlement=2026-07" in html


@patch("app.services.notification_service.gmail_service.send_email")
def test_year_review_mail_goes_out_once_in_january_for_last_year(mock_send, seeded_db, gmail_connected):
    """1월에 지난해 연말 결산을 한 번 — 다른 달·다시 돌 때는 보내지 않고, 알림함 키는 그해."""
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    make_transaction(db, user, salary, "3000000", date(2026, 3, 25), type_="income", owner_user_id=user.id)
    make_transaction(db, user, food, "100000", date(2026, 8, 5), tags=["제주여행"])
    make_transaction(db, user, salary, "2000000", date(2025, 3, 25), type_="income")  # 지난해 — 비교 줄
    make_transaction(db, user, food, "500000", date(2025, 3, 5))
    annual_plan_service.upsert_item(  # 식비 한 해 계획 1.2만 → 10만 썼다
        db, None, 2026, "variable", None, food.name, food.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": Decimal("1000")} for m in range(1, 13)],
    )

    assert notification_service.send_year_review(db, today=date(2026, 12, 31)) is False  # 1월이 아니다
    assert notification_service.send_year_review(db, today=date(2027, 1, 1)) is True
    assert notification_service.send_year_review(db, today=date(2027, 1, 15)) is False  # 해마다 한 번

    assert mock_send.call_count == 1
    subject, body = mock_send.call_args.args[:2]
    assert subject == "[Nestlio] 2026년 부부 결산"
    assert "수입의 96.7%" in body and "가장 많이 쓴 달은 8월" in body and "#제주여행" in body
    assert "지난해 대비 수입 +1,000,000원 · 지출 -400,000원 · 저축률 75.0% → 96.7%" in body
    assert f"계획보다 많이 쓴 카테고리: {food.name} +88,000원" in body
    assert "/year-review?year=2026" in body
    assert "/year-review?year=2026" in mock_send.call_args.kwargs["html_body"]
    # 1월인데 올해(2027) 연간계획이 비어 있다 — 새해 계획으로 이어 준다
    assert "2027년 계획이 아직 비어 있어요" in body
    assert "/plan?view=%EC%97%B0%EA%B0%84&amp;year=2027" in mock_send.call_args.kwargs["html_body"]
    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == notification_service.YEAR_REVIEW_NOTIF_TYPE)
    assert log.year_month == "2026"


@patch("app.services.notification_service.gmail_service.send_email")
def test_year_review_mail_skips_empty_year_and_follows_monthly_toggle(mock_send, seeded_db, gmail_connected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    assert notification_service.send_year_review(db, today=date(2027, 1, 1)) is False  # 기록 없는 해

    make_transaction(db, user, food, "100000", date(2026, 8, 5))
    notification_settings_service.set_prefs(db, {"email_monthly": False}, user.id)
    assert notification_service.send_year_review(db, today=date(2027, 1, 1)) is False
    assert mock_send.call_count == 0
    assert db.query(NotificationLog).count() == 0


@patch("app.services.notification_service.gmail_service.send_email")
def test_year_review_mail_skips_new_year_plan_link_once_the_plan_is_started(mock_send, seeded_db, gmail_connected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "100000", date(2026, 8, 5))
    annual_plan_service.upsert_item(
        db, None, 2027, "variable", None, food.name, food.id, 0, user.id, "2027-01", "2027-12",
        monthly_targets=[{"year_month": "2027-01", "target_amount": Decimal("1000")}],
    )

    assert notification_service.send_year_review(db, today=date(2027, 1, 1)) is True

    _subject, body = mock_send.call_args.args[:2]
    assert "계획 세우기" not in body and "/plan?" not in mock_send.call_args.kwargs["html_body"]


@patch("app.services.notification_service.gmail_service.send_email")
def test_monthly_summary_carries_this_years_plan_progress(mock_send, seeded_db, gmail_connected):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, food.name, food.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": Decimal("100000")} for m in range(1, 13)],
    )
    make_transaction(db, user, food, "350000", date(2026, 7, 5))

    assert notification_service.send_monthly_summary(db, today=date(2026, 8, 1)) is True

    _subject, body = mock_send.call_args.args[:2]
    line = "2026년 계획 대비 1~7월 누적: 지출 350,000원 / 700,000원(50%)"
    assert line in body
    assert "올해 계획 대비" in mock_send.call_args.kwargs["html_body"] and line in mock_send.call_args.kwargs["html_body"]


@patch("app.services.notification_service.gmail_service.send_email")
def test_monthly_summary_lists_big_expenses_of_the_new_month(mock_send, seeded_db, gmail_connected):
    """7월 요약이지만 준비할 돈은 8월 것 — 텍스트와 HTML 둘 다에 들어간다."""
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    make_transaction(db, user, events, "300000", date(2025, 8, 9), description="돌잔치")
    make_transaction(db, user, events, "900000", date(2025, 9, 9))

    assert notification_service.send_monthly_summary(db, today=date(2026, 8, 1)) is True

    _subject, body = mock_send.call_args.args[:2]
    html = mock_send.call_args.kwargs["html_body"]
    assert "8월에 나갈 큰 지출: 모두 300,000원\n  - 경조사비 300,000원 (작년 이맘때 쓴 돈)" in body
    assert "8월에 나갈 큰 지출: 모두 300,000원" in html and "경조사비 300,000원" in html
