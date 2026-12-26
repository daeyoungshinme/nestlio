---
paths:
  - "app/services/*coaching*.py"
  - "app/services/spending_review_service.py"
  - "app/services/card_deduction_service.py"
  - "app/services/tax_simplified_service.py"
  - "app/constants/card_deduction.py"
  - "app/services/insurance*_service.py"
  - "app/services/user_setting_service.py"
  - "app/services/dashboard_service.py"
  - "app/services/budget_service.py"
  - "app/services/savings_product_plan_service.py"
  - "app/constants/benchmark_groups.py"
  - "tests/**/*coaching*.py"
---

# 코칭·절감 점검·가구 설정값

## coaching_engine / savings_coaching_service

- DB 쓰기 없음. 대부분 순수 계산 함수(집계값 → `Insight`)라 파라미터화 테스트로 경계값을 촘촘히 검증한다(`tests/test_coaching_engine.py`). 새 룰도 같은 방식으로.
- `compute_insights` = 값 모으기(`build_context` → `CoachingContext`) + 규칙 실행(`run_rules`가 `RULES`를 차례로). 새 규칙은 순수 함수를 만들고, 필요한 값을 컨텍스트에 더한 뒤 `RULES`에 한 줄(순서 = 같은 심각도 안에서 보이는 순서). 달을 말하는 문구는 "이번달"을 박지 말고 `ctx.label`(`month_label` — 이번달/지난달/N월)을 넘긴다 — 회고·월간 메일은 지난달을 본다.
- 예외: `compute_insights`, `emergency_fund_context`, `compute_surplus_allocation`, `savings_pace_history`는 `db`를 받아 직접 조회까지 하는 DB-aware 래퍼다 — 순수 함수로 착각하지 않는다.
- 부부가 바꿀 수 있는 설정값(코칭 임계값 `coaching_settings_service`, 보험 적정 기준 `insurance_target_service`)은 `user_setting_service.get_overrides`/`set_overrides`(키 prefix + `settings` 기본값 폴백, 손상 값도 폴백)로 읽고 쓴다 — 새 설정 묶음도 같은 헬퍼로. `user_settings`는 가구 공유라 key당 한 행(`uq_user_settings_key`)이고 `user_id`는 마지막으로 저장한 사람이다. 심각도 정렬은 `app/constants/severity.severity_rank`, 문구의 금액 표기는 `app/utils/money.format_won`.
- 그룹 기반 규칙(벤치마크 인사이트·절감 점검 벤치마크·정기결제 후보 제외)은 `Category.benchmark_group`에 기댄다. 흔한 이름 → 그룹 표는 `app/constants/benchmark_groups.DEFAULT_CATEGORY_BENCHMARKS`(시드와 백필 마이그레이션 `d3a7e1c5b9f2`가 공유)이고, 그룹을 안 붙인 가구를 위해 보험·주거는 이름으로도 본다(`spending_review_service.is_insurance_category`/`is_housing_category`). 카테고리 단위 인사이트는 `Insight.category_id`를, 모든 인사이트는 `year_month`를 실어 화면이 그 카테고리·그 달로 링크한다.
- 임계값은 하드코딩하지 않는다. 코칭 기준값(`coaching_settings_service.THRESHOLD_FIELDS` — 비율·예산·가이드라인·변동지출 증가·목표 페이스·남은 돈 저축·비상금 최소/목표 개월·큰 지출 알림의 배수·최소 금액·기록이 적을 때 금액)은 **전부 가구가 바꿀 수 있어** `get_thresholds(db)`(없으면 `settings` 기본값, 개월·원 금액은 정수)로 읽는다. 순수 규칙 함수는 기준을 인자로 받고(생략하면 `settings` 기본값 — 단위 테스트용), DB를 보는 곳(`compute_insights` 컨텍스트, `compute_surplus_allocation`, `account_structure_service` 비상금 목표, 절감 점검 지출 증가)은 가구 값을 넘긴다 — `settings`를 직접 읽으면 설정 화면에서 바꾼 값이 무시된다. 새 칸은 입력 스키마에서 생략 가능하게(옛 화면이 보낸 요청이 422가 되지 않게) 두고, 짝 순서 규칙은 `config.threshold_order_errors`(프론트 `coachingThresholdErrors`와 같은 쌍). 예산 경고/위험 %는 가구가 바꿀 수 있으므로 예산 상태를 계산하는 곳(계획 화면, 예산 알림 메일)은 `coaching_settings_service.budget_thresholds(db)`를 꺼내 `budget_vs_actual` 등에 넘긴다 — 생략하면 env 기본값이 쓰여 화면과 알림 판정이 어긋난다.
- **"얼마 저축할지"의 원본은 저축·투자 상품의 월 계획**(`savings_product_plan_service.planned_by_product_for_month` — 그 해 `SavingsProductAnnualPlan`이 있으면 그 기간(start~end) 밖 달은 0, 기간 안은 그리드 값(빈 달은 `monthly_saving_amount`), 그 해 계획이 없으면 `monthly_saving_amount`. 만기일이 있는 예적금은 `monthly_saving_amount`로 채우는 달이 만기 달부터 0(`_default_monthly`) — 직접 정한 월별 값은 그대로. 규칙은 `_planned_amount` 한 곳).
  - 목표 페이스(`goal_pace`)는 진행 중인 달이면 월 계획 × 경과일/말일(`month_elapsed_ratio`) 대비로 보고, 아직 납입이 0원이면 내지 않는다.
  - 연속 달성(`savings_streak_months(last_in_progress=)`)은 진행 중인 달을 이미 달성했을 때만 센다.
  - `savings_pace_basis`가 (실적, 목표)를 고른다: 그 달 상품 계획이 있으면 계획 대비 실제 납입액(저축상품 연결 거래), 없는 가구만 목표들의 `monthly_saving_amount` 합 대비 수입−지출로 폴백.
  - 목표의 월 계획액도 같은 원본(`goal_progress_service.planned_monthly_for_goal`)이고, 목표 저장은 연동 상품의 계획액을 건드리지 않는다.
- **통장 구성**(`account_structure` 인사이트): `account_structure_service.build`의 배분표로 — 계획대로 나누면 남는 돈이 음수인 사람이 있으면 warning(가장 모자란 사람), 수입 근거가 없는(`equal`) 달은 부족분을 내지 않는다. 계좌 용도를 하나라도 정한 가구에서 공동 고정비·생활비 통장이 비면 info. 용도를 쓰지 않는 가구엔 권하지 않는다. `compute_insights`는 `fund_context`를 넘겨 비상금 조회를 한 번만 한다. 홈 링크는 자산 › 통장 구성.
- **"남은 돈 중 실제 저축"**(`savings_execution` 인사이트, `investable_surplus`)의 실적은 그 달 납입액(`savings_product_plan_service.deposits_total_for_month`)이다. 순자산 스냅샷 차이는 쓰지 않는다 — 스냅샷은 매월 1일에 찍혀 한 달 밀리고 평가액 변동도 섞인다. 인사이트는 끝난 달에만 낸다(달 초에는 납입 전이라 "0원뿐" 경고가 된다).

## 절감 점검의 정기결제 (spending_review_service)

- 항목 단위 규칙(`subscription`·`unregistered_recurring`·`price_increase`)은 어느 결제인지 `item_key`(활성 반복거래면 그 id — 거래에 연결이 없어도 메모가 반복거래 이름과 같으면 같은 결제, 아니면 정리한 메모)를 싣는다. 금액 인상(`price_increase`)이 있으면 같은 결제의 다른 카드는 내지 않고 절감 추정도 결제 전액이다 — 새 항목 규칙을 더할 때 같은 결제가 총액에 두 번 들어가지 않게 이 키로 거른다.

## 연금저축·IRP 세액공제 (pension_credit_service)

- 납입액은 `SavingsProduct.pension_type`(저축·투자만, 다른 유형으로 바꾸면 비움)이 있는 상품에 연결된 거래 합이고 사람은 **상품 명의자**다(공통 소유는 `unassigned`). 한도·공제율 표는 `app/constants/pension_credit.py` — 카드 공제처럼 **해마다 법 본문을 확인하고 한 줄 추가**한다. 총급여는 카드 공제 설정을 같이 쓰고, 없으면 한도까지 남은 금액만 답한다. 화면 쿼리 키는 `card-deduction` 하위라 같은 묶음이 무효화한다.

## 청약저축·전세대출 소득공제 (housing_deduction_service)

- 청약저축 납입액은 `SavingsProduct.is_housing_subscription`(저축 유형만, 연금 표시와 함께 못 씀), 전세대출 상환액은 `Loan.is_jeonse`에 연결된 거래 합(원금+이자 전액)이고 사람은 **명의자**다(공통 소유는 `unassigned`). 기준 표는 `app/constants/housing_deduction.py` — 해마다 법 본문을 확인하고 한 줄 추가한다. 결과는 돌려받는 세금이 아니라 **소득공제액**이다. 무주택·세대주 요건은 앱이 모르므로 화면이 조건을 알리고, 총급여를 모르면 청약저축도 되는 것으로 보고 계산한다.

## 의료비 세액공제 (medical_credit_service)

- 사람 축은 **낸 사람**이다: 카드 명의자 → 결제계좌 소유자 → 둘 다 없으면 쓴 사람(정산과 달리 카드 명의가 먼저 — 세금은 카드 명의자가 낸 것으로 본다). 쓴 사람이 낸 사람이면 본인 의료비(한도 없음), 아니면 가족 의료비(한도 있음). 의료 카테고리는 이름·표준 그룹으로 추정하므로 센 카테고리와 금액을 화면에 보인다. 기준 표·낱말은 `app/constants/medical_credit.py` — 해마다 법 본문을 확인하고 한 줄 추가한다.

## 연말정산 카드 공제 (card_deduction_service)

- 사람 축은 쓴 사람이 아니라 **카드 명의자**(`Card.owner_user_id`, 카드 없는 거래만 owner). 귀속연도별 세법 표·제외 카테고리 이름은 `app/constants/card_deduction.py` — **표에 없는 해는 "기준 미등록"**이라 해마다 법 본문을 확인하고 한 줄 추가한다. 제외 항목은 카테고리 이름으로 추정하므로 화면에 "추정"과 뺀 금액을 함께 보인다.

## 연말정산 간소화 대조 (tax_simplified_service)

- 부부가 홈택스 간소화 자료의 사람별 합계(신용카드 / 체크카드·현금영수증 / 의료비 / 연금저축·IRP)를 적으면 앱 추정과 견준다. 저장은 `user_settings` 키 `tax_simplified:<year>:<user id>`(JSON, 빈 칸 null). 앱 값은 위 세 점검의 집계를 그대로 쓴다 — 카드는 카드 명의자, 의료비는 낸 사람, 연금은 상품 명의자. 체크카드·현금영수증의 앱 값은 현금·이체를 모두 더한 **최대치**다(현금영수증 여부를 모른다). 차이 = 간소화 − 앱, 1만 원(`MISMATCH_WON`) 이상이면 앱에 덜 적힘(`app_short`)·더 적힘(`app_over`). 대중교통·전통시장은 앱이 모르므로 카드 합으로만 받는다. 명의 카드별 공제 대상 사용액(카드 공제와 같은 제외 기준)을 함께 내 카드사별 금액과 견주게 한다. 화면 키는 `card-deduction` 하위.
