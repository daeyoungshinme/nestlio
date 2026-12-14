import re
from decimal import ROUND_FLOOR, Decimal

_WON = Decimal("1")


def whole_won(amount: Decimal, *, floor: bool = False) -> Decimal:
    """원화엔 소수점 단위가 없다 — 평균(합계/개월수)처럼 나눗셈으로 만든 금액을 원 단위로 반올림한다.
    소수가 남은 채로 제안값에 나가면 Numeric(12,2) 컬럼에 33333.33처럼 저장돼, 저장된 예산과 제안값이
    영원히 달라 "제안 적용" 박스가 사라지지 않는다. `floor`면 내림(나눠 쓰는 금액 — 곱해 되돌렸을 때 원금을 넘지 않게)."""
    return amount.quantize(_WON, rounding=ROUND_FLOOR) if floor else amount.quantize(_WON)


def monthly_equivalent(amount: Decimal, frequency: str, occurrences_per_month: int = 1) -> Decimal:
    """반복 금액(weekly/monthly/yearly)을 월 환산액으로. 월 여러 번(`days_of_month`)이면 occurrences_per_month로 곱한다."""
    if frequency == "weekly":
        return whole_won(amount * 52 / 12)
    if frequency == "yearly":
        return whole_won(amount / 12)
    return whole_won(amount * max(occurrences_per_month, 1))


def format_won(amount: Decimal | int) -> str:
    """메일·점검 문구용 "1,234원" — 원 단위로 반올림해 표시한다."""
    return f"{amount:,.0f}원"


_WON_DIGITS = re.compile(r"₩?\s*(\d{1,3}(?:,\d{3})+|\d+)\s*원?")
_WON_KOREAN = re.compile(r"(?:(\d{1,6}(?:\.\d{1,4})?)\s*만)?\s*(?:(\d)\s*천)?\s*원?")


def parse_won(text: str) -> Decimal | None:
    """사람이 적은 금액("35000", "35,000원", "3만5천", "3.5만원")을 원으로. 금액으로 읽히지 않거나 12자리를 넘으면 None."""
    text = text.strip()
    if match := _WON_DIGITS.fullmatch(text):
        digits = match.group(1).replace(",", "")
        return Decimal(digits) if len(digits) <= 12 else None
    match = _WON_KOREAN.fullmatch(text)
    if match is None or not any(match.groups()):
        return None
    man, cheon = match.groups()
    return Decimal(man or 0) * 10000 + Decimal(cheon or 0) * 1000
