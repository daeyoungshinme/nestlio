---
paths:
  - "app/services/*plan*.py"
  - "app/services/budget_service.py"
  - "app/services/month_outlook_service.py"
  - "app/services/week_budget_service.py"
  - "app/services/upcoming_expense_service.py"
  - "app/services/irregular_spending_service.py"
  - "app/routers/*plan*.py"
  - "app/models/*plan*.py"
  - "tests/**/*plan*.py"
---

# 연간·월간 계획

## 계획 원본은 연간계획 하나 (annual_plan_service ↔ cashflow_plan_service)

현금흐름 계획(수입/고정/변동/비정기)의 원본은 `AnnualPlanItem` + `AnnualPlanItemMonthlyTarget` 하나뿐이다(구 월간 테이블 `CashflowPlanItem`은 삭제됨). 저축·투자는 이 모델이 아니라 `SavingsProduct` + `SavingsProductAnnualPlan`이 원본이다.

- `cashflow_plan_service`는 연간계획을 **한 달 단면으로 읽고 쓰는** 얇은 서비스다. `list_items(db, ym)`은 그 달 target이 있는 항목을 `MonthPlanItem`(id = `AnnualPlanItem.id`)으로 준다. `upsert_item`은 항목 정보는 모든 달 공통으로, 금액은 **그 달 target만** 바꾼다(`annual_plan_service.set_month_target`, 기간 밖이면 start/end_month 확장). `delete_month`는 그 달 target만 지우고 마지막 달이면 항목째 삭제.
- 할부(`split_item_into_months`)는 남은 달에 target을 나눈 항목 **하나**다. 회차는 등록 시 고정한 `installment_start_month` 기준(`installment_no_for(ym)`) — `start_month`는 달 삭제/추가로 움직이므로 회차 기준이 아니다. 해를 넘기면 `InvalidInputError`(화면 경로 `split_item_for_rest_of_year`는 그 해 남은 달만 넘기므로 직접 호출에 대한 방어).
- 반복거래 연동(`recurring_expense_id`) 항목은 금액·카테고리가 반복거래 값으로 read-through된다(`AnnualPlanItem.amount_for`/`effective_category*`). **SQL 집계는 이 파이썬 프로퍼티를 거치지 않으므로** `plan_targets.EFFECTIVE_TARGET_AMOUNT`/`EFFECTIVE_CATEGORY_ID`와 `plan_targets.join_recurring(query)`를 반드시 함께 쓴다(`budget_service.get_budgets_for_month`, `annual_plan_service._section_monthly_targets`/`category_budgets_for_year`).
- 항목 저장(이번 달·연간·할부)은 `annual_plan_service.validate_item_references`로 소유자(`user_service.validate_owner` — 없는 사용자 400, 제거된 배우자는 새로 지정할 때만 400)·카테고리(없음·섹션과 수입/지출 구분 불일치·저축 카테고리 400 — 저축은 저축·투자 상품 계획이 원본이고 지출 실적에서 빠지므로 예산 행(`budget_service.build_category_rows`)에도 없다)를 먼저 본다. 계좌·저축상품·대출의 `owner_user_id`도 같은 `validate_owner`.
- 반복거래 연동(`link_recurring`)은 매달 한 번(`frequency="monthly"`, 지정일 0~1개)·같은 구분만 — 연동 금액은 1회 금액 read-through라 매주·매년·한 달 여러 번은 금액이 틀린다(`RecurringNotLinkableError` 400). 새해 마법사 `seed_year`의 반복거래 경로가 같은 기준으로 연동 여부를 가른다. 이 경로는 반복거래의 시작일·종료일 밖 달을 채우지 않는다. 작년 복사(`previous_year`)도 연동 반복거래가 꺼졌으면 항목을 빼고 기간 밖 달은 버린다(금액이 read-through라 끝난 할부금이 12개월 내내 잡힌다). 연동 항목은 작년에 저장된 금액이 아니라 지금 반복거래 금액·카테고리로 채운다 — 미리보기 합계가 저장 뒤 계획(read-through)과 같게.
- 할부 항목은 복사하지 않는다(`copy_from_previous_month`, `seed_year(previous_year)`) — 정해진 회차가 끝나면 끝이다.
- 복사 두 경로(`copy_from_previous_month`·`seed_year(previous_year)`)는 같은 기준을 쓴다: 연동 반복거래가 꺼졌거나 그 달이 반복거래 기간 밖이면 옮기지 않고(`in_recurring_period`), 새로 만드는 항목의 소유자가 제거된 배우자면 비운다(`copyable_owner` — 저장 경로 `validate_owner`는 제거된 사람을 새로 지정하지 못한다).
- 새해 마법사 출처는 작년 계획·반복거래·최근 3개월·최근 12개월 평균(`SEED_SOURCES`). 미리보기 `seed_preview`(`GET /annual-plan/seed-preview`, 저장 안 함)와 저장 `seed_year`가 같은 후보 목록 `_seed_candidates`를 쓰고, 저장은 미리보기에서 고른 `keys`만 넣는다(출처 안에서 고유 — `plan:`·`recurring:`·`category:`; 없으면 전부, 하나도 안 남으면 400). 최근 12개월 평균은 비정기 카테고리를 `irregular_spending_service.plan_months`로 채운다 — 기록한 달의 1/3 이하에만 쓴 돈(명절비·자동차세)은 평균이 아니라 쓴 달에 넣고(명절은 그해 달로), 지출 묶음은 뺀다. 매달 나누면 "다가오는 큰 지출"과 "이번 달 남은 돈"이 언제 나갈지 모른다.
- `copy_from_previous_month` 중복 판정은 `_budget_line_key`(카테고리 항목은 `(section, category_id)`, 자유 텍스트는 `(section, name)`). 1월로 복사할 때는 올해의 같은 항목(`_item_key`)을 찾거나 새로 만든다.

### plan_targets.py 공용 헬퍼

"부모 엔티티 + 월별 target 테이블" 도메인(`AnnualPlanItem`/`SavingsProductAnnualPlan`/`FinancialGoal`)이 공유한다. 도메인별 CRUD 골격은 억지로 통합하지 않고 동일한 조각만 뽑았다. 새 도메인도 먼저 이것들을 재사용할 수 있는지 본다.
- `apply_monthly_targets(parent, monthly_targets, target_cls)`: year_month로 매칭해 갱신/생성, 빠진 월은 delete-orphan. 기존 행을 재사용하므로 `achieved_amount` 같은 다른 컬럼은 보존된다.
- `elapsed_months(year, today)`: 그 해 몇 월까지 실적을 집계할 수 있는지.
- `budget_status(section, pct)`(income일 때만 invert) / `savings_status(pct)`(항상 invert): `utils/plan_status.status_from_pct` 래퍼.

## 예산 이월 (budget_service)

- 카테고리의 `budget_rollover`(카테고리 폼 "남은 예산을 다음 달로 넘기기", 지출·비저축만 — 켜 달라는 수입 카테고리는 400, 생략한 채 수입으로 바꾸면 조용히 끔)를 켜면 이번 달 상한 = 이번 달 계획 + (지난달 계획 − 지난달 실적). 남으면 늘고 넘치면 줄며 0원 아래로는 내려가지 않는다(상한이 0원이면 조금만 써도 `critical`). **이번 달·지난달 둘 다 예산이 있을 때만**, 한 달 치만(지난달에 넘어온 몫은 다시 넘기지 않는다), 12월 → 1월도 이어진다.
- 적용은 `budget_vs_actual`(→ `build_category_rows(rollover_month=)`) 한 곳 — 이번 달 계획 화면·거래 폼 남은 예산(`CategoryBudgetLine`, 같은 응답)·예산 경고 알림·코칭 `budget_overrun`·회고의 넘친 카테고리가 같은 상한을 본다. 행의 `budget`이 상한, `planned_budget`이 계획 원본, `carried`가 넘어온 금액. **계획 금액이 필요한 곳은 `planned_budget`** 을 쓴다(항목 폼의 "이미 계획된 금액", 3개월 평균 제안 비교). 연간 화면·연간 예산·남은 돈(`month_outlook_service`)·연말 결산은 계획 원본 그대로다.
- 켠 카테고리가 없으면 쿼리가 늘지 않는다(카테고리 행을 읽은 뒤 켠 곳이 있을 때만 지난달 예산·실적을 읽는다 — 둘 다 요청 캐시).

## 다가오는 큰 지출 (upcoming_expense_service)

- 다음 달부터 석 달, 한 번에 `upcoming_expense_min_amount` 이상 나갈 비정기 지출. 연간계획 비정기 항목(금액 있는 달이 4개 이하 — 매달 나눠 잡은 예산·할부·반복거래 연동은 제외) + 매년 반복거래 + 연납 보험의 갱신(갱신일의 달마다, 활성 반복거래에 연결한 계약 제외. 그 달 계획·반복거래에 이름이 보험인 것이 있으면 뺀다) + 작년 같은 달의 비정기 카테고리 지출(계획·반복거래·보험이 그 달 그 카테고리를 다루지 않을 때만, 반복거래로 적힌 것과 지출 묶음 제외). 같은 돈 판정은 `combine` 한 곳. 여러 달을 보는 `build`는 반복거래 회차·작년 비정기 지출·보험 계약을 `_load_sources`로 한 번에 읽어 `month_items(sources=)`에 넘긴다(달마다 다시 읽지 않게 — 쿼리 상한 `tests/test_query_budget.py`). 새 출처도 여기서 읽는다. 메모나 카테고리 이름이 설·추석·명절이면 작년 달이 아니라 올해 그 명절이 있는 달로 옮긴다(`utils/lunar_holidays.py`, 2040년까지의 날짜 표).
- 작년 기준 항목은 `annual_plan_service.add_irregular_month`(`POST /annual-plan/irregular-month`)로 바로 계획에 넣는다. 그해 계획이 비어 있으면 거절하고 마법사로 잇는다(`plan_action="start_plan"`) — 항목이 하나라도 있으면 `seed_year`가 409라 새해 계획 마법사를 못 쓴다.

## 이번 달 남은 돈 (month_outlook_service)

- 비정기는 그 달에 한 번 나갈 목돈만 뺀다(`upcoming_expense_service.planned_lump_sums` — 매달 나눠 잡은 예산·할부 제외). 섹션 합이 아니라 **카테고리별**로 낸 돈·남은 반복거래와 견준다(`remaining_irregular`) — 경조사비를 썼다고 명절비 몫이 사라지지 않게.
- 계획과 남은 반복거래는 같은 돈일 때가 많아(월세 = 고정비 계획) 더하지 않고 **큰 쪽**만 뺀다. 저축 계획을 채운 금액 = 저축 거래 전체 − 계획 밖 상품(비상금·부동산) 납입(`outside_plan_deposits_for_month` — 활성 여부가 아니라 상품 유형으로 가른다. 이번 달 납입한 적금을 비활성화해도 그 납입은 계획을 채운 것으로 남는다). 남은 반복 회차는 다음 기한부터 세므로 자동 기록된 거래의 날짜를 고쳐도 다시 세지 않는다. 하루 금액은 **내림**(`whole_won(floor=True)` — 하루 금액 × 남은 일수가 쓸 수 있는 돈을 넘지 않게). 고정비 계획을 채운 금액은 환불을 빼지 않은 낸 돈이다(`_fixed_paid` — 순액이면 고정비 환불만큼 "아직 낼 고정비"가 다시 생겨 돌려받은 돈이 반영되지 않는다). 한계: 반복거래로 등록된 월세·월급을 기한 전에 손으로 먼저 적으면 반복거래와 연결되지 않아 남은 회차로도 한 번 더 센다.

## 이번 주 생활비 (week_budget_service)

- 달 예산은 이번 달 계획의 **변동비 섹션 합**, 없으면 직전 3개월 변동비 평균(기록 있는 달만 — `trailing_average_by_section(active_months_only=True)`, 응답 `basis` `plan`/`average`). 실적은 변동 카테고리 지출(`period_totals`의 `variable` — 환불 차감·저축 제외, 부부 합쳐, 오늘 뒤 날짜 제외). 고정비·비정기는 내는 날이 정해져 있어 주로 나누지 않는다.
- 주는 월~일(`week_bounds`, 주간 메일과 같은 기준)을 이번 달 안으로 자른다. 이번 주 몫 = (달 예산 − 이번 주 전까지 쓴 돈, 0 바닥) × 이번 주 날 수 ÷ 주 시작부터 말일까지 날 수 — **주 시작 시점에 고정**이라 이번 주에 더 써도 몫은 그대로고 남은 돈(음수 = 넘침)이 준다. 넘친 만큼은 다음 주 몫이 준다. 하루 금액은 남은 돈 ÷ 오늘 포함 남은 날(내림, 남은 돈이 0 이하면 null).
- 계획 예산과 달리 카테고리별 상한(이월 포함)은 보지 않는다 — 변동비 전체를 한 덩어리로 나눈다.
