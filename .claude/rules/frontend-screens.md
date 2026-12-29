---
paths:
  - "frontend/src/components/home/**"
  - "frontend/src/components/dashboard/**"
  - "frontend/src/components/accounts/**"
  - "frontend/src/components/review/**"
  - "frontend/src/components/todos/**"
  - "frontend/src/components/expenseProjects/**"
  - "frontend/src/components/gifts/**"
  - "frontend/src/components/settings/**"
  - "frontend/src/pages/DashboardPage.tsx"
  - "frontend/src/pages/AccountsPage.tsx"
  - "frontend/src/pages/SavingsReviewPage.tsx"
  - "frontend/src/pages/TodosPage.tsx"
  - "frontend/src/pages/ExpenseProject*.tsx"
  - "frontend/src/pages/GiftLedgerPage.tsx"
  - "frontend/src/utils/gifts.ts"
  - "frontend/src/components/wishItems/**"
  - "frontend/src/pages/WishListPage.tsx"
  - "frontend/src/utils/wishItems.ts"
  - "frontend/src/pages/SettingsPage.tsx"
  - "frontend/src/hooks/useAssetSection.ts"
  - "frontend/src/hooks/useTodoActions.tsx"
  - "frontend/src/utils/todos.ts"
---

# 홈·자산·절감 점검·할일·지출 묶음·경조사 장부·함께 사기·설정 화면

## 홈 (`/`)

- 항상 이번 달 기준: (예약 작업이 하루 넘게 멈췄으면 bootstrap `jobs_stale` → `JobsStaleBanner`, 아니면 연달아 실패 중인 잡 `failing_jobs` → `JobsFailingBanner` — 잡 화면 이름은 `constants/jobs.ts`) → (월초 1~7일) `MonthlyRetrospectiveCard`(펼치면 각자 모은 돈·계획 대비 실적·넘친 카테고리·"이번 달에 해볼 것" 링크 — 월간 메일 `email_templates.retrospective_links`와 같은 목적지) → "확인할 것" `HomeNoticeList`(아래 조건부 안내를 카드 한 장에 한 줄씩 — 줄마다 자기 조건으로 null을 돌려주고 모두 비면 `empty:hidden`으로 틀째 숨으므로 자식 사이에 공백 텍스트를 두지 않는다, 줄 모양 `NOTICE_ROW_CLASS`: `EstimatedAmountCard row`(예상 금액으로 적힌 반복 내역이 있을 때만, 가계부와 같은 카드) · `HomeSettlementCard`(지난달 부부 정산이 남았을 때만 — 두 사람일 때만 `GET /settlement` 지난달을 묻고, 정산 전 보낼 돈·정산 뒤 차액(`utils/settlement.pendingTransfer`, 서버 `pending_message`와 같은 기준)을 한 줄로, 누르면 `ledgerSettlementLink`로 그 달 가계부 정산 창) · `HomeQuestionsCard`(두 사람일 때만 해결 안 된 거래 질문을 묻고, 배우자가 물었는데 내가 답하지 않은 것 — 없으면 답이 온 내 질문 — 이 있을 때만 한 줄, 누르면 `ledgerQuestionsLink`로 가계부 목록 창) · `HomeGiftFollowupLine`(지난 2주의 경조사 일정 중 장부에 낸 돈이 없는 것 — `GET /gifts/pending-events`(키 `giftPendingEvents`, `giftsAll` 하위 + 일정 저장·삭제도 무효화), 가장 최근 하나를 "어제 김민준 결혼식"과 주고받은 합으로, 나머지는 건수. 누르면 `giftFromEventLink`로 장부의 낸 돈 폼. 옆의 "괜찮아요"는 돈을 내지 않은 행사를 넘긴다 — `POST /gifts/pending-events/{id}/dismiss`, 서버에 남아 배우자 홈에서도 빠지고 캐시에서 바로 빼 다음 일정이 올라온다, 토스트 "되돌리기"는 `DELETE`) · 아래 세 항목의 줄들) → `HomeGoalHero`(대표 목표 — 통합 목표, 없으면 순자산 목표가 있으면 그것, 함께 모은 돈·저축 리더·응원 보내기, 1순위가 챌린지면 진행 줄은 카드와 같이 무지출 날 수·지출 상한의 쓴 돈/상한(`capSpendSummary`, 막대 색 `capSpendStatus`), 카드·응원 모두 목표 상세로, 스파크라인은 sm 이상만) → `MonthFlowCard`(앞으로 쓸 수 있는 돈 `MonthOutlook` + 지난달 같은 날까지와 견준 생활비 한 줄 `MonthPaceLine`(`GET /dashboard/month-pace` — 변동 지출만, 월초 이틀·지난달 기록이 없으면 안 그림, 더 썼으면 많이 늘어난 카테고리 2개를 가계부 링크로) + 이번 주 생활비 한 줄 `WeekBudgetLine`(`GET /dashboard/week-budget`, 공용 훅 `hooks/useWeekBudget` — "이번 주 생활비 N원 남음 · 하루 M원", 넘었으면 주의 색 "N원 넘음", 평균 기준이면 "(지난 3개월 평균)", 변동비 예산이 없으면 안 그림, 누르면 이번 달 가계부. 문구 `utils/weekBudget.ts`, 계산 규칙은 [planning.md](planning.md)) + 생활비를 안 쓴 날 한 줄 `NoSpendLine`(`GET /dashboard/no-spend` — 변동·비정기 지출이 없던 날, 어제까지 · 지난달 같은 기간, 셀 날이 없으면(1일) 안 그림, 누르면 `ledgerMonthLink`로 그 달 가계부) + 며칠째 기록이 없을 때 한 줄 `EntryGapLine`(`GET /dashboard`의 `last_recorded_on` — 손 입력·CSV 가져오기를 기록한 날, 반복거래 자동 생성 제외; 3일 이상이면 "지금 적기"로 빠른 입력) + 계획 대비 미니 막대 + `InvestSurplusCard embedded` — growlio 연동 투자 계좌는 몇 개든 고르는 칸 하나 + 저축 기록·포트폴리오 버튼, 기본 선택은 대표 목표에 연결된 계좌이고 그 계좌일 때만 "N개월 앞당길 수 있어요") → `TodayScheduleCard` → `TodoCard`(그날 할 일은 돈 요약 바로 다음 — 코칭·바로가기 아래로 밀리지 않게) → `AllowanceCard`(각자 용돈 — 설정에서 정한 사람만, 없으면 안 그림; 이월을 켠 사람은 "지난달 이월 +N원/−N원" 한 줄, 금액은 이월 반영값) → `CoachingInsights`(상위 2개, 위 카드와 겹치는 `budget_overrun`·`savings_execution`은 숨김) → `SavingsReviewLinkCard`(홈이 고정한 달로 결산·연말정산 철을 가른다. 새해 계획 철 12~1월에 그해 연간계획이 비어 있으면 결산 줄 다음에 "{해}년 계획 세우기" 줄 — `GET /dashboard`의 `plan_year_to_start`, 12월 = 이듬해·1월 = 올해, 계획 저장이 무효화하는 `dashboardAll`이라 채우면 바로 사라진다).
- "확인할 것"의 정산 줄 아래 `HomeLowBalanceCard`(`GET /dashboard/low-balance` — 일주일 안에 나갈 반복거래·미리 적은 거래가 앱 잔액보다 많은 통장이 있을 때만, 신용카드·현금·이미 0 이하인 통장 제외. 가장 먼저 모자라는 통장 하나만 자세히, 나머지는 "외 N곳")
- 그 아래 `HomeMaturityCard`(예적금 만기가 30일 안이거나 지났을 때만 — bootstrap의 상품 목록만 쓰고 따로 묻지 않는다, 기준 `utils/maturity.MATURITY_NOTICE_DAYS`)
- 그 아래 `HomeCardTargetCard`(말일까지 열흘 남은 때부터, 이번 달 실적을 덜 채운 카드가 있을 때만 — 그때만 `GET /cards`를 묻는다, 기준 `utils/cardTarget`·`utils/monthEnd`)와 `HomeUpcomingExpenseCard`(같은 월말 열흘, 다음 달에 큰 비정기 지출이 있을 때만 — 이번 달 계획의 `UpcomingExpensesCard`와 같은 캐시)
- 맨 끝 `HomeMonthCloseCard`(말일 사흘 전부터 다음 달 7일까지(`utils/monthEnd.isMonthCloseWindow`), 그 달 월말 정리에 남은 단계가 있을 때만 — 그때만 `GET /dashboard/month-close`를 묻는다. 1~7일엔 지난달(`monthCloseDefaultMonth`, 서버 `default_month`와 같다), 누르면 월말 정리 화면)
- 오늘 일정 카드(`TodayScheduleCard`)의 "7일 안에 예정된 고정 수입·지출" 줄마다 [냈어요/받았어요] — 가계부 예정 카드의 "미리 적기"와 같은 `RecordEarlyModal`. 금액이 매번 다른 반복 내역은 금액 앞에 "예상"을 붙이고, `RecordEarlyModal`은 채워 둔 예상 금액을 실제 금액으로 고치라고 안내한다
- 배우자 응원은 `utils/cheers.ts::latestPartnerCheer`
- **각자 숨기기**: 설정 › 내 홈 화면(`HomeCardsSection`)에서 끈 카드는 bootstrap `settings.home_hidden_cards`(사람별 — `user_settings` 키 `home_hidden:<user id>`, `home_layout_service`)로 `DashboardPage`가 아예 그리지 않는다(그 카드의 쿼리도 안 함). ID와 라벨은 `constants/homeCards.ts`(백엔드 `HOME_CARD_IDS`와 같은 값·같은 순서). 잡 배너·`EstimatedAmountCard`·`HomeGoalHero`·`MonthFlowCard`는 숨길 수 없다. 구 캐시엔 칸이 없을 수 있어 `?? []`
- bootstrap `catch_up_scheduled`(서버가 응답 뒤 밀린 반복거래 등을 기록)면 `hooks/useCatchUpRefresh`가 몇 초 뒤 `TRANSACTION_RELATED_KEYS`를 한 번 무효화한다(화면을 연 동안 한 번만)

## 자산 (`/accounts`)

- 통장 구성/계좌(결제카드 `CardsSection` 포함)/저축·투자/부동산/대출 5개 `CollapsibleGroup`(접힌 섹션은 마운트·쿼리 안 함). 통장 구성은 기본으로 접혀 있다(`?section=통장 구성`으로만 펼쳐 진입).
- 통장 구성(`AccountStructureSection`, `GET /account-structure`): 추천 구성 칸(각자 월급·용돈, 공동 고정비·생활비) 상태와 그 달 사람별 배분표. 빈 칸의 "통장 지정하기"(`AssignSlotModal`)는 기존 계좌의 용도를 바꾸거나(월급·용돈 칸이면 소유자도 그 사람으로) 새 계좌를 만든다. 쿼리 키 `accountStructureAll`은 자산·계획·거래·이름 묶음과 용돈 저장이 무효화한다. 계좌 폼의 "용도"는 월급·용돈이면 소유자 없이 저장 못 한다.
- 예적금 만기: 상품 폼의 "만기" 칸은 유형이 저축일 때만. 행의 남은 날·예상 수령액은 `GET /savings-products/maturity`(만기일을 넣은 상품이 있을 때만 요청, 단리·일반과세 추정 — `savings_maturity_service`).
- `?section=`(그 섹션만 펼치고 스크롤). 이미 자산 화면에 있을 때 누른 `?section=` 링크(알림함·통장 구성 "상품 보기"·대출 "부동산에서 동기화")는 화면이 다시 마운트되지 않으므로 `location.key`를 그 섹션의 `key`에 넣어 새로 펼친다.
- 맨 위 `GrowlioPushFailuresBanner`(growlio 반영을 포기한 저축·투자 입출금이 있을 때만, 다시 보내기 — 3건까지만 보이고 나머지는 "N건 더 보기").
- 계좌·저축·투자 목록은 묶음마다 `ROWS_VISIBLE`(5)개까지만 보이고 나머지는 "N개 더 보기"(`common/CappedList`). 저축·투자 행의 "월별 계획 보기"는 모든 행이 같은 곳이라 섹션 위에 하나만 둔다.
- 계좌 섹션 위 "잔액 맞추기"(`BalanceCheckBar` → `BalanceCheckModal`, `GET`·`POST /accounts/balance-check`): 여러 통장의 실제 잔액을 한 번에 적는다(빈 칸은 그대로). 견주는 값은 **오늘까지의** 잔액(`account_service.balances_on` — 미래 날짜로 적은 거래 제외)이라 목록의 큰 잔액과 다를 수 있다 — 다르면 행이 "오늘은 N원"(`today_balance`)을 함께 보이고, 수정 폼의 "현재 잔액"과 growlio 동기화도 오늘 기준이다. 마지막으로 맞춘 시각(`accounts.balance_checked_at`·growlio 동기화 중 최근)이 30일을 넘으면 알린다.
- 상단 `AccountsSnapshotCard`의 "전체 동기화"가 **growlio 잔액 동기화의 유일한 수동 진입점**.
- 네 섹션은 같은 골격 — 상태·뮤테이션 `hooks/useAssetSection`(대출은 가져오기·행 동기화 없음) + `AssetSectionShell`, 행 `AssetRow`(growlio 배지·행 동기화 버튼·마지막 동기화 시각), 저축·부동산 행 조각 `productRowParts`(유형·목표 배지, 원금/매입가 줄), 폼은 섹션마다 `*FormModal.tsx`.
- 수정 폼(계좌·저축/투자·부동산·대출)은 **잔액을 실제로 고쳤을 때만** 잔액을 보낸다(생략하면 서버가 그대로 둔다) — 항상 보내면 이름만 고쳐도 폼을 연 사이 적힌 거래·동기화가 옛 잔액으로 되돌아간다. 통장 용도만 지정하는 `AssignSlotModal`도 보내지 않는다.
- 대출 행의 만기 달(`utils/loanMaturity.ts`, 대출연월·기간이 있을 때)은 한꺼번에 갚을 대출이면 3개월 전부터 주의 색으로 바뀌고, 지났으면 대출기간을 고치라고 안내한다.
- 대출 폼은 대출기간 1~600개월, 거치 기간 0개월 이상·대출기간보다 짧게만 받는다(`loanTermErrors` — 서버 `LoanCreateIn`과 같은 조건, 칸에 알리고 저장을 막는다). 600은 상환 전망이 보는 가장 긴 기간(`MAX_MONTHS`)이다.
- 대출 행 "상환 전망"(`LoanProjectionModal`, `GET /loans/{id}/projection?extra_monthly=`): 다 갚는 달·남은 이자와 매달 더 갚을 때 줄어드는 기간·이자. 저장하지 않는 추정이고(`loan_projection_service`, 다음 달 상환부터), 계산할 수 없으면 오류가 아니라 `unavailable_reason`(빠진 칸·만기 지남·납입액 부족)을 안내한다.
- 대출 행 "지난 상환 연결"(`LoanLinkPastModal`, 직접 등록한 대출만): 이미 적어 둔 상환 거래를 잔액은 두고 대출에 잇는다 — 연말정산 전세대출 상환액이 이 연결을 센다. 연결된 상환이 없으면 `HousingDeductionSection`이 안내한다.
- 결제카드 `CardsSection`도 `useAssetSection`(가져오기·동기화 없음)과 `CardFormModal.tsx`를 쓰되, 계좌 섹션 안의 하위 목록이라 `AssetSectionShell` 대신 제목 줄을 직접 그린다

## 절감 점검 (`/review`)

- 절감 점검 `[소비 | 보험 | 연말정산]`(`?tab=`). 소비 탭 절감 후보(서버 절감액 큰 순)·보험 탭 점검 결과(심각도 → 절감액 순)·가입한 보험은 5개까지만 보이고 나머지는 "N개 더 보기"(`common/CappedList`).
- 소비 탭 아래 "어디에 많이 썼나"(`MerchantSpendingSection`, `GET /reports/merchants`)는 거래 메모로 묶은 가게별 지출 — 고른 달 또는 그 달까지 12개월, 사람 탭을 따른다. 가게 이름이 곧 가계부 검색어(`ledgerSearchLink` → `?q=`, 전체 기간)라 묶는 기준(`merchant_spending_service`)을 넓힐 때 이름이 묶인 메모에 들어 있는지 본다.
- 연말정산 탭 맨 위는 홈택스 간소화 대조(`TaxSimplifiedSection`, `GET /dashboard/tax-simplified`·`PUT /settings/tax-simplified`) — 1~2월엔 펼쳐서, 그 밖엔 접혀 있고 접혀 있으면 묻지 않는다. 사람마다 네 칸(빈 칸은 null)을 적으면 항목별로 앱에 덜/더 적혔는지 한 줄씩과 명의 카드별 사용액을 보인다(저장 응답으로 캐시를 바로 바꾼다). 그다음 연금저축·IRP 세액공제(`PensionCreditSection`, `GET /dashboard/pension-credit`) — 대상은 상품 폼의 "연말정산에서 공제받는 상품인가요?"로 표시한 상품, 귀속연도 선택은 카드 공제와 같이 쓴다. 그 아래 청약저축·전세대출 소득공제(`HousingDeductionSection`, `GET /dashboard/housing-deduction`)는 상품 폼의 같은 질문에서 "주택청약"을 고른 상품과 대출 폼에서 "전세·월세 보증금 대출"을 켠 대출이 대상이다. 다음은 의료비 세액공제(`MedicalCreditSection`, `GET /dashboard/medical-credit`) — 낸 사람별 문턱과, 남은 병원비를 누구 카드로 내면 유리한지(`medicalCreditAdvice`).
- 연말정산 탭(`CardDeductionSection`)은 쿼리가 따로이고, 키 `cardDeduction`은 총급여가 localStorage에 남지 않게 `dashboardAll` 밖에 두고 `*_RELATED_KEYS` 묶음에 넣는다(11~2월엔 `SavingsReviewLinkCard`에 바로가기 줄).
- 주 메뉴에 없음 — 홈·계획 "실적 분석"의 `SavingsReviewLinkCard`로 진입.

## 월말 정리 (`/month-close`)

- `GET /dashboard/month-close?year_month=`(`month_close_service.build`) 한 번으로 그 달을 닫으며 볼 다섯 단계를 차례로 — 예상 금액 내역 → 두 번 적은 내역 → 통장 잔액 맞추기 → 부부 정산 → 다음 달 계획. 단계마다 상태(남음·끝냄·해당 없음)와 한 줄, 남았으면 그 화면의 것으로 바로 잇는다: 가계부의 `EstimatedAmountModal`·`DuplicateReviewModal`, 자산의 `BalanceCheckModal`(모달을 열 때만 그 목록을 묻는다), 정산은 `ledgerSettlementLink`, 다음 달 계획은 서버 `action`대로 이번 달 계획 옮기기(`ConfirmModal` → `POST /cashflow-plan/copy-previous-month`) · 새해 계획(`annualPlanLink`) · 계획 › 이번 달(`planMonthLink`). 모두 끝내면 마쳤다는 한 줄.
- `?month=`(이번 달을 넘지 않게, 없거나 틀리면 1~7일엔 지난달 — `monthCloseDefaultMonth`)는 `MonthPicker`가 replace로 바꾼다.
- 쿼리 키 `monthClose`는 `dashboardAll` 하위라 거래·자산·계획 저장이 함께 무효화한다. 모달 안의 저장은 제 키만 무효화하기도 해서 모달을 닫을 때 `monthCloseAll`을 다시 받는다.
- 주 메뉴에 없음 — 홈 "확인할 것"의 `HomeMonthCloseCard`, 월초 회고 "이번 달에 해볼 것"의 "지난달 정리하기", 월간 요약 메일 첫 링크(`email_templates.retrospective_links`)로 진입.

## 연말 부부 결산 (`/year-review`)

- `GET /reports/year-review?year=`(`year_review_service.build`) 한 번으로 그린다 — 한 해 수입·지출·저축률, 각자 한 해(`owner_totals`, 나 먼저 + 공통 지출), 가장 많이 쓴 달·월평균·많이 쓴 카테고리·태그(태그는 가계부 `ledgerTagLink`로), 그해 이룬 목표(`achieved_on`), 순자산 변화(스냅샷은 그달 1일 값이라 연초 1월 → 이듬해 1월 스냅샷, 연말 기록이 없으면 마지막 기록까지), 정산한 달·보낸 돈, 경조사(`gifts` — 장부 날짜 기준 낸 돈·받은 돈 합과 건수, 주고받은 사람 수, 행사 종류별 건수, "장부 보기" 링크; 기록이 없으면 칸 없음 — 1월 결산 메일도 한 줄 `email_templates.year_review_gifts_line`). 올해면 1월 1일~오늘(`in_progress`, `end` — 미래 날짜로 미리 적은 거래는 합계·달·태그·지난해 비교에서 빠지고, 계획 대비만 계획 화면 기준 그대로). 기록이 없는 해는 빈 상태.
- 지난해 비교(`previous_year`): 한눈에 아래 한 줄 — 수입·지출 증감과 저축률 변화. 진행 중인 올해는 지난해 같은 기간(1월 1일 ~ 1년 전 오늘), 끝난 해는 지난해 한 해. 그 기간 기록이 없으면 null(줄 없음). 1월 결산 메일도 같은 줄(`email_templates.year_review_compare_line`).
- 계획 대비(`plan`, 그해 연간계획이 없으면 null): 계획 › 연간과 같은 계산(`annual_plan_service.summary_for_year`·`category_budget_vs_actual`) — 섹션은 지나간 달까지의 계획 대 실적, 카테고리는 한 해 예산 대비 많이 쓴 곳·계획에 없던 지출(카테고리 없는 지출 항목 — "생활비" 등 — 에 금액이 있는 섹션의 카테고리는 빼고)·덜 쓴 곳(진행 중인 해는 남은 달 몫이 섞여 덜 쓴 곳 없음), 각 3개. 1월 결산 메일엔 많이 쓴 곳 한 줄.
- `?year=`는 올해를 넘지 않게 자른다(`RangeStepper`).
- 맨 아래 "{다음 해}년 계획 세우기"(`annualPlanLink` — 계획 › 연간을 그해로, 비어 있으면 새해 마법사). 다음 해가 올해·내년일 때만.
- 진입: 결산 철(12월 = 올해, 1월 = 지난해 — `yearReviewSeasonYear`)에 `SavingsReviewLinkCard`가 결산 줄을 먼저 보여 주고, 계획 "실적 분석"은 보고 있는 해의 `YearReviewLink`를 둔다(결산 철의 그해면 카드 줄과 겹쳐 생략).
- 컴포넌트는 `components/review/`(보험 계약 폼 `InsurancePolicyFormModal` + 순수 변환 `insurancePolicyDraft.ts`, 특약 `RiderListEditor`, 보장 현황 `CoverageStatusTable`·적정 기준 `InsuranceTargetsModal`).
- 쿼리 키 `savingsReview`는 `dashboardAll` 하위라 거래·계획·반복·카테고리·이름·임계값 변경에 자동 갱신되고, 보험 계약·적정 기준 저장만 `savingsReviewAll`을 직접 무효화한다

## 할일 (`/todos`)

- 부부 할일 `[진행 중 | 완료]`(`?tab=`) + 담당 필터 전체/나/배우자/공동(나·배우자는 담당자가 그 사람인 것만, 공동은 담당자 없음만 — 단 각자 완료 할일은 나·배우자·공동 모두에, 내 몫이 남았으면 "내 차례" 배지).
- 완료 탭(서버가 최근 완료 50개)은 완료한 달별 접이식 묶음(`groupTodosByCompletedMonth`, 가장 최근 달만 펼침).
- 진행 중은 `sortOpenTodos`(우선순위 긴급 → 기한 긴급도 지남→오늘→3일 이내 → 우선순위 높음→보통→낮음 → 기한순) 순이고 홈 `TodoCard` 상위 3개도 같은 순서.
- 배지는 우선순위 `TodoPriorityBadge`(깃발, 보통은 없음)·긴급도 `todoUrgencyLabel`.
- 주 메뉴에 없음 — 홈 `TodoCard`로 진입.
- CRUD·완료는 `hooks/useTodoActions.tsx`, 표시 규칙은 `utils/todos.ts`.
- "각자 완료" 옵션(공동 할일만)은 두 사람이 각자 체크해야 완료 — 체크박스는 내 몫 기준(`isCheckedBy`), 진행 라벨 `completionProgressLabel`.
- 반복 할일은 회차마다 항목이 하나이고 완료하면 다음 회차가 새 항목으로 생긴다 — 진행 중인 회차를 지우면 반복도 끝나므로 삭제 확인이 그렇게 알린다.
- 메모는 줄 아래 두 줄까지(`TodoRow`).
- 담당자·소유자 칸(`common/OwnerSelect`)은 지금 값이 가구에서 제외된 배우자면 그 사람을 "(가구에서 나감)" 선택지로 남긴다 — 없으면 "공통"으로 보이면서 저장은 그 사람으로 된다.

## 지출 묶음 (`/expense-projects`)

지출 묶음(결혼 준비 등 여러 달에 걸친 지출). 주 메뉴에 없고 가계부 상단 "지출 묶음" 버튼으로 진입. 상세는 총액·예산(`ProjectBudgetBar` — 총예산은 예산을 정한 항목의 합인데 총액은 모든 항목의 합이라, 예산 없는 항목의 사용액이 섞이면 `unbudgetedSpent`로 한 줄 밝힌다)·외화로 낸 돈의 통화별 합 한 줄(`foreign_totals`, 있을 때만 — 원화 총액에 이미 들어 있다)·사람별 합계·항목별 거래, "거래 묶기"(`ProjectAssignModal` — 지난 지출을 검색해 일괄 묶기·옮기기·풀기, **보이는** 선택만 적용. 원 거래가 남은 환불은 원 거래를 따라 옮겨지므로 후보에서 뺀다). 컴포넌트는 `components/expenseProjects/`. 거래 폼은 지출일 때 `ProjectItemSelect`로 항목을 고른다(진행 중 묶음이 있을 때만 보임, "자주 쓰는 항목" 즉시 등록에는 싣지 않음). 거래가 묶인 묶음의 삭제 버튼은 확인 창 대신 막힌 이유와 보관을 알린다(서버 409). 저장·일괄 묶기는 `EXPENSE_PROJECT_RELATED_KEYS`

## 경조사 장부 (`/gifts`)

누구에게 얼마를 냈고 받았는지. 주 메뉴에 없고 가계부 상단 "경조사" 버튼으로 진입. `[사람별 | 기록]`(`?tab=`) — 사람별은 `GET /gifts/people` 한 번을 받아 이름 찾기는 화면이 거르고(`matchesGiftName` — 서버 `name_key`처럼 공백·대소문자 무시), 받은 합이 낸 합보다 크면 "N원 덜 드림". 사람을 누르면 그 사람의 기록 창(`GiftPersonModal`, `GET /gifts/history`) — 기록마다 고치기, "이 분과의 기록 더하기". 기록 탭(`GET /gifts`, 그 탭일 때만)은 해마다 접는 묶음(가장 최근 해만 펼침)에 [전체 | 낸 돈 | 받은 돈] — 합계는 하나로 거를 때만(섞어 더하면 뜻이 없다). 폼(`GiftFormModal`)은 이름을 적으면(300ms 디바운스) 그 이름과 주고받은 합과 최근 기록 3줄을 보이고, 새 낸 돈은 "가계부에도 지출로 적기"(기본 켬, 카테고리를 안 고르면 서버가 경조사비 — 없으면 화면이 막는다). 수정은 `transaction_id`를 보내지 않아 가계부 연결을 그대로 둔다(금액·날짜를 고쳐도 가계부 내역은 그대로라고 안내). 가계부 수정 폼의 "경조사 장부에 적기"(`utils/gifts.canRecordGift` — 이름에 "경조사"가 든 카테고리의 지출, 환불·저축 제외)는 그 거래의 금액·날짜·메모·쓴 사람으로 채운 낸 돈 폼을 연다(수정 폼은 남긴다, 이미 다른 기록과 이은 지출이면 서버 409). 저장은 `giftsAll`을, 가계부에 적거나 이으면 `TRANSACTION_RELATED_KEYS`도 무효화한다. "명단 붙여넣기"(`GiftPasteModal`, `POST /gifts/bulk` — 받은 돈만, 행사·날짜·누구 쪽 손님은 모든 줄 공통)는 엑셀 복사(탭)·쉼표·띄어쓰기 줄을 `utils/giftPaste.ts`가 읽어(금액은 서버 `parse_won`과 같은 규칙의 `parseWon`, 첫 줄 머리글은 건너뜀, 맨 앞 번호 칸("1"·"1."·"2)" — 뒤에 금액 칸이 또 있을 때만)은 뺌, 띄어 쓴 줄은 첫 낱말이 이름) 미리보기에 틀린 줄을 보이고, 하나라도 틀리면 저장을 막는다(서버도 한 줄이라도 틀리면 아무것도 저장하지 않고 422 "N번째 줄 …"). 같은 이름은 표시만 한다. 파일 열기는 UTF-8이 아니면 EUC-KR(엑셀 CSV)로 읽는다. 500줄까지. `?from_event=<일정 id>`(홈 "장부에 적기")는 `GET /gifts/pending-events`에서 그 일정을 찾아 이름·행사·날짜로 채운 낸 돈 폼("가계부에도 적기" 켬 — 그분께 받은 기록이 있으면 금액도 지난번 받은 만큼 `last_received_amount`로 채우고 "지난번 받은 만큼 채웠어요", 고친 뒤엔 "되돌리기")을 열고, 폼을 닫을 때 파라미터를 지운다(replace) — 그새 적어 목록에 없으면 폼 없이 장부만. 한 번 찾은 일정은 붙잡아 두어, 폼을 연 사이 배우자가 적거나 넘겨 다시 받은 목록에서 빠져도 폼이 닫히지 않는다. `?person=<이름>`(알림함의 경조사 전날 알림 "지난 기록 보기" — `giftPersonLink`, 서버가 알림에 붙인 그 일정의 지금 이름 `gift_person_name`, 지운 일정이면 링크는 장부)은 그 사람 기록 창을 열고 닫을 때 파라미터를 지운다(replace). 컴포넌트는 `components/gifts/`

## 함께 사기 (`/wishlist`)

부부가 사고 싶은 물건 목록. 주 메뉴에 없고 목표 화면 위 "함께 사기" 버튼과 알림함(`wish_item`·`wish_item_vote` → "목록 보기")으로 진입. `GET /wish-items` 한 번(키 `wishItems`)으로 그린다 — 맨 위 "열린 것 N개, 모두 사면 X원"(`open_total`), 열린 것은 우선순위 묶음([먼저 사요 · 보통 · 언젠가] — 서버 순서 그대로, `utils/wishItems.groupWishItemsByPriority`), 그 아래 "산 것"·"접은 것"은 접힌 묶음. 카드(`WishItemCard`)는 가격·올린 사람·배우자 의견 배지(`wishVoteBadgeClass` — 올린 사람의 의견은 없다)·링크·메모, 목표로 만든 물건은 목표 목록 캐시(`useGoals`)에서 찾은 진행률 링크. 열린 것만 버튼이 있다 — 배우자가 올린 물건엔 [좋아요 | 다시 생각해요](같은 의견을 다시 누르면 서버가 지운다), "샀어요"·"목표로 만들기"(이미 이었으면 숨김)·"접기"; 접은 것은 "되살리기". 카드 이름을 누르면 고치기 폼(`WishItemFormModal` — 이름·가격·우선순위·링크·메모, 링크는 http(s)만 — 서버 422와 같은 조건을 화면이 먼저 알린다, 지우기는 이은 가계부 내역·목표를 남긴다). "샀어요"(`WishBuyModal`)는 산 금액(가격으로 채움)·산 날(오늘)과 "가계부에도 지출로 적기"(기본 켬 — 카테고리 필수, 쓴 사람 `OwnerSegment` 기본 나, 결제·계좌는 거래 폼의 `PaymentSelect`·`AccountSelect`·`transactionPayment.ts`, 메모는 물건 이름)를 보내고, 적었으면 `TRANSACTION_RELATED_KEYS`도 무효화한다. "목표로 만들기"는 확인 뒤 `POST /wish-items/{id}/goal`, 목표 키(`financialGoals`·`dashboardBootstrap`·`dashboardAll`)를 무효화하고 응답의 `goal_id` 상세로 간다. 컴포넌트는 `components/wishItems/`

## 설정 (`/settings`)

헤더 톱니 아이콘으로 진입. 순서: 계정(화면 모드 시스템 설정/밝게/어둡게) → 내 홈 화면(`HomeCardsSection` — 홈 카드 켜고 끄기, 저장 중엔 보낸 값을 보이고 토글을 잠근다) → 가구·초대 → 각자 용돈(`AllowanceSection` — 사람마다 금액과 "남은 용돈 다음 달로 넘기기" 토글, 함께 저장 — 바꾼 금액은 이번 달부터, 지난 달은 그때 금액 그대로) → 알림(Gmail 연결 상태 배지 포함, 토글은 `NOTIF_PREF_GROUPS` 세 묶음 — 요약 메일·돈·일정 알림·부부 소식 — 으로 접혀 있고 제목 줄에 켜진 수. 새 알림 키는 묶음에도 넣는다, 테스트가 가드) → 부부 사진 → 고급(카테고리·거래 데이터 링크, 코칭 민감도 — 코칭 기준값 전부, 프리셋은 비율·가이드라인 16칸만 바꾸고 목표 페이스·남은 돈 저축·비상금 개월·큰 지출 알림 칸(배수·원 — 따로 묶어 그린다)은 그대로 둔다) → 태그(`TagSection` — 이번 달/올해/전체 태그별 지출 순액·건수 `GET /tags/summary`, 행마다 전체 거래 건수·반복거래 수(삭제·합치기 확인 문구도 반복거래를 함께 알린다), "지난 거래에 태그 붙이기"·태그별 "거래 골라 붙이기·떼기"(`TagAssignModal` — 지출 묶음 "거래 묶기"와 같은 모양: 기간·검색어로 고르고 **보이는** 선택만 적용, 붙이기는 그 태그가 없는 거래만·떼기는 붙은 거래만 후보, 원 거래가 남은 환불은 후보에서 뺌, 후보 쿼리 `tagAssignCandidates`는 `tags` 하위라 저장 뒤 `TRANSACTION_RELATED_KEYS`로 함께 갱신), 그 기간에 쓴 태그가 지출 큰 순으로 먼저, 10개까지만 보이고 나머지는 "N개 더 보기"; 태그를 누르면 거래 보기(`ledgerTagLink`)·이름 바꾸기(같은 이름이면 서버 409 → 합치기)·합치기·삭제(확인 모달) — 이름이 거래·반복거래 행에도 실려 있어 저장 뒤 `tags`·`transactionsAll`·`recurring`을 함께 무효화 — 반복거래를 빼면 옛 이름이 남은 수정 폼이 지운 태그를 되살린다) → 데이터 지키기(`DataSafetySection` — 전체 JSON 내려받기 `GET /settings/export`, 최근 30일 지운 거래 되돌리기(5건까지 보이고 "N건 더 보기"), 예약 작업 기록 `JobStatusList`, 최근 오류 `ErrorEventList` — `GET /settings/errors`, 같은 오류는 한 줄에 횟수, 5건까지 보이고 나머지는 펼침) → 로그아웃. 켜고 끄는 항목은 `settings/shared.tsx`의 `ToggleRow`
