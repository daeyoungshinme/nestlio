"""알림 메일의 제목·본문 조립 — 발송·dedup은 notification_service, 여기는 문자열만 만든다.

- 텍스트 본문: 모든 알림 메일의 기본 파트이자 인앱 알림(NotificationLog.detail)에 그대로 남는 문구.
- HTML 본문: 주간/월간 요약과 연말 결산만. 이메일 클라이언트 호환성을 위해 테이블 기반 레이아웃 +
  인라인 스타일만 사용하고 외부 CSS에 의존하지 않는다.
"""
import html
import re
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from app.services import transaction_report_service
from app.services.coaching_engine import Insight
from app.services.upcoming_expense_service import UpcomingExpense
from app.utils.money import format_won

_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif"

_PRIMARY = "#2563EB"
_SUCCESS = "#16A34A"
_DANGER = "#DC2626"
_WARNING = "#D97706"
_INFO = "#0891B2"
_TEXT = "#111827"
_MUTED = "#6B7280"
_BORDER = "#E5E7EB"
_CARD_BG = "#FFFFFF"
_PAGE_BG = "#F3F4F6"

_TYPE_LABELS = {"fixed": "고정지출", "variable": "변동지출", "irregular": "비정기지출"}
_TYPE_COLORS = {"fixed": _PRIMARY, "variable": _INFO, "irregular": _MUTED}
_SEVERITY_LABELS = {"critical": "위험", "warning": "주의", "info": "참고"}
# frontend/src/utils/colors.ts의 INSIGHT_SEVERITY_STYLE(light 모드)과 동일한 톤으로 맞춘다.
_SEVERITY_COLORS = {"critical": "#B91C1C", "warning": "#B45309", "info": "#1D4ED8"}
_SEVERITY_TINTS = {"critical": "#FEF2F2", "warning": "#FFFBEB", "info": "#EFF6FF"}

# 카테고리 색은 사용자가 고른 값이 style 속성에 그대로 들어간다 — hex가 아니면 쓰지 않는다.
_HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{3,8}")


def _esc(value: object) -> str:
    """HTML 본문에 넣는 사용자 입력(카테고리 이름·표시 이름·인사이트 문구 — 카테고리 이름이 섞인다) 이스케이프."""
    return html.escape(str(value))


def _safe_color(value: str | None) -> str:
    return value if value and _HEX_COLOR.fullmatch(value) else _MUTED



def _shell(preheader: str, header_title: str, header_subtitle: str, body_html: str) -> str:
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>{header_title}</title>
</head>
<body style="margin:0; padding:0; background-color:{_PAGE_BG}; font-family:{_FONT};">
<div style="display:none; max-height:0; overflow:hidden; opacity:0;">{preheader}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:{_PAGE_BG}; padding:24px 12px;">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px; width:100%; background-color:{_CARD_BG}; border-radius:12px; overflow:hidden; border:1px solid {_BORDER};">
<tr>
<td style="background-color:{_PRIMARY}; padding:28px 32px;">
<div style="color:#FFFFFF; font-size:13px; font-weight:600; letter-spacing:0.04em; opacity:0.85;">NESTLIO</div>
<div style="color:#FFFFFF; font-size:22px; font-weight:700; margin-top:6px;">{header_title}</div>
<div style="color:#FFFFFF; font-size:14px; margin-top:4px; opacity:0.9;">{header_subtitle}</div>
</td>
</tr>
<tr><td style="padding:24px 32px 8px;">
{body_html}
</td></tr>
<tr>
<td style="padding:20px 32px 28px;">
<div style="border-top:1px solid {_BORDER}; padding-top:16px; color:{_MUTED}; font-size:12px; line-height:1.6;">
이 메일은 nestlio 설정의 알림에 따라 자동 발송되었습니다.<br>
알림 설정은 앱의 설정 메뉴에서 변경할 수 있습니다.
</div>
</td>
</tr>
</table>
</td></tr>
</table>
</body>
</html>"""


def _section_title(text: str) -> str:
    return (
        f'<div style="font-size:14px; font-weight:700; color:{_TEXT}; '
        f'margin:20px 0 10px;">{text}</div>'
    )


def _stat_row(income: Decimal, expense: Decimal, savings: Decimal) -> str:
    savings_color = _SUCCESS if savings >= 0 else _DANGER

    def _tile(label: str, amount: Decimal, color: str) -> str:
        return f"""<td width="33%" valign="top" style="padding:14px 10px; text-align:center; background-color:#F9FAFB; border-radius:10px;">
<div style="font-size:12px; color:{_MUTED}; font-weight:600;">{label}</div>
<div style="font-size:17px; font-weight:700; color:{color}; margin-top:4px; word-break:break-all;">{format_won(amount)}</div>
</td>"""

    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0">
<tr>
{_tile("수입", income, _TEXT)}
<td width="3%"></td>
{_tile("지출", expense, _TEXT)}
<td width="3%"></td>
{_tile("저축", savings, savings_color)}
</tr>
</table>"""


def _type_breakdown_bar(fixed: Decimal, variable: Decimal, irregular: Decimal) -> str:
    segments = [("fixed", fixed), ("variable", variable), ("irregular", irregular)]
    # 환불이 더 많은 칸은 음수다 — 막대는 양수 칸만 그리므로 분모도 양수 칸의 합(음수가 섞이면 폭 합이 100%를 넘는다).
    total = sum((amount for _, amount in segments if amount > 0), Decimal("0"))
    if total <= 0:
        bar_cells = f'<td style="background-color:{_BORDER}; height:10px; font-size:0;">&nbsp;</td>'
    else:
        cells = []
        for key, amount in segments:
            if amount <= 0:
                continue
            pct = max(int(amount / total * 100), 1)
            cells.append(
                f'<td width="{pct}%" style="background-color:{_TYPE_COLORS[key]}; height:10px; font-size:0;">&nbsp;</td>'
                f'<td width="2" style="background-color:{_CARD_BG}; height:10px; font-size:0;">&nbsp;</td>'
            )
        bar_cells = "".join(cells)

    legend_items = []
    for key, amount in segments:
        pct = max(int(amount / total * 100), 0) if total > 0 else 0
        legend_items.append(
            f'<span style="display:inline-block; margin-right:16px; font-size:12px; color:{_MUTED};">'
            f'<span style="display:inline-block; width:8px; height:8px; border-radius:2px; '
            f'background-color:{_TYPE_COLORS[key]}; margin-right:5px;"></span>'
            f"{_TYPE_LABELS[key]} {format_won(amount)} ({pct}%)</span>"
        )

    return f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-radius:6px; overflow:hidden; margin-top:2px;">
<tr>{bar_cells}</tr>
</table>
<div style="margin-top:10px; line-height:1.9;">{"".join(legend_items)}</div>"""


def _category_bars(breakdown: list[dict]) -> str:
    if not breakdown:
        return f'<div style="font-size:13px; color:{_MUTED}; padding:8px 0;">이 기간 지출 내역이 없어요.</div>'

    # 환불이 더 많은 카테고리만 있으면 최댓값이 0 이하일 수 있다 — 막대 비율의 분모는 양수로 둔다.
    max_amount = max(*(row["amount"] for row in breakdown), Decimal("1"))
    rows_html = []
    for row in breakdown:
        color = _safe_color(row.get("color"))
        # 환불이 더 많은 카테고리(0 이하)는 막대를 그리지 않는다 — 아주 작은 양수만 4%로 보이게 한다
        bar = ""
        if row["amount"] > 0:
            pct = max(int(row["amount"] / max_amount * 100), 4)
            bar = f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:5px;">
<tr>
<td width="{pct}%" style="background-color:{color}; height:6px; border-radius:3px; font-size:0;">&nbsp;</td>
<td style="height:6px; font-size:0;">&nbsp;</td>
</tr>
</table>"""
        rows_html.append(f"""<tr>
<td style="padding:7px 0;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">
<tr>
<td style="font-size:13px; color:{_TEXT};">
<span style="display:inline-block; width:8px; height:8px; border-radius:50%; background-color:{color}; margin-right:7px;"></span>
{_esc(row['name'])}
</td>
<td align="right" style="font-size:13px; font-weight:600; color:{_TEXT}; white-space:nowrap;">{format_won(row['amount'])}</td>
</tr>
</table>
{bar}
</td>
</tr>""")
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(rows_html)}</table>'


def _streak_banner(streak: int) -> str:
    if streak <= 0:
        return ""
    return f"""<div style="margin:4px 0 14px; padding:10px 14px; background-color:#FFFBEB; border-radius:8px; font-size:13px; color:{_WARNING}; font-weight:600;">
\U0001F525 연속 {streak}개월째 목표 페이스를 지키고 있어요
</div>"""


def _contribution_section(owner_totals: list[dict] | None) -> str:
    """부부 각자의 저축 기여도 비교 — 이메일이 "혼자 보는 경고"가 아니라 "함께 보는 성과
    요약"이 되도록, 대시보드 CoupleContributionCard와 같은 축(owner_user_id 기준 저축액)으로
    누가 이번 기간 더 모았는지 보여준다. "공통" 항목과 1인 가구는 비교 대상이 아니므로 생략
    (정렬·리더 판정은 transaction_report_service.rank_owner_contributions 공유)."""
    if not owner_totals:
        return ""
    ranked = transaction_report_service.rank_owner_contributions(owner_totals)
    if ranked is None:
        return ""
    rows = []
    for o in ranked:
        is_leader = o["is_leader"]
        crown = " \U0001F451" if is_leader else ""
        color = _SUCCESS if is_leader else _TEXT
        rows.append(f"""<tr>
<td style="padding:6px 0; font-size:13px; color:{_TEXT};">{_esc(o['display_name'])}{crown}</td>
<td align="right" style="padding:6px 0; font-size:13px; font-weight:700; color:{color};">{format_won(o['savings'])}</td>
</tr>""")
    return (
        _section_title("부부 저축 기여도")
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(rows)}</table>'
    )


def _insight_cards(insights: list[Insight]) -> str:
    if not insights:
        return ""
    cards = []
    for insight in insights:
        color = _SEVERITY_COLORS.get(insight.severity, _MUTED)
        tint = _SEVERITY_TINTS.get(insight.severity, "#F9FAFB")
        label = _SEVERITY_LABELS.get(insight.severity, insight.severity)
        cards.append(f"""<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:8px;">
<tr>
<td width="4" style="background-color:{color}; border-radius:3px 0 0 3px; font-size:0;">&nbsp;</td>
<td style="background-color:{tint}; border-radius:0 6px 6px 0; padding:10px 14px;">
<span style="display:inline-block; font-size:11px; font-weight:700; color:{color}; border:1px solid {color}; border-radius:10px; padding:1px 8px; margin-bottom:4px;">{label}</span>
<div style="font-size:13px; color:{_TEXT}; line-height:1.5; margin-top:4px;">{_esc(insight.message)}</div>
</td>
</tr>
</table>""")
    return "".join(cards)


def _summary_body(totals: dict, breakdown: list[dict], owner_totals: list[dict] | None, streak: int) -> str:
    """주간·월간 요약 HTML의 공통 본문 — 월간은 여기에 코칭 인사이트 카드만 덧붙인다."""
    return (
        _streak_banner(streak)
        + _stat_row(totals["income"], totals["expense"], totals["savings"])
        + _contribution_section(owner_totals)
        + _section_title("지출 구성")
        + _type_breakdown_bar(totals["fixed"], totals["variable"], totals["irregular"])
        + _section_title("카테고리별 지출")
        + _category_bars(breakdown)
    )


_SIMILAR_PACE = Decimal("10000")


def month_pace_line(pace: dict | None) -> str | None:
    """지난달 같은 날까지와 견준 이번 달 생활비 한 줄(`month_pace_service.build`, 홈 `MonthPaceLine`과 같은 문장 — 메일은
    원 단위). 더 썼으면 많이 늘어난 카테고리를 붙인다. 견줄 수 없으면 None."""
    if not pace:
        return None
    when = f"지난달 {pace['day']}일까지" if pace["last_day"] == pace["day"] else f"지난달 말일({pace['last_day']}일)까지"
    diff = pace["diff"]
    if abs(diff) < _SIMILAR_PACE:
        return f"{when}와 비슷하게 생활비를 쓰고 있어요"
    line = f"{when}보다 생활비를 {format_won(abs(diff))} {'더' if diff > 0 else '덜'} 썼어요"
    if diff > 0 and pace["increases"]:
        line += " (" + ", ".join(f"{r['name']} +{format_won(r['diff'])}" for r in pace["increases"]) + ")"
    return line


def month_outlook_line(outlook: dict | None) -> str | None:
    """이번 달 앞으로 쓸 수 있는 돈 한 줄(`month_outlook_service.build`, 홈 `MonthOutlook`과 같은 값). 수입 계획도 기록도
    없으면 None."""
    if not outlook or outlook["expected_income"] <= 0:
        return None
    if outlook["available"] < 0:
        return f"이번 달 이대로면 {format_won(-outlook['available'])} 부족해요"
    line = f"이번 달 앞으로 쓸 수 있는 돈 {format_won(outlook['available'])}"
    if outlook["daily"] is not None:
        line += f" (하루 {format_won(outlook['daily'])}, 오늘 포함 {outlook['days_left']}일)"
    return line


def _month_so_far_section(lines: list[str] | None) -> str:
    if not lines:
        return ""
    rows = "".join(f'<div style="font-size:13px; color:{_TEXT}; line-height:1.7;">{_esc(line)}</div>' for line in lines)
    return _section_title("이번 달 지금까지") + rows


_WEEKDAYS = "월화수목금토일"
_WEEK_RECURRING_LINES = 6


def week_recurring_lines(occurrences: list[tuple[date, str, str, Decimal, bool]]) -> list[str]:
    """주간 메일 "이번 주 예정된 고정 수입·지출" — 제목 줄과 (날짜, 이름, 구분, 금액, 예상 금액 여부) 항목 줄.
    관리비처럼 금액이 매번 다른 반복 내역은 "(예상)"을 붙이고, 그런 항목이 든 합계는 "약"으로 적는다. 없으면 빈 목록."""
    if not occurrences:
        return []

    def total(label: str, kind: str) -> str:
        items = [(amount, estimated) for _, _, k, amount, estimated in occurrences if k == kind]
        if not items:
            return ""
        approx = "약 " if any(estimated for _, estimated in items) else ""
        return f"{label} {approx}{format_won(sum((amount for amount, _ in items), Decimal('0')))}"

    totals = " · ".join(part for part in (total("나갈 돈", "expense"), total("들어올 돈", "income")) if part)
    lines = [f"이번 주 예정된 고정 수입·지출: {totals}"]
    for day, name, kind, amount, estimated in occurrences[:_WEEK_RECURRING_LINES]:
        sign = "+" if kind == "income" else "-"
        lines.append(
            f"{day.month}/{day.day}({_WEEKDAYS[day.weekday()]}) {name} {sign}{format_won(amount)}"
            + ("(예상)" if estimated else "")
        )
    if len(occurrences) > _WEEK_RECURRING_LINES:
        lines.append(f"그 밖에 {len(occurrences) - _WEEK_RECURRING_LINES}건")
    return lines


def build_weekly_summary_html(
    start: date,
    end: date,
    totals: dict,
    breakdown: list[dict],
    owner_totals: list[dict] | None = None,
    streak: int = 0,
    month_lines: list[str] | None = None,
    week_recurring: list[str] | None = None,
) -> str:
    body = (
        _summary_body(totals, breakdown, owner_totals, streak)
        + _month_so_far_section(month_lines)
        + _big_expense_section(week_recurring or [])
    )
    subtitle = f"{start.isoformat()} ~ {end.isoformat()}"
    return _shell(f"이번 주 지출 {format_won(totals['expense'])}", "주간 가계부 요약", subtitle, body)


_PLAN_SECTION_LABELS = {"income": "수입", "fixed": "고정지출", "variable": "변동지출", "irregular": "비정기지출"}


def retrospective_links(year_month: str, overspent: list[dict], base_url: str) -> list[tuple[str, str]]:
    """월간 회고의 "다음 행동" 링크 (라벨, 절대 URL) — 회고 카드(프론트)와 같은 목적지: 이번 달 계획, 넘친 카테고리의
    지난달 지출, 절감 점검. 경로는 frontend/src/constants/routes.ts(ROUTES.plan·savingsReview·ledgerCategoryLink)와 맞춘다."""
    base = base_url.rstrip("/")
    links = [("이번 달 계획 다듬기", f"{base}/plan")]
    links += [
        (f"{row['name']} 지출 보기", f"{base}/transactions?category={row['category_id']}&month={year_month}")
        for row in overspent
    ]
    links.append(("절감 점검 보기", f"{base}/review"))
    return links


def _plan_section(plan_summary: dict | None, overspent: list[dict]) -> str:
    """지난달 계획 대비 실적 — 섹션별 "실적 / 계획 (%)"과 예산을 넘긴 카테고리."""
    if not plan_summary:
        return ""
    rows = []
    for section, label in _PLAN_SECTION_LABELS.items():
        row = plan_summary[section]
        if row["planned"] <= 0 or row["actual"] is None:
            continue
        pct = f" ({row['pct']:.0f}%)" if row["pct"] is not None else ""
        rows.append(f"""<tr>
<td style="padding:4px 0; font-size:13px; color:{_TEXT};">{label}</td>
<td align="right" style="padding:4px 0; font-size:13px; color:{_TEXT};">{format_won(row['actual'])} / {format_won(row['planned'])}{pct}</td>
</tr>""")
    over = "".join(
        f'<div style="font-size:13px; color:{_DANGER}; margin-top:4px;">{_esc(row["name"])} 예산보다 '
        f"{format_won(row['actual'] - row['budget'])} 더 썼어요</div>"
        for row in overspent
    )
    if not rows and not over:
        return ""
    table = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{"".join(rows)}</table>'
    return _section_title("계획 대비 실적") + table + over


def annual_progress_line(progress: dict | None) -> str | None:
    """월간 메일 "올해 계획 대비" 한 줄(`annual_plan_service.progress_to_date`) — 지난달까지 누적 수입·지출의 실적 / 계획(%).
    계획이 0인 쪽은 뺀다. 계획이 없으면 None."""
    if not progress:
        return None
    parts = []
    for key, label in (("income", "수입"), ("expense", "지출")):
        planned, actual = progress[key]["planned"], progress[key]["actual"]
        if planned <= 0:
            continue
        pct = (actual / planned * 100).quantize(Decimal("1"))
        parts.append(f"{label} {format_won(actual)} / {format_won(planned)}({pct}%)")
    if not parts:
        return None
    month = progress["through_month"]
    period = "1월" if month == 1 else f"1~{month}월"
    return f"{progress['year']}년 계획 대비 {period} 누적: " + " · ".join(parts)


def _annual_progress_section(line: str | None) -> str:
    if not line:
        return ""
    return _section_title("올해 계획 대비") + f'<div style="font-size:13px; color:{_TEXT}; line-height:1.7;">{_esc(line)}</div>'


_BIG_EXPENSE_LINES = 5


def big_expense_lines(month: int, items: list[UpcomingExpense]) -> list[str]:
    """월간 메일 "N월에 나갈 큰 지출"(`upcoming_expense_service.month_items`) — 제목 줄과 항목 줄. 없으면 빈 목록.
    HTML은 주간 메일의 예정 고정 수입·지출과 같은 `_big_expense_section`(제목 줄 + 항목 줄)으로 그린다."""
    if not items:
        return []
    total = sum((item.amount for item in items), Decimal("0"))
    lines = [f"{month}월에 나갈 큰 지출: 모두 {format_won(total)}"]
    for item in items[:_BIG_EXPENSE_LINES]:
        if item.due_date is not None:
            note = f"{item.due_date.day}일"
        else:
            note = "작년 이맘때 쓴 돈" if item.source == "last_year" else "계획"
        lines.append(f"{item.name} {format_won(item.amount)} ({note})")
    if len(items) > _BIG_EXPENSE_LINES:
        lines.append(f"그 밖에 {len(items) - _BIG_EXPENSE_LINES}건")
    return lines


def _big_expense_section(lines: list[str]) -> str:
    if not lines:
        return ""
    rows = "".join(f'<div style="font-size:13px; color:{_TEXT}; line-height:1.7;">{_esc(line)}</div>' for line in lines[1:])
    return _section_title(lines[0]) + rows


def _link_buttons(links: list[tuple[str, str]], title: str = "이번 달에 해볼 것") -> str:
    if not links:
        return ""
    buttons = "".join(
        f'<a href="{_esc(url)}" style="display:inline-block; margin:0 6px 8px 0; padding:8px 14px; border-radius:6px; '
        f'background-color:{_PRIMARY}; color:#FFFFFF; font-size:13px; font-weight:600; text-decoration:none;">{_esc(label)}</a>'
        for label, url in links
    )
    return _section_title(title) + f"<div>{buttons}</div>"


def build_monthly_summary_html(
    start: date,
    end: date,
    totals: dict,
    breakdown: list[dict],
    insights: list[Insight],
    owner_totals: list[dict] | None = None,
    streak: int = 0,
    plan_summary: dict | None = None,
    overspent: list[dict] | None = None,
    links: list[tuple[str, str]] | None = None,
    settlement: str | None = None,
    annual_progress: str | None = None,
    big_expenses: list[str] | None = None,
) -> str:
    body = _summary_body(totals, breakdown, owner_totals, streak)
    body += _plan_section(plan_summary, overspent or [])
    body += _annual_progress_section(annual_progress)
    body += _big_expense_section(big_expenses or [])
    body += _settlement_section(settlement)
    if insights:
        body += _section_title("자산증식 코칭") + _insight_cards(insights)
    body += _link_buttons(links or [])
    subtitle = f"{start.isoformat()} ~ {end.isoformat()}"
    return _shell(f"이번 달 지출 {format_won(totals['expense'])}", "월간 가계부 요약", subtitle, body)


# ---- 텍스트 본문 ----


def contribution_summary_text(owner_totals: list[dict]) -> str | None:
    """부부 각자의 저축 기여도를 한 줄로 — HTML의 _contribution_section과 같은 축·같은 규칙
    ("공통" 항목과 1인 가구는 생략, 정렬·리더 판정은 transaction_report_service.rank_owner_contributions)."""
    ranked = transaction_report_service.rank_owner_contributions(owner_totals)
    if ranked is None:
        return None
    parts = [f"{o['display_name']} {format_won(o['savings'])}" for o in ranked]
    line = "부부 저축 기여도: " + " · ".join(parts)
    leader = next((o for o in ranked if o["is_leader"]), None)
    if leader:
        line += f" — {leader['display_name']}님이 이번엔 더 모았어요"
    return line


def summary_text(
    title: str,
    start: date,
    end: date,
    totals: dict,
    breakdown: list[dict],
    *,
    owner_totals: list[dict],
    streak: int,
    insights: list[Insight] | None = None,
) -> str:
    """주간·월간 요약의 텍스트 본문(HTML 대체 파트 겸 인앱 알림 detail). 월간만 insights를 넘긴다."""
    lines = [
        f"{title} ({start} ~ {end})",
        "",
        f"수입: {format_won(totals['income'])}",
        f"지출: {format_won(totals['expense'])}",
        f"  - 고정지출: {format_won(totals['fixed'])}",
        f"  - 변동지출: {format_won(totals['variable'])}",
        f"  - 비정기지출: {format_won(totals['irregular'])}",
        f"저축(수입-지출): {format_won(totals['savings'])}",
        "",
        "카테고리별 지출:",
    ]
    lines.extend(f"  - {row['name']}: {format_won(row['amount'])}" for row in breakdown)
    body = "\n".join(lines)

    extra_lines = []
    if streak > 0:
        extra_lines.append(f"연속 {streak}개월째 목표 페이스를 지키고 있어요 \U0001F525")
    contribution_text = contribution_summary_text(owner_totals)
    if contribution_text:
        extra_lines.append(contribution_text)
    if extra_lines:
        body += "\n\n" + "\n".join(extra_lines)

    if insights:
        body += "\n\n자산증식 코칭:\n"
        body += "\n".join(f"  - [{i.severity}] {i.message}" for i in insights)
    return body


def threshold_alert_message(row: dict) -> tuple[str, str]:
    """(제목, 본문) — budget_vs_actual 한 행이 warn/critical에 들어섰을 때."""
    level = "위험" if row["status"] == "critical" else "주의"
    body = (
        f"{row['name']} 카테고리 예산 {level} 알림\n\n"
        f"예산: {format_won(row['budget'])}\n"
        f"실제 지출: {format_won(row['actual'])} ({row['pct']:.0f}%)"
    )
    return f"[Nestlio] 예산 {level} - {row['name']}", body


def goal_milestone_message(goal, milestone: int, current_amount: Decimal, today: date) -> tuple[str, str]:
    """(제목, 본문) — 챌린지는 100% 성공 한 번, 일반 목표는 25/50/75/100% 마일스톤마다."""
    if goal.kind == "challenge":
        body = (
            f'\U0001F389 "{goal.name}" 챌린지 성공! \U0001F389\n\n'
            f"목표 {format_won(goal.required_amount)}을 두 분이 함께 달성했어요!\n\n"
            f"현재: {format_won(current_amount)} / 목표 {format_won(goal.required_amount)}"
        )
        return f"[Nestlio] 챌린지 성공 - {goal.name}", body

    # 순자산·통합 목표의 진행금액은 저축액이 아니라 자산(순자산, 투자자산 포함 합계)이다.
    current_label = "현재 저축액" if goal.kind == "goal" else "현재 금액"
    congrats = "드디어 목표를 이뤘어요! 두 분이 함께 만든 결과예요." if milestone >= 100 else "두 분이 함께 여기까지 왔어요, 축하해요!"
    body = (
        f'\U0001F389 "{goal.name}" 목표 {milestone}% 달성! \U0001F389\n\n'
        f"{congrats}\n\n"
        f"{current_label}: {format_won(current_amount)} / 목표 {format_won(goal.required_amount)}"
    )
    if milestone < 100 and goal.target_date is not None:
        remaining_amount = max(goal.required_amount - current_amount, 0)
        remaining_days = (goal.target_date - today).days
        if remaining_days > 0:
            body += f"\n목표일까지 D-{remaining_days}, 이제 {format_won(remaining_amount)}만 더 모으면 돼요."
    return f"[Nestlio] 우리 부부 목표 달성 축하 - {goal.name} {milestone}%", body


def savings_pace_reminder_message(planned: Decimal, remaining: Decimal, streak: int) -> tuple[str, str]:
    body = f"이번 달 저축·투자 계획 {format_won(planned)} 중 {format_won(remaining)}이 남았어요. 월말 전에 함께 채워봐요!"
    if streak > 0:
        body += f" 지금까지 {streak}개월 연속 달성 중이에요."
    return "[Nestlio] 이번 달 저축 계획까지 조금 남았어요", body


def settlement_reminder_message(message: str, link: str) -> tuple[str, str]:
    """(제목, 본문) — 지난달 부부 정산이 아직 남았을 때(`settlement_service.pending_message`)."""
    return "[Nestlio] 지난달 부부 정산이 남았어요", f"{message}\n가계부에서 정산하기: {link}"


def settlement_ledger_link(base_url: str, year_month: str) -> str:
    """그 달 가계부를 열고 정산 창을 띄우는 링크 — 프론트 `useLedgerDeepLinks`의 `?settlement=`."""
    return f"{base_url.rstrip('/')}/transactions?settlement={year_month}"


def _settlement_section(message: str | None) -> str:
    if not message:
        return ""
    return _section_title("부부 정산") + f'<div style="font-size:13px; color:{_TEXT};">{_esc(message)}</div>'


def deduction_review_link(base_url: str) -> str:
    """절감 점검 › 연말정산 — 프론트 `savingsReviewLink("연말정산")`."""
    return f"{base_url.rstrip('/')}/review?tab={quote('연말정산')}"


def deduction_deadline_message(days_left: int, pension: list, subscription: list, link: str) -> tuple[str, str, str]:
    """연말 공제 마감 알림의 (제목, 메일 본문, 알림함 문구). `pension`·`subscription`은 deduction_deadline_service.remaining."""
    title = f"연말 공제 마감이 {days_left}일 남았어요" if days_left > 0 else "연말 공제 마감이 오늘이에요"
    lines = []
    for p in pension:
        gain = "공제 한도를 다 채워요" if p.extra_refund is None else f"세금을 약 {format_won(p.extra_refund)} 더 돌려받아요"
        where = ""
        if p.pension_room <= 0:
            where = " IRP에 넣어야 해요."
        elif p.pension_room < p.room:
            where = f" 연금저축은 {format_won(p.pension_room)}까지, 나머지는 IRP예요."
        lines.append(f"{p.name}: 연금저축·IRP에 {format_won(p.room)} 더 넣으면 {gain}.{where}")
    for s in subscription:
        lines.append(
            f"{s.name}: 청약저축에 {format_won(s.room)} 더 넣으면 소득공제가 {format_won(s.extra_deduction)} 늘어요(무주택 세대만)."
        )
    tail = "12월 31일까지 넣은 돈만 인정돼요. 오래 묶어 둘 수 있는 돈만 넣어 주세요."
    detail = f"{title}. {' '.join(lines)} {tail}"
    body = "\n".join([f"{title}.", "", *lines, "", tail, "", f"연말정산 점검 보기: {link}"])
    return f"[가계부] {title}", body, detail


def insurance_review_link(base_url: str) -> str:
    """절감 점검 › 보험 — 프론트 `savingsReviewLink("보험")`."""
    return f"{base_url.rstrip('/')}/review?tab={quote('보험')}"


def insurance_renewal_message(name: str, renewal_date: date, days_left: int, is_auto: bool, link: str) -> tuple[str, str, str]:
    """보험 갱신 알림의 (제목, 메일 본문, 알림함 문구)."""
    when = "오늘이에요" if days_left == 0 else f"{days_left}일 남았어요"
    advice = (
        "갱신 전에 다이렉트 보험 견적과 할인 특약을 비교해 보세요."
        if is_auto
        else "갱신 보험료 안내를 받으면 같은 보장의 비갱신형과 비교해 보세요."
    )
    detail = f"{name} 갱신이 {when}({renewal_date.month}월 {renewal_date.day}일). {advice}"
    return f"[가계부] {name} 갱신이 {when}", f"{detail}\n\n보험 점검 보기: {link}", detail


def recurring_reminder_message(
    name: str,
    type_: str,
    amount: Decimal,
    amount_varies: bool,
    post_date: date,
    days_left: int,
    account_name: str | None,
    paid_by_card: bool = False,
) -> tuple[str, str, str]:
    """반복 내역 미리 알림의 (제목, 메일 본문, 알림함 문구) — 메일은 보내지 않지만 다른 알림과 모양을 맞춘다."""
    money = f"약 {format_won(amount)}" if amount_varies else format_won(amount)
    when = f"{days_left}일 뒤({post_date.month}월 {post_date.day}일)"
    if type_ == "income":
        where = f"{account_name}에 들어와요" if account_name else "들어올 예정이에요"
        tail = ""
    elif paid_by_card:
        where, tail = "카드로 나가요", ""
    else:
        where = f"{account_name}에서 나가요" if account_name else "나갈 예정이에요"
        tail = " 통장 잔액을 확인해 두세요." if account_name else ""
    detail = f"{name} {money}이 {when} {where}.{tail}"
    return f"[가계부] {name} {when}", detail, detail


def savings_section_link(base_url: str) -> str:
    """자산 › 저축·투자 — 프론트 `accountsSectionLink("저축·투자")`."""
    return f"{base_url.rstrip('/')}/accounts?section={quote('저축·투자')}"


def savings_maturity_message(
    name: str, maturity_date: date, days_left: int, total_after_tax: Decimal | None, link: str
) -> tuple[str, str, str]:
    """예적금 만기 알림의 (제목, 메일 본문, 알림함 문구)."""
    when = f"{maturity_date.month}월 {maturity_date.day}일"
    if days_left > 0:
        title = f"{name} 만기가 {days_left}일 남았어요"
        advice = "만기 뒤에는 이자가 크게 줄어요. 다시 맡길 곳을 미리 정해 두세요."
    else:
        title = f"{name} 만기가 됐어요"
        advice = "다시 맡겼으면 만기일을 새로 넣고, 찾았으면 상품을 비활성화해 주세요."
    amount = f" 받을 돈은 세후 약 {format_won(total_after_tax)}(추정)이에요." if total_after_tax is not None else ""
    detail = f"{title}({when}).{amount} {advice}"
    return f"[가계부] {title}", f"{detail}\n\n저축·투자 보기: {link}", detail


def loans_section_link(base_url: str) -> str:
    """자산 › 대출 — 프론트 `accountsSectionLink("대출")`."""
    return f"{base_url.rstrip('/')}/accounts?section={quote('대출')}"


def loan_maturity_message(
    name: str, maturity_month: date, months_left: int, balance: Decimal, link: str
) -> tuple[str, str, str]:
    """대출 만기 알림의 (제목, 메일 본문, 알림함 문구). 만기는 달까지만 안다."""
    title = f"{name} 만기가 {months_left}개월 남았어요" if months_left > 0 else f"{name} 만기가 이번 달이에요"
    detail = (
        f"{title}({maturity_month.year}년 {maturity_month.month}월). 지금 잔액은 {format_won(balance)}이에요. "
        "연장할지, 갚을 돈을 어떻게 마련할지 은행에 미리 확인해 주세요. 연장했으면 대출기간을 고쳐 주세요."
    )
    return f"[가계부] {title}", f"{detail}\n\n대출 보기: {link}", detail


def accounts_section_link(base_url: str) -> str:
    """자산 › 계좌 — 프론트 `accountsSectionLink("계좌")`."""
    return f"{base_url.rstrip('/')}/accounts?section={quote('계좌')}"


def low_balance_message(row: dict, link: str) -> tuple[str, str, str]:
    """통장 잔액 부족 알림의 (제목, 메일 본문, 알림함 문구). `row`는 `balance_forecast_service.build`의 한 줄."""
    on = row["short_on"]
    title = f"{row['account_name']} 잔액이 {on.month}월 {on.day}일에 {format_won(row['short_by'])} 모자랄 수 있어요"
    more = f" 외 {row['outgoing_count'] - 1}건" if row["outgoing_count"] > 1 else ""
    detail = (
        f"{title}. 일주일 안에 나갈 돈이 {format_won(row['outgoing_total'])}({row['largest_outgoing_name']}{more})인데 "
        f"앱 잔액은 {format_won(row['balance'])}이에요. 미리 옮겨 두거나, 실제 잔액과 다르면 앱 잔액을 맞춰 주세요."
    )
    return f"[가계부] {title}", f"{detail}\n\n계좌 보기: {link}", detail


def recurring_manage_link(base_url: str) -> str:
    """가계부의 반복 내역 관리 시트 — 프론트 `recurringManageLink`."""
    return f"{base_url.rstrip('/')}/transactions?recurring=manage"


def loan_paid_off_message(loan_name: str, recurring_names: list[str], link: str) -> tuple[str, str, str]:
    """다 갚은 대출에 상환 반복거래가 남았을 때의 (제목, 메일 본문, 알림함 문구)."""
    title = f"{loan_name} 잔액이 0원이 됐어요"
    names = ", ".join(f"'{name}'" for name in recurring_names)
    detail = (
        f"{title}. 다 갚았으면 상환 반복 내역 {names}을(를) 꺼 주세요. 그대로 두면 매번 지출로 기록돼요. "
        "아직 남았으면 대출 잔액을 고쳐 주세요."
    )
    return f"[가계부] {title}", f"{detail}\n\n반복 내역 관리: {link}", detail


def year_review_link(base_url: str, year: int) -> str:
    """그해 연말 부부 결산 화면 — 프론트 `yearReviewLink`."""
    return f"{base_url.rstrip('/')}/year-review?year={year}"


def annual_plan_link(base_url: str, year: int) -> str:
    """그해 계획 › 연간(비어 있으면 새해 마법사) — 프론트 `annualPlanLink`."""
    return f"{base_url.rstrip('/')}/plan?view={quote('연간')}&year={year}"


def _signed_won(amount: Decimal) -> str:
    return ("+" if amount > 0 else "") + format_won(amount)


def year_review_compare_line(r: dict) -> str | None:
    """지난해(같은 기간) 대비 한 줄 — 수입·지출 증감과 저축률 변화. 지난해 기록이 없으면 None."""
    prev = r.get("previous_year")
    if not prev:
        return None
    totals = r["totals"]
    line = (
        f"지난해 대비 수입 {_signed_won(totals['income'] - prev['income'])} · "
        f"지출 {_signed_won(totals['expense'] - prev['expense'])}"
    )
    if prev["savings_rate_pct"] is not None and r["savings_rate_pct"] is not None:
        line += f" · 저축률 {prev['savings_rate_pct']}% → {r['savings_rate_pct']}%"
    return line


def _year_review_highlights(r: dict) -> list[str]:
    """연말 결산의 한 줄 요약들 — 텍스트 본문과 HTML이 같은 문장을 쓴다(없는 항목은 빠진다)."""
    lines = []
    compare = year_review_compare_line(r)
    if compare:
        lines.append(compare)
    if r["savings_investment"] > 0:
        lines.append(f"저축·투자로 넣은 돈 {format_won(r['savings_investment'])}")
    biggest = r["biggest_expense_month"]
    if biggest:
        month = int(biggest["year_month"][5:7])
        line = f"가장 많이 쓴 달은 {month}월({format_won(biggest['expense'])})"
        if r["monthly_average_expense"] is not None:
            line += f", 한 달 평균 {format_won(r['monthly_average_expense'])}"
        lines.append(line)
    plan = r.get("plan")
    if plan and plan["over_categories"]:
        lines.append(
            "계획보다 많이 쓴 카테고리: "
            + ", ".join(f"{c['name']} +{format_won(c['actual'] - c['budget'])}" for c in plan["over_categories"])
        )
    if r["top_tags"]:
        lines.append("많이 쓴 태그: " + ", ".join(f"#{t['name']} {format_won(t['expense'])}" for t in r["top_tags"]))
    if r["goals_achieved"]:
        names = ", ".join(g["name"] for g in r["goals_achieved"])
        lines.append(f"함께 이룬 목표 {len(r['goals_achieved'])}개: {names}")
    nw = r["net_worth"]
    if nw:
        sign = "+" if nw["change"] > 0 else ""
        lines.append(
            f"순자산 {format_won(nw['start'])}({nw['start_date']}) → {format_won(nw['end'])}({nw['end_date']}), "
            f"{sign}{format_won(nw['change'])}"
        )
    if r["settled_months"]:
        lines.append(f"부부 정산 {r['settled_months']}번, 보낸 돈 {format_won(r['settled_total'])}")
    return lines


def _year_review_people(r: dict) -> list[tuple[str, str]]:
    """(이름, "수입 · 지출 · 저축·투자") — 사람 먼저, 공통은 지출만. 기록이 없는 줄은 뺀다."""
    rows = []
    for o in sorted(r["owner_totals"], key=lambda o: o["owner_user_id"] is None):
        if o["owner_user_id"] is None:
            if o["expense"] != 0:
                rows.append(("공통 지출", format_won(o["expense"])))
            continue
        if o["income"] == 0 and o["expense"] == 0 and o["savings_investment"] == 0:
            continue
        rows.append((
            o["display_name"],
            f"수입 {format_won(o['income'])} · 지출 {format_won(o['expense'])} · 저축·투자 {format_won(o['savings_investment'])}",
        ))
    return rows


def year_review_message(r: dict, link: str, plan_link: str | None = None) -> tuple[str, str, str]:
    """(제목, 텍스트 본문, HTML 본문) — 연말 부부 결산(`year_review_service.build` 결과). `plan_link`를 주면(새해 연간계획이
    아직 비어 있을 때) 새해 계획 세우기로 이어 준다."""
    year, totals = r["year"], r["totals"]
    headline = (
        f"수입 {format_won(totals['income'])} · 지출 {format_won(totals['expense'])} · "
        f"남긴 돈 {format_won(totals['savings'])}"
    )
    if r["savings_rate_pct"] is not None:
        headline += f" (수입의 {r['savings_rate_pct']}%)"
    people = _year_review_people(r)
    highlights = _year_review_highlights(r)

    lines = [f"{year}년 부부 결산", "", headline]
    if people:
        lines += ["", "각자 한 해:"] + [f"  - {name}: {value}" for name, value in people]
    if r["top_categories"]:
        lines += ["", "많이 쓴 카테고리:"] + [
            f"  - {row['name']}: {format_won(row['amount'])}" for row in r["top_categories"]
        ]
    if highlights:
        lines += [""] + highlights
    lines += ["", f"결산 화면에서 함께 보기: {link}"]
    if plan_link:
        lines += [f"{year + 1}년 계획이 아직 비어 있어요 — 계획 세우기: {plan_link}"]
    body = "\n".join(lines)

    html_body = _stat_row(totals["income"], totals["expense"], totals["savings"])
    if r["savings_rate_pct"] is not None:
        html_body += (
            f'<div style="margin-top:10px; font-size:13px; color:{_TEXT};">'
            f"수입의 {_esc(r['savings_rate_pct'])}%를 남겼어요</div>"
        )
    if people:
        rows = "".join(
            f'<tr><td style="padding:6px 0; font-size:13px; color:{_TEXT};">{_esc(name)}</td>'
            f'<td align="right" style="padding:6px 0; font-size:13px; color:{_TEXT};">{_esc(value)}</td></tr>'
            for name, value in people
        )
        html_body += _section_title("각자 한 해") + (
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'
        )
    if r["top_categories"]:
        html_body += _section_title("많이 쓴 카테고리") + _category_bars(r["top_categories"])
    if highlights:
        items = "".join(
            f'<div style="font-size:13px; color:{_TEXT}; line-height:1.7;">· {_esc(line)}</div>' for line in highlights
        )
        html_body += _section_title("한 해를 돌아보면") + items
    buttons = [("결산 화면에서 함께 보기", link)]
    if plan_link:
        buttons.append((f"{year + 1}년 계획 세우기", plan_link))
    html_body += _link_buttons(buttons, title="함께 돌아보기")
    html_doc = _shell(headline, f"{year}년 부부 결산", f"{year}-01-01 ~ {year}-12-31", html_body)
    return f"[Nestlio] {year}년 부부 결산", body, html_doc


def invite_message(accept_url: str, expiry_days: int) -> tuple[str, str]:
    body = (
        "nestlio에 배우자로 초대되었습니다.\n\n"
        f"아래 링크에서 계정을 만들어주세요 ({expiry_days}일 이내 유효):\n{accept_url}"
    )
    return "[Nestlio] 배우자 초대", body


def app_error_message(source: str, error_type: str, message: str, count: int, at: datetime) -> tuple[str, str]:
    """(제목, 본문) — 처리 안 된 서버 오류나 실패한 예약 작업(`error_event_service`). 같은 오류는 하루 한 번만."""
    where = f"자동 작업 {source.removeprefix('job:')}" if source.startswith("job:") else source
    body = (
        f"앱에서 오류가 났어요. 설정 › 데이터 지키기 › 최근 오류에서 다시 볼 수 있어요.\n\n"
        f"위치: {where}\n"
        f"오류: {error_type}{f' — {message}' if message else ''}\n"
        f"시각: {at:%Y-%m-%d %H:%M} (지금까지 {count}번)"
    )
    return f"[Nestlio] 앱 오류 - {error_type}", body


TODO_PRIORITY_LABEL = {"urgent": "긴급", "high": "높음", "normal": "보통", "low": "낮음"}


def todo_summary_text(todo, header: str) -> str:
    """배우자 할일 알림 본문. header는 "새 할일이 등록되었습니다" 같은 행위 문구."""
    lines = [header, todo.title, f"담당: {todo.assignee.display_name if todo.assignee else '공동'}"]
    if todo.priority != "normal":
        lines.append(f"우선순위: {TODO_PRIORITY_LABEL.get(todo.priority, todo.priority)}")
    if todo.each_completes:
        lines.append("두 사람이 각자 완료해야 하는 할일이에요.")
    if todo.due_date:
        lines.append(f"기한: {todo.due_date.isoformat()}")
    if todo.memo:
        lines.append("")
        lines.append(todo.memo)
    return "\n".join(lines)


def event_summary_text(event, when: datetime, header: str | None = None) -> str:
    """일정 리마인더·배우자 일정 알림 본문. header는 "새 일정이 등록되었습니다" 같은 행위 문구."""
    lines = [header] if header else []
    lines.append(event.title)
    lines.append(f"일시: {when.strftime('%Y-%m-%d %H:%M')}")
    if event.location:
        lines.append(f"장소: {event.location}")
    if event.description:
        lines.append("")
        lines.append(event.description)
    return "\n".join(lines)
