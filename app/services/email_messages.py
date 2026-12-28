"""알림 한 줄 문구(제목·메일 본문·알림함 문구)와 메일·알림함이 가리키는 화면 링크.

요약 메일 HTML 조립은 `email_templates`에 있다. 이 모듈은 다른 서비스를 import하지 않는 말단이다."""

from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from app.utils.money import format_won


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
    """(제목, 본문) — 챌린지는 100% 성공 한 번, 일반 목표는 25/50/75/100% 마일스톤마다. 무지출 챌린지의
    `current_amount`는 무지출 날 수다."""
    if goal.kind == "challenge" and goal.challenge_metric == "no_spend_days":
        body = (
            f'\U0001F389 "{goal.name}" 무지출 챌린지 성공! \U0001F389\n\n'
            f"생활비를 안 쓴 날 {goal.target_days}일을 두 분이 함께 채웠어요!\n\n"
            f"무지출 {int(current_amount)}일 / 목표 {goal.target_days}일"
        )
        return f"[Nestlio] 챌린지 성공 - {goal.name}", body
    if goal.kind == "challenge" and goal.challenge_metric == "category_cap":
        body = (
            f'\U0001F389 "{goal.name}" 지출 상한 챌린지 성공! \U0001F389\n\n'
            f"상한 {format_won(goal.required_amount)}을 넘기지 않고 기간을 마쳤어요!\n\n"
            f"쓴 돈 {format_won(current_amount)} / 상한 {format_won(goal.required_amount)}"
        )
        return f"[Nestlio] 챌린지 성공 - {goal.name}", body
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


def cap_challenge_alert_message(goal, spent: Decimal, exceeded: bool) -> str:
    """지출 상한 챌린지 경고 한 줄(알림함) — 상한의 80%를 넘었을 때와 상한을 넘었을 때."""
    cap = goal.required_amount
    if exceeded:
        return (
            f'"{goal.name}" 챌린지 상한을 넘었어요 — 쓴 돈 {format_won(spent)} / 상한 {format_won(cap)} '
            f"({format_won(spent - cap)} 넘음)"
        )
    return (
        f'"{goal.name}" 챌린지 상한의 {spent / cap * 100:.0f}%를 썼어요 — '
        f"남은 여유 {format_won(cap - spent)} (쓴 돈 {format_won(spent)} / 상한 {format_won(cap)})"
    )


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


def gift_event_upcoming_message(
    person_name: str,
    occasion: str,
    days_left: int,
    last_received: Decimal | None,
    last_given: Decimal | None,
) -> tuple[str, str, str]:
    """경조사 전날 알림의 (제목, 메일 본문, 알림함 문구) — 메일은 보내지 않지만 다른 알림과 모양을 맞춘다. 그 사람에게
    지난번 받은 돈을, 받은 적이 없으면 낸 돈을 함께 적는다."""
    if last_received is not None:
        hint = f"지난번 받은 돈 {format_won(last_received)}"
    elif last_given is not None:
        hint = f"받은 기록은 없고 지난번 낸 돈 {format_won(last_given)}"
    else:
        hint = "처음 주고받는 분이에요"
    when = "오늘" if days_left <= 0 else "내일"
    detail = f"{when} {person_name} {occasion} — {hint}"
    return f"[가계부] {when} {person_name} {occasion}", detail, detail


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


def transaction_question_link(base_url: str, question_id: int) -> str:
    """가계부에서 그 질문을 연다 — 프론트 가계부의 `?question=`."""
    return f"{base_url.rstrip('/')}/transactions?question={question_id}"


def transaction_line(tx) -> str:
    """질문 알림에 붙이는 거래 한 줄 — "12/3 마트 52,000원"."""
    what = tx.description or tx.category.name
    return f"{tx.transaction_date.month}/{tx.transaction_date.day} {what} {format_won(abs(tx.amount))}"


def transaction_question_message(asker: str, tx, question: str, link: str) -> tuple[str, str]:
    """(제목, 본문) — 배우자가 가계부 내역 하나를 물었을 때."""
    body = f"{asker}님이 가계부 내역을 물어봤어요.\n\n{transaction_line(tx)}\n질문: {question}\n\n답하기: {link}"
    return f"[Nestlio] {asker}님이 물어봤어요: {question}", body


def transaction_answer_message(answerer: str, tx, question: str, answer: str, link: str) -> tuple[str, str]:
    """(제목, 본문) — 물어본 내역에 배우자가 답했을 때."""
    body = (
        f"{answerer}님이 물어본 내역에 답했어요.\n\n{transaction_line(tx)}\n질문: {question}\n답: {answer}"
        f"\n\n가계부에서 보기: {link}"
    )
    return f"[Nestlio] {answerer}님이 답했어요: {answer}", body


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


def wish_item_added_message(actor_name: str, item) -> str:
    """함께 사기 목록에 올렸을 때 배우자 알림함 문구."""
    return f"{actor_name}님이 함께 사기 목록에 올렸어요: {item.name} {format_won(item.price)} — 좋아요나 다시 생각해요를 남겨 주세요"


WISH_VOTE_PHRASE = {"like": "좋아요를 남겼어요", "rethink": "다시 생각해 보자고 했어요"}


def wish_item_vote_message(actor_name: str, item, vote: str) -> str:
    """함께 사기 의견을 남겼을 때 올린 사람 알림함 문구."""
    return f"{actor_name}님이 '{item.name}'에 {WISH_VOTE_PHRASE[vote]}"
