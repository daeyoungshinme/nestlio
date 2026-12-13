"""의료비 세액공제 기준 — 귀속연도별 표(소득세법 제59조의4 제2항).

표에 없는 해는 계산하지 않고 "기준 미등록"으로 답한다(card_deduction과 같은 이유). 해가 바뀌면 법 본문을 다시 확인하고
한 줄을 추가한다.

출처(2026-12-13 확인): https://casenote.kr/법령/소득세법/제59조의4 (법률 제21223호, 2026-01-01 시행. 이 항은 2023-12-31 개정분).
난임시술(30%)·미숙아(20%)와 6세 이하·65세 이상·장애인의 한도 예외는 가계부에서 구분할 수 없어 넣지 않았다 — 실제 공제가
더 클 수 있다. 실손보험금으로 돌려받은 돈은 반대로 빼야 하는데 역시 알 수 없어 화면이 안내한다."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class MedicalCreditRule:
    threshold_rate: Decimal  # 총급여 중 이 비율을 넘게 쓴 돈부터 공제
    rate: Decimal
    family_limit: Decimal  # 본인이 아닌 가족 의료비로 인정하는 한도(문턱을 넘은 금액 기준). 본인 의료비는 한도가 없다


_SINCE_2024 = MedicalCreditRule(
    threshold_rate=Decimal("0.03"), rate=Decimal("0.15"), family_limit=Decimal("7000000")
)

MEDICAL_CREDIT_RULES: dict[int, MedicalCreditRule] = {2025: _SINCE_2024, 2026: _SINCE_2024}

# 의료비로 **추정**하는 카테고리 — 표준 그룹 "의료/건강"이거나 이름에 아래 낱말이 있으면. 그룹이 의료여도 운동·영양제·미용은
# 공제 대상이 아니라 뺀다. 추정이라 화면이 센 카테고리와 금액을 모두 보여 준다.
MEDICAL_BENCHMARK_GROUP = "healthcare"
MEDICAL_NAME_KEYWORDS = ("의료", "병원", "약국", "치과", "한의원")
NOT_MEDICAL_NAME_KEYWORDS = ("보험", "운동", "헬스", "필라테스", "요가", "영양제", "건강식품", "건강기능", "미용", "성형")
