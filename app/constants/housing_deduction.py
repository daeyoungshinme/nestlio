"""주택 관련 소득공제(주택청약종합저축 납입액·주택임차자금 차입금 원리금 상환액) 기준 — 귀속연도별 표.

표에 없는 해는 계산하지 않고 "기준 미등록"으로 답한다(card_deduction과 같은 이유). 해가 바뀌면 법 본문을 다시 확인하고
한 줄을 추가한다.

출처(2026-12-12 확인):
- 청약저축: https://casenote.kr/법령/조세특례제한법/제87조 (제2항 총급여·한도·공제율, 제5항 합산 한도)
- 전세대출: https://casenote.kr/법령/소득세법/제52조 (제4항 공제율, 합산 연 400만원)
청약저축의 총급여 기준은 전세대출에는 없다(개인에게 빌린 돈은 따로 총급여 5천만원 기준이 있으나 구분하지 않는다).
장기주택저당차입금 이자(같은 조 제5항)는 취득 시기·상환방식마다 한도가 달라 넣지 않았다."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class HousingDeductionRule:
    subscription_salary_limit: Decimal  # 총급여가 이 금액 **이하**여야 청약저축 공제
    subscription_paid_limit: Decimal  # 공제 대상으로 인정하는 청약저축 연 납입액
    rate: Decimal
    total_limit: Decimal  # 청약저축 + 전세대출 합산 **공제액** 한도


_SINCE_2024 = HousingDeductionRule(
    subscription_salary_limit=Decimal("70000000"),
    subscription_paid_limit=Decimal("3000000"),
    rate=Decimal("0.4"),
    total_limit=Decimal("4000000"),
)

HOUSING_DEDUCTION_RULES: dict[int, HousingDeductionRule] = {2025: _SINCE_2024, 2026: _SINCE_2024}
