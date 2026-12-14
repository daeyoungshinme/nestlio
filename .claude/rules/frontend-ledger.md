---
paths:
  - "frontend/src/components/transactions/**"
  - "frontend/src/components/schedule/**"
  - "frontend/src/pages/TransactionsPage.tsx"
  - "frontend/src/hooks/useLedger*"
  - "frontend/src/hooks/useTransactionActions.tsx"
  - "frontend/src/hooks/useEventActions.tsx"
  - "frontend/src/utils/refund.ts"
  - "frontend/src/utils/lastPayment.ts"
  - "frontend/src/utils/ownerSpending.ts"
  - "frontend/src/utils/dayCashflow.ts"
---

# 가계부 화면 (`/transactions`)

- `[내역 | 일정]` 세그먼트(`?view=`, 달력 위) + 월간 캘린더.
- 캘린더 칸(`LedgerDayCell`)도 탭을 따라 sm 이상에서 그날 거래 이름 또는 일정 제목을 2줄 + `+N`으로 미리 보여준다(문구 조립은 `ledgerCellPreview.ts`, 모바일은 내역=순액·일정=첫 제목 한 줄; 칸·상세 순액은 `utils/dayCashflow.ts` 한 기준 — 저축 제외).
- 날짜 클릭 → 아래 목록이 그날 이력 `LedgerDayDetail`(현재 탭 기준)로 바뀌고, 같은 날짜 재클릭·"한 달 전체"·달 이동으로 해제.
- 추가·수정은 아래 훅들의 독립 폼 모달.
- 일정 CRUD는 `hooks/useEventActions.tsx`, 거래 CRUD(추가 "취소"·삭제 "되돌리기" 토스트 포함 — 되돌리기는 `useRestoreDeletedTransaction`, 설정 › 데이터 지키기와 공유)는 같은 모양의 `hooks/useTransactionActions.tsx`.
- 거래 폼은 `TransactionForm`(배치) + `useTransactionForm`(상태) + `transactionPayment.ts`(결제 칸 값·선택지·카드↔계좌 규칙, 비활성 카드 판정, 저장 성공 뒤 마지막 결제 기억 — 순수 함수) + `TransactionFormFields`(선택 칸).
- '누가 썼나'(`OwnerSegment` [나 | 배우자 | 공통])는 '상세 입력' 밖에 있고, 새 지출의 결제·계좌는 사람별로 마지막 값을 기억한다(`utils/lastPayment.ts`, localStorage — **쓴 사람**(owner, 공통이면 기록한 사람) 키로 **저장 성공 뒤에만**(`onSubmit`이 `mutateAsync` Promise를 돌려줌), 프리필이 있으면 프리필 우선, 비활성 카드·계좌는 저장 시 뺌. '누가 썼나'를 바꾸면 결제·계좌를 직접 고르지 않은 한 그 사람의 마지막 값으로 바뀐다 — `changeOwner`).
- 가계부·계획 "가계부에 추가"의 '나'는 `/me`가 아니라 `useAuthStore`의 `userId`(서버가 깨어나는 동안 연 폼이 공통으로 저장되지 않게), 계획 항목에서 열면 그 항목의 사람(없으면 지출=나·수입=공통).
- 환불은 금액이 음수인 지출이라 부호 판단·표시는 `utils/refund.ts`(`isRefund`/`isLinkedRefund`/`hasRefunds`/`amountSign`/`absAmount`/`refundableAmount`)만 쓴다 — 목록은 "환불" 배지와 `+`, 입력은 항상 양수(서버가 부호를 붙인다), 기록은 수정 폼의 "환불 기록" → `RefundModal`.
  - 환불을 뺀 순액(카테고리 그룹·묶음 항목·묶음 총액·하루 합계·CSV 병합)은 음수일 수 있다 — `netExpenseLabel`("환불 N원")로 그리고 `-` 부호를 직접 붙이지 않는다. 좁은 요약(가계부 월 지출·사람별 칩·홈 용돈·월 흐름·계획 섹션)은 축약판 `netExpenseCompactLabel`, 순액으로 낸 사용 비율(계획 카테고리 예산 행 포함 — 서버도 0에서 자른다)은 `netExpensePct`로 0에서 자른다(월초에 환불만 들어오면 "-3만원"·"-10%"가 된다). 가계부 월 지출 칸은 순액이 음수면 지출 색을 쓰지 않는다.
  - 수정 폼에서 "환불 기록"을 하면 환불 모달만 닫고 수정 폼은 남긴다(저장 안 한 수정 보존) — 폼이 보는 `refunded_amount`만 늘린다(`useTransactionActions`).
  - 원 거래가 남은 환불(`isLinkedRefund`)의 수정 폼(`editingRefund="linked"`)은 카테고리·쓴 사람·결제/계좌·지출 묶음 칸을 숨기고 지금 값을 그대로 보낸다(서버가 다른 값이면 409). 환불이 기록된 지출의 수정 폼은 금액 아래에 환불 합을 미리 알린다(`refundedAmount`).
- 태그는 공용 `common/TagInput`(칩 + 입력칸 — Enter·쉼표로 붙이고 빈 칸 Backspace로 뗌, 한글 조합 중 Enter는 무시, 입력칸을 벗어나면 적던 이름도 붙임, 기존 태그 자동완성 `useTags`)으로 적는다. 이름 정리·중복 판정은 서버와 같은 기준의 `utils/tags.ts`. 없는 이름은 저장할 때 서버가 만들고 `QUERY_KEYS.tags`는 `TRANSACTION_RELATED_KEYS`라 거래 저장 뒤 다시 받는다. 폼 값 `tags`가 `null`이면(태그가 없던 옛 캐시 응답으로 연 수정 폼) 칸을 숨기고 보내지 않는다 — 서버가 기존 태그를 유지한다. 원 거래가 남은 환불은 칸을 숨기고 지금 태그를 그대로 보낸다. "자주 쓰는 항목" 즉시 등록은 태그를 싣지 않는다. 목록 행은 부가정보 줄 맨 앞에 `#태그`를 보인다.
- "대출 상환"(`LoanSelect`, 거래·반복거래 폼 공용)은 직접 등록한 대출이 있을 때 지출에만 보인다. 이자율이 없는 대출은 고를 수 없게 이유와 함께 남기고, 수정 폼은 그 거래로 줄어든 원금(`loan_principal`)을 알려 준다. 대출 잔액이 바뀌므로 `TRANSACTION_RELATED_KEYS`에 `loans`가 있다.
- 메모를 먼저 쓰고 카테고리가 비었으면 `GET /transactions/category-suggestion`(CSV 가져오기와 같은 추론)으로 제안 칩만 띄운다(자동 선택 안 함, 쿼리 키는 `recentTransactionsAll` 하위).
- 반복 거래 관리는 `RecurringManageSheet`. 폼(`RecurringForm`, 계획 "반복내역으로 등록"과 공유)도 '누가 썼나'·결제·계좌 칸을 거래 폼의 `TransactionFormFields`·`transactionPayment.ts`로 그린다 — 새 반복거래의 쓴 사람 기본값은 공통, 결제(카드·결제수단)는 지출만, 비활성이 된 카드는 저장 때 뺀다. 태그도 같은 `TagInput`으로 적고(자동 생성 거래에 붙는다), 수정 폼의 초기값에 `tags`가 없으면(옛 응답) 칸을 숨기고 보내지 않는다. 수정 폼은 "다음 회차부터 적용, 이미 기록된 내역은 그대로"를 알린다. 예정 반복거래 카드(`schedule/RecurringDueCards` — 일정 목록·날짜 상세 공용)의 "건너뛰기"는 확인 뒤 그 회차만 거래 없이 넘긴다(`POST /recurring/{id}/skip-next`, 본 회차를 함께 보내 낡은 화면이면 409).
- `?date=YYYY-MM-DD`로 그 날 선택(다른 달이면 그 달을 받을 때까지 상세는 스켈레톤), 검색어가 걸린 채 날짜를 고르면 상세 위에 검색창(`LedgerSearchInput`)을 남긴다.
- `?category=<id>&month=YYYY-MM`(`ledgerCategoryLink` — 코칭·절감 점검의 "이 카테고리 지출 보기")은 그 달 지출을 그 카테고리로 거른다`?tag=<id>&q=<태그 이름>`(`ledgerTagLink` — 설정 › 태그의 "이 태그 거래 보기")은 그 태그로 거르고 이름으로 "전체 기간에서" 검색한다(한 달 보기로는 다른 달 거래를 못 본다 — 검색어는 메모·카테고리·태그 이름에 걸리고, `35,000원`·`3만5천`처럼 금액으로 읽히면 금액이 같은 거래에도 걸린다 — `utils/money.parse_won`). `?settlement=YYYY-MM`(정산 알림·월간 메일의 "정산하기")은 그 달로 가서 정산 창을 연다(정산할 게 없어도 창은 뜬다 — 창 열림 상태는 가계부가 쥔다). (`?date=`·`?category=&month=`·`?recurring=manage`·`?tag=&q=`·`?settlement=`는 `hooks/useLedgerDeepLinks`가 한 번의 replace로 함께 소비 — 소비 훅을 파라미터마다 두면 같은 틱의 replace가 서로 덮어쓴다).
- 월 합계 아래 '누가 썼나 합계' 칩(`LedgerOwnerChips` — 합계는 `utils/ownerSpending.ts`, "나" 먼저 순서·라벨은 같은 파일의 `meFirst`/`personLabel` — 공통·나·배우자 지출, 누르면 사람 필터)이 있다. 그 아래 부부 정산 한 줄(`LedgerSettlementCard`, `GET /settlement` — 두 사람일 때만, 보낼 돈·정산 기록·누가 냈는지 모르는 공통 지출·명의자 없는 계좌·카드 지출이 모두 없으면 숨김. 명의자 없는 계좌·카드로만 냈으면 "보낼 돈 없음" 이유를 한 줄로 보이고, 창에서 계좌·카드별 건수·금액과 "자산에서 명의자 정하기" 링크)을 누르면 근거 거래 모달(부담 비율 한 줄 + "비율 바꾸기" — 내 부담 %를 적으면 배우자는 나머지, 보고 있는 달부터 `PUT /settlement/share`)에서 "정산했어요"(본 금액을 보내 낡았으면 409 → 다시 받음)·"정산 취소". 정산한 뒤 거래가 바뀌면 "정산 뒤 바뀜 · 더 보낼 돈". `QUERY_KEYS.settlementAll`은 거래·자산(계좌·카드 명의자)·카테고리·사용자 묶음이 모두 무효화한다.
- 목록 필터(`LedgerListControls`의 시트 — 구분·지출유형·카테고리·사람·금액 범위·결제(카드/계좌)·출처·태그(태그가 있을 때만))는 상태 `useLedgerFilterState`와 파생 목록 `useFilteredLedger`로 나뉘어 있다(`hooks/useLedgerFilters.ts`). 한 달 보기는 받은 한 달치를 화면이 거르고, 검색어가 있을 때 "전체 기간에서"를 고르면 기간 없이 검색어 + 서버가 아는 필터(`ledgerServerFilters`)를 보내 서버가 최근 500건까지 준다(`truncated`면 안내, 합계는 전체 기준 — 달력·월 합계는 그대로 그 달). 금액 범위는 절댓값(환불도 양수로), 계좌 필터는 그 계좌를 결제계좌로 둔 카드 거래도 포함 — 서버 `transaction_report_service.list_filter_conditions`와 같은 기준. 검색어가 걸린 거래 목록은 영속 캐시에 남기지 않는다(`shouldPersistQueryKey`).
- 거래를 추가하면(`useCreateTransaction` — 가계부·홈·계획 공용) 이미 있는 내역과 겹치는지 따로 물어, 겹치면 "이미 있는 내역 같아요" 토스트("방금 것 지우기")를 띄운다. 조회 실패는 무시한다.
- 탭 위 한 줄 "두 번 적은 것 같은 내역 N쌍"(`DuplicateReviewCard`, 내역 보기에서 후보가 있을 때만, 거래 데이터 화면의 가져오기 결과 아래에도)은 쌍마다 한쪽 지우기(보통 거래 삭제 — 되돌리기 토스트)나 "둘 다 맞아요". 키 `transactionDuplicates`는 `recentTransactionsAll`과 같은 묶음이 무효화한다.
- "한꺼번에 고치기"(`BulkEditModal`, 목록 바로 위 건수 줄)는 **지금 보이는(필터·검색이 걸린) 목록**의 거래 여러 건에 같은 카테고리·쓴 사람·결제(카드 또는 계좌)를 적는다(`POST /transactions/bulk-edit`). "그대로 두기"인 칸은 보내지 않는다(쓴 사람 `null`은 공통). 바꿀 수 없거나 이미 그 값인 거래는 `bulkEdit.ts`가 서버와 같은 기준으로 미리 뺀다 — 하나라도 안 되면 서버가 전부 거부하므로 서버 규칙을 바꾸면 같이 바꾼다.
- 사람 필터(전체/나/배우자/공통)는 **기록한 사람이 아니라 실제로 쓴 사람**(`owner_user_id`, 공통=null) 기준이고 카테고리 분해도 `owner=`로 같은 축을 쓴다
