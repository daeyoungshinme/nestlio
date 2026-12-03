"""연말정산 신용카드 등 소득공제 기준 — 귀속연도별 표(조세특례제한법 제126조의2).

표에 없는 해는 계산하지 않고 "기준 미등록"으로 답한다 — 세법은 해마다 바뀌므로 지난해 숫자를 그대로 쓰지 않는다.
해가 바뀌면 법 본문을 다시 확인하고 한 줄을 추가한다.

2026년 귀속 출처(2026-12-03 확인): https://casenote.kr/법령/조세특례제한법/제126조의2 (법률 제21223호, 2026-01-01 시행).
전통시장·대중교통(40%)·문화체육 공제율과 그 추가한도는 가계부에서 구분할 수 없어 넣지 않았다(실제 공제가 더 클 수 있다)."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CardDeductionRule:
    threshold_rate: Decimal  # 총급여 중 이 비율을 넘게 쓴 돈부터 공제
    credit_rate: Decimal
    debit_rate: Decimal  # 직불(체크)카드·현금영수증
    salary_boundary: Decimal  # 이 금액 **이하**면 limits_low
    # 기본공제 한도 — 자녀 0명, 1명, 2명 이상
    limits_low: tuple[Decimal, Decimal, Decimal]
    limits_high: tuple[Decimal, Decimal, Decimal]


CARD_DEDUCTION_RULES: dict[int, CardDeductionRule] = {
    2026: CardDeductionRule(
        threshold_rate=Decimal("0.25"),
        credit_rate=Decimal("0.15"),
        debit_rate=Decimal("0.30"),
        salary_boundary=Decimal("70000000"),
        limits_low=(Decimal("3000000"), Decimal("3500000"), Decimal("4000000")),
        limits_high=(Decimal("2500000"), Decimal("2750000"), Decimal("3000000")),
    ),
}

# 설정에서 받는 자녀 수 상한(한도는 2명 이상이면 같다)
MAX_CHILDREN = 10

# 카드로 내도 공제에서 빠지는 지출로 **추정**하는 카테고리 이름(세금·공과금·통신). 보험·주거·대출은 서비스가 따로 본다.
# 시행령 제121조의2 제6항 원문은 아직 대조하지 못했다 — 그래서 뺀 카테고리와 금액을 화면에 모두 보여준다.
EXCLUDED_NAME_KEYWORDS = ("세금", "자동차세", "재산세", "공과금", "준조세", "통신")
EXCLUDED_BENCHMARK_GROUPS = frozenset({"communication"})
