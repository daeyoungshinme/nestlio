import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.services import email_templates


@pytest.mark.parametrize("streak", [0, -1])
def test_streak_banner_empty_when_not_positive(streak):
    assert email_templates._streak_banner(streak) == ""


def test_streak_banner_shows_count_when_positive():
    html = email_templates._streak_banner(3)

    assert "연속 3개월째" in html


@pytest.mark.parametrize(
    "owner_totals",
    [
        None,
        [],
        [{"owner_user_id": None, "display_name": "공통", "savings": Decimal("100000")}],
        [{"owner_user_id": uuid.uuid4(), "display_name": "혼자", "savings": Decimal("100000")}],
    ],
)
def test_contribution_section_empty_when_fewer_than_two_contributors(owner_totals):
    assert email_templates._contribution_section(owner_totals) == ""


def test_contribution_section_crowns_the_leader_when_savings_differ():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("300000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("500000")},
    ]

    html = email_templates._contribution_section(owner_totals)

    assert "부부 저축 기여도" in html
    assert html.count("\U0001F451") == 1  # 리더 한 명에게만 크라운
    assert html.index("서연") < html.index("민준")  # savings 내림차순


def test_contribution_section_omits_crown_on_tie():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("400000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("400000")},
    ]

    html = email_templates._contribution_section(owner_totals)

    assert "\U0001F451" not in html


def _summary_inputs():
    from datetime import date

    totals = {
        "income": Decimal("3000000"),
        "expense": Decimal("1234567"),
        "savings": Decimal("1765433"),
        "fixed": Decimal("800000"),
        "variable": Decimal("400000"),
        "irregular": Decimal("34567"),
    }
    breakdown = [{"name": "식비", "color": "#14b8a6", "amount": Decimal("400000")}]
    return date(2026, 7, 1), date(2026, 7, 31), totals, breakdown


def test_weekly_summary_html_renders_totals_categories_and_streak():
    start, end, totals, breakdown = _summary_inputs()
    html = email_templates.build_weekly_summary_html(start, end, totals, breakdown, streak=3)
    assert html.startswith("<!doctype html>")
    assert "1,234,567원" in html
    assert "식비" in html
    assert "2026-07-01 ~ 2026-07-31" in html
    assert "3개월" in html


def test_monthly_summary_html_includes_insights_only_when_present():
    from app.services.coaching_engine import Insight

    start, end, totals, breakdown = _summary_inputs()
    without = email_templates.build_monthly_summary_html(start, end, totals, breakdown, [])
    with_insight = email_templates.build_monthly_summary_html(
        start, end, totals, breakdown, [Insight("savings_rate", "warning", "저축률이 낮아요")]
    )
    assert "자산증식 코칭" not in without
    assert "자산증식 코칭" in with_insight and "저축률이 낮아요" in with_insight


def test_summary_html_handles_empty_breakdown():
    start, end, totals, _ = _summary_inputs()
    html = email_templates.build_weekly_summary_html(start, end, totals, [])
    assert "이 기간 지출 내역이 없어요." in html


@pytest.mark.parametrize(
    "owner_totals",
    [
        [],
        [{"owner_user_id": None, "display_name": "공통", "savings": Decimal("100000")}],
        [{"owner_user_id": uuid.uuid4(), "display_name": "혼자", "savings": Decimal("100000")}],
    ],
)
def test_contribution_summary_text_skips_when_fewer_than_two_contributors(owner_totals):
    assert email_templates.contribution_summary_text(owner_totals) is None


def test_contribution_summary_text_declares_leader_when_savings_differ():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("300000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("500000")},
    ]

    text = email_templates.contribution_summary_text(owner_totals)

    assert text is not None
    assert "이번엔 더 모았어요" in text
    assert text.index("서연") < text.index("민준")  # savings 내림차순 = 1위가 먼저 나열


def test_contribution_summary_text_omits_leader_line_on_tie():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("400000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("400000")},
    ]

    text = email_templates.contribution_summary_text(owner_totals)

    assert text is not None
    assert "더 모았어요" not in text


def test_summary_html_escapes_user_input():
    """카테고리 이름·표시 이름·인사이트 문구는 사용자가 입력한 문자열이라 HTML로 해석되면 메일 본문이 깨지거나 조작된다."""
    from datetime import date

    from app.services.coaching_engine import Insight

    totals = {
        "income": Decimal("0"),
        "expense": Decimal("1000"),
        "savings": Decimal("0"),
        "fixed": Decimal("0"),
        "variable": Decimal("1000"),
        "irregular": Decimal("0"),
    }
    breakdown = [{"name": "<b>외식</b>", "amount": Decimal("1000"), "color": 'red;" onmouseover="x'}]
    insight = Insight(rule_code="budget_overrun", severity="warning", message="<script>alert(1)</script> 초과")

    html = email_templates.build_monthly_summary_html(
        date(2026, 7, 1), date(2026, 7, 31), totals, breakdown, [insight]
    )

    assert "<b>외식</b>" not in html and "&lt;b&gt;외식&lt;/b&gt;" in html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "onmouseover" not in html


def test_monthly_summary_html_plan_section_and_next_step_links():
    """월간 메일은 계획 대비 실적과 '이번 달에 해볼 것' 링크(계획·넘친 카테고리·절감 점검)를 싣고, 이름은 이스케이프한다."""
    from datetime import date

    totals = {
        "income": Decimal("3000000"),
        "expense": Decimal("1300000"),
        "savings": Decimal("500000"),
        "fixed": Decimal("800000"),
        "variable": Decimal("500000"),
        "irregular": Decimal("0"),
    }
    section = lambda planned, actual, pct: {"planned": Decimal(planned), "actual": Decimal(actual), "pct": pct}  # noqa: E731
    plan_summary = {
        "income": section("3000000", "3000000", 100.0),
        "fixed": section("800000", "800000", 100.0),
        "variable": section("400000", "500000", 125.0),
        "irregular": {"planned": Decimal("0"), "actual": Decimal("0"), "pct": None},
    }
    overspent = [{"category_id": 7, "name": "<i>식비</i>", "budget": Decimal("300000"), "actual": Decimal("420000")}]
    links = email_templates.retrospective_links("2026-09", overspent, "https://app.example.com/")

    assert links == [
        ("지난달 정리하기", "https://app.example.com/month-close?month=2026-09"),
        ("이번 달 계획 다듬기", "https://app.example.com/plan"),
        ("<i>식비</i> 지출 보기", "https://app.example.com/transactions?category=7&month=2026-09"),
        ("절감 점검 보기", "https://app.example.com/review"),
    ]
    html = email_templates.build_monthly_summary_html(
        date(2026, 9, 1), date(2026, 9, 30), totals, [], [], plan_summary=plan_summary, overspent=overspent, links=links
    )
    assert "계획 대비 실적" in html and "변동지출" in html and "(125%)" in html
    assert "비정기지출" not in html.split("계획 대비 실적")[1].split("이번 달에 해볼 것")[0]  # 계획 없는 섹션은 생략
    assert "12만원 더 썼어요" in html or "120,000원 더 썼어요" in html
    assert "<i>식비</i>" not in html and "&lt;i&gt;식비&lt;/i&gt;" in html
    assert 'href="https://app.example.com/transactions?category=7&amp;month=2026-09"' in html


def test_annual_progress_line_shows_cumulative_actual_over_plan_and_skips_unplanned_side():
    from app.services import email_templates

    progress = {
        "year": 2026,
        "through_month": 7,
        "income": {"planned": Decimal("21000000"), "actual": Decimal("19950000")},
        "expense": {"planned": Decimal("14000000"), "actual": Decimal("14280000")},
    }
    assert email_templates.annual_progress_line(progress) == (
        "2026년 계획 대비 1~7월 누적: 수입 19,950,000원 / 21,000,000원(95%) · 지출 14,280,000원 / 14,000,000원(102%)"
    )
    january = {**progress, "through_month": 1, "income": {"planned": Decimal("0"), "actual": Decimal("100")}}
    assert email_templates.annual_progress_line(january) == (
        "2026년 계획 대비 1월 누적: 지출 14,280,000원 / 14,000,000원(102%)"
    )
    assert email_templates.annual_progress_line(None) is None


def test_big_expense_lines():
    from app.services import email_templates
    from app.services.upcoming_expense_service import UpcomingExpense

    items = [
        UpcomingExpense("insurance", "자동차보험", Decimal("700000"), due_date=date(2027, 1, 15)),
        UpcomingExpense("last_year", "명절비", Decimal("500000"), memo="설 선물"),
        UpcomingExpense("plan", "돌잔치", Decimal("100000")),
    ]
    assert email_templates.big_expense_lines(1, []) == []
    assert email_templates.big_expense_lines(1, items) == [
        "1월에 나갈 큰 지출: 모두 1,300,000원",
        "자동차보험 700,000원 (15일)",
        "명절비 500,000원 (작년 이맘때 쓴 돈)",
        "돌잔치 100,000원 (계획)",
    ]
    many = email_templates.big_expense_lines(1, items * 3)
    assert (len(many), many[-1]) == (7, "그 밖에 4건")


def test_monthly_html_big_expenses_escaped():
    from app.services import email_templates

    totals = dict.fromkeys(("income", "expense", "savings", "fixed", "variable", "irregular"), Decimal("0"))
    period = date(2026, 12, 1), date(2026, 12, 31)
    html = email_templates.build_monthly_summary_html(
        *period, totals, [], [], big_expenses=["1월에 나갈 큰 지출: 모두 100,000원", "<b>돌잔치</b> 100,000원 (계획)"]
    )
    assert "1월에 나갈 큰 지출" in html
    assert "&lt;b&gt;돌잔치&lt;/b&gt;" in html
    assert "나갈 큰 지출" not in email_templates.build_monthly_summary_html(*period, totals, [], [])


def test_week_budget_line_wording():
    week = {
        "basis": "plan",
        "month_budget": Decimal("900000"),
        "budget": Decimal("210000"),
        "spent": Decimal("0"),
        "left": Decimal("210000"),
        "daily_left": Decimal("30000"),
    }
    assert email_templates.week_budget_line(week) == "이번 주 생활비 210,000원 (하루 30,000원)"
    assert email_templates.week_budget_line({**week, "basis": "average"}).endswith("(지난 3개월 평균 기준)")
    spent = {**week, "spent": Decimal("60000"), "left": Decimal("150000")}
    assert email_templates.week_budget_line(spent) == "이번 주 생활비 150,000원 남았어요 (몫 210,000원, 하루 30,000원)"
    over = {**week, "spent": Decimal("250000"), "left": Decimal("-40000"), "daily_left": None}
    assert email_templates.week_budget_line(over) == "이번 주 생활비 210,000원에서 40,000원 넘었어요"
    used_up = {**week, "budget": Decimal("0"), "left": Decimal("0"), "daily_left": None}
    assert email_templates.week_budget_line(used_up) == "이번 달 생활비 900,000원을 이미 다 썼어요"
    assert email_templates.week_budget_line(None) is None


def test_month_pace_line_wording():
    pace = {
        "day": 15,
        "last_day": 15,
        "diff": Decimal("85000"),
        "increases": [{"name": "식비", "diff": Decimal("80000")}],
    }
    assert email_templates.month_pace_line(pace) == "지난달 15일까지보다 생활비를 85,000원 더 썼어요 (식비 +80,000원)"
    assert email_templates.month_pace_line({**pace, "diff": Decimal("-20000")}) == "지난달 15일까지보다 생활비를 20,000원 덜 썼어요"
    assert email_templates.month_pace_line({**pace, "diff": Decimal("9999")}) == "지난달 15일까지와 비슷하게 생활비를 쓰고 있어요"
    assert email_templates.month_pace_line({**pace, "day": 31, "last_day": 30}).startswith("지난달 말일(30일)까지보다")
    assert email_templates.month_pace_line(None) is None


def test_month_outlook_line_wording():
    outlook = {"expected_income": Decimal("3000000"), "available": Decimal("600000"), "daily": Decimal("30000"), "days_left": 20}
    assert email_templates.month_outlook_line(outlook) == "이번 달 앞으로 쓸 수 있는 돈 600,000원 (하루 30,000원, 오늘 포함 20일)"
    assert email_templates.month_outlook_line({**outlook, "available": Decimal("-50000"), "daily": None}) == (
        "이번 달 이대로면 50,000원 부족해요"
    )
    assert email_templates.month_outlook_line({**outlook, "expected_income": Decimal("0")}) is None


def test_weekly_html_has_month_so_far_section_only_with_lines():
    start, end, totals, breakdown = _summary_inputs()
    with_lines = email_templates.build_weekly_summary_html(start, end, totals, breakdown, month_lines=["a<b"])
    assert "이번 달 지금까지" in with_lines and "a&lt;b" in with_lines
    assert "이번 달 지금까지" not in email_templates.build_weekly_summary_html(start, end, totals, breakdown)


def test_year_review_gifts_line():
    assert email_templates.year_review_gifts_line(None) is None
    gifts = {"given_total": Decimal("300000"), "given_count": 3, "received_total": Decimal("0"), "received_count": 0}
    assert email_templates.year_review_gifts_line(gifts) == "경조사 낸 돈 300,000원(3번)"
    gifts.update(received_total=Decimal("100000"), received_count=1)
    assert email_templates.year_review_gifts_line(gifts) == "경조사 낸 돈 300,000원(3번) · 받은 돈 100,000원(1번)"
