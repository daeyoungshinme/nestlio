"""연금계좌 세액공제 기준 — 귀속연도별 표(소득세법 제59조의3 제1항).

표에 없는 해는 계산하지 않고 "기준 미등록"으로 답한다(card_deduction과 같은 이유). 해가 바뀌면 법 본문을 다시 확인하고
한 줄을 추가한다.

출처(2026-12-12 확인): https://casenote.kr/법령/소득세법/제59조의3 (2022-12-31 개정, 2023-01-01 시행분부터 이 한도·비율).
총급여 기준은 **근로소득만 있는 사람**의 것이다 — 다른 종합소득이 있으면 종합소득금액 4,500만원으로 갈린다.
ISA 만기 전환액의 추가 한도(같은 조 제3·4항)는 가계부에서 구분할 수 없어 넣지 않았다."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PensionCreditRule:
    pension_limit: Decimal  # 연금저축만의 한도
    total_limit: Decimal  # 연금저축(한도 안) + IRP 합산 한도
    salary_boundary: Decimal  # 이 금액 **이하**면 rate_low
    rate_low: Decimal
    rate_high: Decimal


_SINCE_2023 = PensionCreditRule(
    pension_limit=Decimal("6000000"),
    total_limit=Decimal("9000000"),
    salary_boundary=Decimal("55000000"),
    rate_low=Decimal("0.15"),
    rate_high=Decimal("0.12"),
)

PENSION_CREDIT_RULES: dict[int, PensionCreditRule] = {2025: _SINCE_2023, 2026: _SINCE_2023}

# 소득세가 줄면 지방소득세도 그 10%만큼 준다 — 돌려받는 돈은 공제율의 1.1배(16.5%·13.2%)
LOCAL_TAX_MULTIPLIER = Decimal("1.1")
