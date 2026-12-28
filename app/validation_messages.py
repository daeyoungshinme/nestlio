"""입력 검증 오류(422)의 문구를 한국어로 바꾼다.

pydantic 기본 문구는 영어("Input should be less than 10000000000")이고, 스키마에서 직접 던진 `ValueError`도
"Value error, " 접두어가 붙는다. 화면(`frontend/src/utils/error.ts`)은 `detail[].msg`를 그대로 토스트에 띄우므로
응답을 만들 때 msg만 바꾸고 `type`·`loc`은 그대로 둔다(테스트·화면이 type으로 판단하는 곳이 있어도 깨지지 않게).

범위·형식 같은 기본 문구는 어느 칸 이야기인지 없으므로 `FIELD_LABELS`에 있는 칸이면 "이자율: " 같은 화면 이름을 앞에 붙인다.
표에 없는 칸(id 등)은 영어 이름을 보이지 않도록 붙이지 않고, 스키마가 직접 쓴 문구(`value_error`)는 이미 칸을 말하므로 그대로 둔다.
"""

from decimal import Decimal
from typing import Any

FALLBACK_MESSAGE = "입력값을 확인해 주세요."
_CUSTOM_PREFIXES = ("Value error, ", "Assertion failed, ")
_FORMAT_TYPES = {
    "int_parsing",
    "int_from_float",
    "int_type",
    "float_parsing",
    "float_type",
    "decimal_parsing",
    "decimal_type",
    "bool_parsing",
    "bool_type",
    "date_parsing",
    "date_from_datetime_parsing",
    "date_type",
    "datetime_parsing",
    "datetime_from_date_parsing",
    "datetime_type",
    "uuid_parsing",
    "uuid_type",
    "string_type",
    "list_type",
    "dict_type",
    "model_type",
    "model_attributes_type",
    "json_invalid",
    "time_parsing",
}


# 입력 칸 이름 → 화면 이름. loc의 마지막 문자열(목록 안 칸이면 그 칸)로 찾는다 — 같은 이름은 화면에서도 같은 뜻으로 쓴다.
FIELD_LABELS: dict[str, str] = {
    # 공통
    "name": "이름",
    "display_name": "표시 이름",
    "title": "제목",
    "description": "설명",
    "memo": "메모",
    "body": "질문",
    "answer": "답",
    "person_name": "이름",
    "relation": "관계",
    "direction": "낸 돈·받은 돈",
    "event_kind": "행사",
    "gift_person_name": "경조사 이름",
    "gift_event_kind": "경조사 행사",
    "side_user_id": "누구 쪽 손님",
    "message": "메시지",
    "location": "장소",
    "color": "색",
    "emoji": "이모지",
    "email": "이메일",
    "emails": "받는 사람 이메일",
    "priority": "우선순위",
    "sort_order": "순서",
    "type": "구분",
    "kind": "종류",
    "role": "용도",
    "tags": "태그",
    "q": "검색어",
    # 금액·잔액
    "amount": "금액",
    "foreign_currency": "외화 통화",
    "foreign_amount": "외화 금액",
    "total_amount": "총액",
    "original_amount": "원래 금액",
    "budget_amount": "예산",
    "balance": "잔액",
    "current_balance": "현재 잔액",
    "initial_balance": "시작 잔액",
    "actual_balance": "실제 잔액",
    "target_amount": "월 금액",
    "achieved_amount": "달성액",
    "required_amount": "목표 금액",
    "category_ids": "카테고리",
    "target_days": "목표 날 수",
    "current_amount": "진행 금액",
    "monthly_saving_amount": "월 저축액",
    "monthly_target": "월 실적 목표",
    "monthly_payment": "월 납입액",
    "principal_amount": "대출 원금",
    "premium": "보험료",
    "premium_amount": "보험료",
    "coverage_amount": "보장 금액",
    "salary": "총급여",
    "credit": "신용카드",
    "debit_cash": "체크카드·현금영수증",
    "medical": "의료비",
    "pension": "연금저축·IRP",
    "min_amount": "최소 금액",
    "max_amount": "최대 금액",
    "extra_monthly": "매달 더 갚을 금액",
    # 비율·숫자
    "pct": "비율",
    "interest_rate": "이자율",
    "expected_annual_return_pct": "기대 수익률",
    "term_months": "대출기간",
    "grace_months": "거치 기간",
    "target_age": "목표 나이",
    "children": "자녀 수",
    "months": "개월 수",
    "limit": "개수",
    "reminder_days_before": "미리 알림",
    "reminder_minutes_before": "미리 알림",
    "days_of_month": "매달 적을 날짜",
    "emergency_fund_min_months": "비상금 최소 개월",
    "emergency_fund_target_months": "비상금 목표 개월",
    "big_expense_multiplier": "큰 지출 배수",
    "big_expense_min_amount": "큰 지출 최소 금액",
    "big_expense_no_history_amount": "기록이 적을 때 큰 지출 금액",
    # 날짜·기간
    "transaction_date": "날짜",
    "event_date": "날짜",
    "occurrence_date": "날짜",
    "due_date": "기한",
    "start_date": "시작일",
    "end_date": "종료일",
    "target_date": "목표일",
    "start_at": "시작 시각",
    "end_at": "종료 시각",
    "recurrence_end_date": "반복 종료일",
    "opened_on": "가입일",
    "maturity_date": "만기일",
    "next_renewal_date": "갱신일",
    "payment_end_date": "납입 종료일",
    "coverage_end_date": "보장 종료일",
    "origination_year_month": "대출연월",
    "start_month": "시작 월",
    "end_month": "종료 월",
    "start_year_month": "시작 월",
    "year_month": "달",
    "year": "연도",
    "date_from": "시작일",
    "date_to": "종료일",
    # 고르는 칸
    "frequency": "반복 주기",
    "holiday_rule": "주말·공휴일 처리",
    "payment_method": "결제수단",
    "repayment_method": "상환 방식",
    "payment_frequency": "납입 주기",
    "product_type": "상품 유형",
    "account_type": "계좌 유형",
    "card_type": "카드 유형",
    "policy_type": "보험 유형",
    "pension_type": "연금 유형",
    "deposit_kind": "예금·적금",
    "insurer": "보험사",
    "insured_name": "피보험자",
    # 보험 적정 기준
    "cancer": "암 진단",
    "stroke": "뇌혈관 질환",
    "heart": "심장 질환",
    "hospitalization": "입원",
    "death": "사망",
    "disability": "후유장해",
    # 함께 사기
    "price": "가격",
    "url": "링크",
    "bought_at": "산 날",
}
_NO_LABEL_TYPES = {"value_error", "assertion_error"}


def _field_label(loc: Any) -> str | None:
    for part in reversed(loc or ()):
        if isinstance(part, str):
            return FIELD_LABELS.get(part)
    return None


def _num(value: Any) -> str:
    """경계값을 읽기 쉽게 — 10000000000 → "10,000,000,000", 정수로 떨어지는 Decimal은 소수점 없이."""
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return str(value)
    if number == number.to_integral_value():
        return f"{int(number):,}"
    return f"{number:,f}".rstrip("0")


def korean_message(error: dict) -> str:
    error_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    msg = error.get("msg", "")
    if error_type in ("value_error", "assertion_error"):
        for prefix in _CUSTOM_PREFIXES:
            if msg.startswith(prefix):
                return msg[len(prefix) :]
        return msg or FALLBACK_MESSAGE
    if error_type == "greater_than_equal":
        return f"{_num(ctx.get('ge'))} 이상으로 적어 주세요."
    if error_type == "greater_than":
        return f"{_num(ctx.get('gt'))}보다 크게 적어 주세요."
    if error_type == "less_than_equal":
        return f"{_num(ctx.get('le'))} 이하로 적어 주세요."
    if error_type == "less_than":
        return f"{_num(ctx.get('lt'))}보다 작게 적어 주세요."
    if error_type == "string_too_long":
        return f"{_num(ctx.get('max_length'))}자까지 적을 수 있어요."
    if error_type == "string_too_short":
        min_length = ctx.get("min_length")
        return "비어 있으면 안 돼요." if min_length in (None, 1) else f"{_num(min_length)}자 이상 적어 주세요."
    if error_type == "too_long":
        return f"{_num(ctx.get('max_length'))}개까지 고를 수 있어요."
    if error_type == "too_short":
        return f"{_num(ctx.get('min_length'))}개 이상 골라 주세요."
    if error_type in ("decimal_max_places", "decimal_max_digits", "decimal_whole_digits"):
        return "숫자가 너무 길어요. 자릿수를 확인해 주세요."
    if error_type == "missing":
        return "꼭 넣어야 하는 값이 빠졌어요."
    if error_type in ("literal_error", "enum"):
        return "고를 수 없는 값이에요."
    if error_type in ("extra_forbidden",):
        return "알 수 없는 값이 들어 있어요."
    if error_type in _FORMAT_TYPES:
        return "형식이 맞지 않아요."
    return FALLBACK_MESSAGE


def _row_label(loc: Any) -> str | None:
    """붙여넣은 명단처럼 줄로 받는 목록(`rows`)이면 몇 번째 줄인지 — 화면이 줄 번호로 찾는다."""
    parts = list(loc or ())
    for key, index in zip(parts, parts[1:], strict=False):
        if key == "rows" and isinstance(index, int):
            return f"{index + 1}번째 줄"
    return None


def labeled_message(error: dict) -> str:
    """`korean_message` 앞에 칸의 화면 이름을 붙인다("이자율: 100보다 작게 적어 주세요."). 줄 목록이면 줄 번호도
    ("3번째 줄 금액: …")."""
    message = korean_message(error)
    label = None if error.get("type") in _NO_LABEL_TYPES else _field_label(error.get("loc"))
    row = _row_label(error.get("loc"))
    prefix = " ".join(part for part in (row, label) if part)
    return f"{prefix}: {message}" if prefix else message


def translate_errors(errors: list[dict]) -> list[dict]:
    return [{**error, "msg": labeled_message(error)} for error in errors]
