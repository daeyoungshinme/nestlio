---
paths:
  - "frontend/src/components/plan/**"
  - "frontend/src/components/financialPlan/**"
  - "frontend/src/pages/PlanPage.tsx"
  - "frontend/src/pages/Goal*.tsx"
  - "frontend/src/hooks/usePlanQueries.ts"
  - "frontend/src/hooks/useMonthlyTargetGrid.ts"
  - "frontend/src/utils/goal*.ts"
  - "frontend/src/utils/monthRange.ts"
---

# 계획·목표 화면

## 목표 목록·상세 (`/goals`, `/goals/:id`)

- 재무목표·챌린지·순자산 목표·통합 목표.
- 상세 맨 위 `GoalAchievedBanner`(달성 시 축하 + 보관(연결이 있으면 확인 모달에서 연결 풀기 여부 선택 — 해제해도 안 되살아남)·다음 목표 만들기(`/goals?new=goal` — `GoalsTab`이 소비해 새 목표 폼), 순자산·통합은 금액 올리기 안내, 보관한 목표면 해제), 응원·시나리오·growlio 인사이트. 응원·월별 기록·연동된 자금원 목록은 `goalDetail/ShowAllToggle`의 `DETAIL_LIST_LIMIT`(6)개만 보이고 "전체 보기".
- 목록은 진행 중 → 달성한 목표(`utils/goalStatus.ts::isGoalDone` — 배너와 같은 기준) → 보관함(`archived_at`) 접이식.
- 보관 목표는 홈 bootstrap에 아예 안 온다.
- 순자산·통합 목표는 가구당 하나, 목록·홈 Hero에서 항상 맨 앞(`pinHouseholdGoalsFirst` — 통합 > 순자산).
- 통합 목표 구성은 `financialPlan/CombinedMembersList`(카드 compact·상세 공용, growlio 구성은 동기화 시각 표시, 상세에서 내 값 "지금 동기화")

## 계획 화면 (`/plan`)과 목표 폼

- 두 뷰 모두 `PlanBalanceSummary` → `PlanSectionAccordion`(수입/고정/변동/비정기/저축·투자 섹션, 펼치면 편집 패널) 골격. `CashflowPlanTab`이 `view: "monthly" | "annual"`로 그리고(이번 달은 고른 달을 주소 `?month=`에 둔다 — 가계부에 다녀오거나 새로고침해도 남게, 형식이 틀리면 이번 달. 본문은 `CashflowPlanMonthView` — 상태·뮤테이션 `useCashflowMonthActions`, 모달 `CashflowPlanMonthOverlays`), 연간은 `AnnualPlanPanel`(해는 주소 `?year=`가 원본 — `annualPlanLink`로 들어오고 이전·다음 해도 주소를 바꿔 탭 전환·뒤로가기·새로고침에도 남는다, 없으면 올해; 항목이 없으면 `PlanYearStartWizard` — 방법을 고르면 미리보기 체크리스트(섹션별, 기본 전부 선택, 고른 항목 한 달 평균 수입·지출)에서 고른 항목만 넣는다, 맨 아래 `YearlyReportSection` "실적 분석").
- **이번 달 뷰는 연간계획의 한 달 단면이다** — `CashflowPlanItemOut.id`가 연간 항목 id이고, 금액 수정은 연간계획의 그 달 값을, 삭제는 그 달 금액만 바꾼다(`deleteCashflowPlanItem({id, yearMonth})`).
  - 저장 후 `PLAN_RELATED_KEYS`(`cashflowPlanAll`·`annualPlanAll`·`dashboardAll`)를 **함께** 무효화한다.
  - 섹션 안 항목은 카테고리별 접이식 묶음(`PlanItemGroups` — 항목이 20개 넘으면 접힌 채 시작해 그 아래 "카테고리별 예산 사용"이 밀리지 않게).
  - 항목 행(`CashflowPlanItemRow`/`AnnualPlanItemRow`)은 이름 영역을 누르면 바로 수정 폼, 연간 월별 입력(`AnnualPlanMonthlyGrid`)은 2열(sm 3열) 격자 + "매달 같은 금액"/"총액 균등분배" 프리셋.
  - 백엔드 모델은 [planning.md](planning.md).
- 이번 달 뷰 아래 `UpcomingExpensesCard`(지금 달을 볼 때만, `GET /dashboard/upcoming-expenses`) — 다음 달부터 석 달 안의 큰 비정기 지출과 매달 떼어 둘 금액. 규칙은 [planning.md](planning.md).
- 카테고리별 예산은 이번 달 뷰의 고정/변동/비정기 패널 안에 있고, 예산 대비 실적은 `GET /cashflow-plan`·`GET /annual-plan` 응답의 `category_budgets`로 온다(`/budgets` 라우터는 없다).
- 저축·투자 섹션은 `SavingsInvestmentPlanPanel`(상품별 월 계획 대비 실적, 행 `SavingsPlanProductRow`). 계획도 납입도 없는 상품(`NormalizedItem.idle` — 이번 달은 계획·실제, 연간은 연간목표·누적이 모두 0)은 묶음(`SavingsPlanTypeGroup`) 맨 아래 "계획·납입 없는 상품 N개"로 접는다.
  - 상품 계획액은 백엔드가 계산한다 — 그 해 `SavingsProductAnnualPlan`이 있으면 기간 밖 달 0·기간 안은 그리드 값, 없으면 `monthly_saving_amount`.
  - 목표에 연동된 상품의 계획도 여기서 편집한다 — 연동 목표의 월 저축액은 상품 계획 합이라 목표 폼은 읽기 전용으로 보여준다.
  - 상품 추가·수정 폼은 자산 탭과 공유하는 `accounts/SavingsProductFormModal.tsx`(`monthly_saving_amount`는 신규 등록에만).
  - 계획 화면에는 growlio 동기화 버튼을 두지 않는다(자산 탭으로 일원화).
- 목표 vs 계획 분리 기준: 계획은 가구 전체의 **달력월** 기준, 목표는 각자의 목표일 기준이다. 또 흡수/분리를 고민할 때는 "같은 달력월 기준으로 계획 대비 실적을 비교하는가"로 판단한다.
- 목표 폼(`GoalFormModal` — 초안·유형 토글·저장 판정만, 입력 화면은 `financialPlan/goalForm/`의 유형별 `*GoalFields`(장기 목표는 단계별 `LongTermBasicsStep`/`LongTermFundingStep`/`LongTermPlanStep`), 공용 `goalFormShared`(growlio 불러오기 훅·자금원 후보), 필요 월 저축액 미리보기 `goalPlanPreview`): 장기 목표는 3단계, 챌린지·순자산·통합 목표는 한 화면(순자산 목표는 진행금액=가구 순자산(“부동산 제외” 체크 시 부동산·짝 담보대출 제외, 표시값은 `utils/netWorth.ts::realEstateNetForGoal`), 월 계획=저축·투자 상품 계획 합이라 연동·월별 계획·직접 입력이 없다. 자금원 선택지에는 부동산·짝 담보대출이 없다. 통합 목표는 장기 목표·가구 구성원 growlio 목표 체크리스트로 구성만 고르고 금액은 백엔드가 합산 — 만든 직후 내 growlio 값을 `refreshGrowlioGoalSnapshot`으로 불러온다).
  - 장기목표/챌린지 토글은 **신규 생성 시에만** 뜬다(백엔드 `FinancialGoalUpdateIn`에 `kind`가 없다).
  - 챌린지는 만들 때만 [금액 | 무지출 날]을 고른다(`Draft.challenge_metric` — 백엔드가 만든 뒤 바꾸지 않는다). 무지출이면 목표 금액·진행 금액 칸 대신 "목표 무지출 날"(상한 = 기간 일수 `goalDraft.challengePeriodDays`)이고 `toPayload`가 금액 칸을 0으로 보낸다. 카드·상세 요약·연말 결산의 이룬 목표는 금액 대신 "무지출 N일 / M일"이고, 카드에 진행 금액 빠른 입력이 없다(가계부에서 저절로 센다 — 규칙은 [goals.md](goals.md)).
  - 지출 상한 챌린지(`category_cap`, 만들 때 [금액 | 무지출 날 | 지출 상한])는 "묶을 카테고리"(`common/CategoryChipPicker`의 `CategoryMultiChipPicker` — 지출 카테고리 중 저축 제외, 하나도 안 고르면 모달이 저장을 막는다)와 "상한 금액"(`required_amount`)이고 진행 금액 칸이 없다(`toPayload`가 `category_ids`를 숫자로, 진행 금액을 0으로). 수정 때 카테고리·상한·기간은 바꿀 수 있고, 묶은 뒤 쓰지 않게 된 카테고리는 칩에 없지만 그대로 보낸다("쓰지 않는 카테고리 N개도 묶여 있어요"). 카드·상세는 "쓴 돈 / 상한 · 남은 여유"(넘었으면 "N 넘음", `utils/goalStatus.capSpendSummary`), 막대 색은 쓴 비율로(80%부터 주의, 넘으면 위험 — `capSpendStatus` → `planStatusBarClass`), 배지 "지출 상한"·상태 "넘었어요"(`ProgressStatus` `exceeded`, 달성 묶음으로 옮기지 않음), 묶은 카테고리는 그 기간 가계부 링크(`CapCategoryLinks`). 진행률 100%는 상한에 닿았다는 뜻이라 저장 뒤 축하 토스트(`celebrateIfCrossed`)를 띄우지 않는다 — 성공 축하는 기간을 마친 다음 날 서버가 한다. 연말 결산 이룬 목표는 "상한 N 지킴".
  - 상한 금액 칸 아래 제안 칩(`goalForm/CapSuggestionChips`, 만들 때만 — `GET /financial-goals/cap-suggestion`, 고른 카테고리·기간이 바뀌면 300ms 뒤 다시 묻는다): "지난 N개월이면 이 기간에 보통 X 썼어요"와 [평균만큼 | 10% 덜 | 20% 덜]. 누르면 상한 칸을 채운다. 지난 기록이 없으면 안 보인다. 계산 규칙은 [goals.md](goals.md).
  - 끝난 챌린지(성공으로 저장됐거나 종료일이 지남 — `challengeRepeat.canRepeatChallenge`)는 카드 아래 "다시 하기"와 상세의 지난번 결과 카드(링크 `goalRepeatLink` → `/goals?repeat=<id>`, `GoalsTab`이 `?new=goal`처럼 소비)가 있다. 누르면 "챌린지 다시 하기" 폼이 이름·종류·목표·설명·묶은 카테고리로 채워 열리고(종류 토글 없음, 진행 금액 0, 저장은 새 챌린지 생성) 위에 지난번 결과 한 줄이 있다. 새 기간은 `repeatPeriod` — 1일~말일 N개월이면 끝난 달 다음 달부터 N개월(그 달이 이미 왔으면 7일까지는 이번 달, 그 뒤엔 다음 달부터), 아니면 오늘부터 같은 일수. 무지출 목표 날 수는 새 기간 일수로 줄이고, 상한 챌린지는 지금 쓰는 카테고리만 남긴다("쓰지 않는 카테고리 N개는 빼고 채웠어요").
  - 연동 목표의 월 달성액은 자동 계산(`is_auto_computed`), 미연동은 직접 입력.
  - 균등분배는 프론트의 `utils/monthRange.ts::distributeAmountEvenly`.
