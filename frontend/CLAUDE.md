# Frontend CLAUDE.md

React + TypeScript + Vite + Tailwind SPA. growlio(`d:\project\growlio\frontend`)의 디자인 시스템·컴포넌트 컨벤션·인증 방식을 이식했다 — **새 UI를 만들 때는 먼저 growlio에 유사한 화면/컴포넌트가 있는지 확인하고 패턴을 맞춘다.** Capacitor·Sentry·서비스워커(오프라인)는 의도적으로 없다. `public/manifest.webmanifest`로 홈 화면 설치만 지원한다.

## Commands

Node 22(`.nvmrc`). 모두 `frontend/`에서 실행.

```bash
npm install
npm run dev                 # Vite 5273(VITE_DEV_PORT로 변경), /api/*·/media/*·/healthz → 8899 프록시(VITE_BACKEND_PORT)
npm run build               # tsc -b && vite build → dist/
npm run typecheck           # tsc -b --noEmit — 루트 tsconfig.json은 references만 있어 -b 없이 돌리면 0개 파일을 검사하고 통과한다
npm run lint                # oxlint --deny-warnings — 경고 1건도 CI 실패
npm run test                # vitest run (test:watch = 워치, test:coverage = 커버리지 리포트 — 게이트 없음)
npm run generate:api-types  # 백엔드 스키마 → src/types/api.generated.ts (아래)
npm run generate:icons      # public/favicon.svg → PNG/ICO
```

백엔드까지 함께 띄우려면 루트 `dev.sh`/`dev.bat`.

- 타입체크는 `strict: true`. oxlint(`.oxlintrc.json`)는 `correctness` 전체 + `react/rules-of-hooks`·`react/exhaustive-deps`·`react/button-has-type`·`import/no-cycle`·`import/no-self-import`이 error(정본은 `.oxlintrc.json`). vitest는 `TZ=Asia/Seoul`로 돈다(`vite.config.ts`) — 날짜 테스트는 `toISOString()`(UTC) 대신 `utils/date`의 로컬 날짜 헬퍼를 쓴다.
- **아이콘**: 소스는 `public/favicon.svg` 하나다(앱 accent와 별개인 브랜드 마크). 수정하면 `npm run generate:icons`를 직접 돌려 `public/icons/*.png`·`favicon.ico`를 재생성한다 — 빌드에 포함되어 있지 않다.

## 환경 변수 (`frontend/.env`, `.env.example` 참고)

- `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY` — growlio와 같은 Supabase 프로젝트. 배포 시 `render.yaml`이 주입.
- `VITE_GROWLIO_APP_URL` — 비면 growlio 딥링크 CTA를 숨긴다(`src/constants/growlio.ts`).

> **빈 화면 주의**: `.env` 값은 빌드 시 번들에 굳는다. `.env`가 없거나 오래된 채로 `npm run build`하면 `src/lib/supabase.ts`가 모듈 로드 단계에서 throw해 React 마운트 전에 죽는다 — `ErrorBoundary`도 못 잡아 **에러 표시 없는 완전한 빈 화면**이 된다. `.env`를 바꿨으면 재빌드한다(`npm run dev`는 매번 새로 읽는다).

## API 타입과 드리프트 가드

- **정본 타입은 손으로 쓴 `src/types/index.ts`** 다. `src/types/api.generated.ts`는 백엔드 OpenAPI에서 생성한 추적용 참조 산출물이다.
- `app/schemas/*.py`를 바꾼 PR은 `npm run generate:api-types`(백엔드를 띄우지 않고 `app.openapi()` 덤프; `.venv`를 쓰려면 `PYTHON`에 **절대 경로**, 예: Git Bash에서 `PYTHON="$(cd .. && pwd -W)/.venv/Scripts/python.exe"` — 스크립트가 저장소 루트를 cwd로 python을 실행해 `../.venv` 같은 상대 경로는 ENOENT)로 갱신해 함께 커밋한다 — 안 하면 CI `api-types-drift`가 `git diff --exit-code`로 실패한다. 백엔드가 떠 있으면 `generate:api-types:live`도 된다.
- 그다음 `types/index.ts`를 diff에 맞춰 사람이 고친다. 잊으면 `src/types/apiDrift.check.ts`가 손 타입과 생성 타입의 **필드 이름**과 **문자열 리터럴 유니온 값 집합**이 어긋날 때 `tsc`를 실패시킨다 — 백엔드 `Literal`에 값을 추가하면 손 타입 alias와 그 라벨 맵(`Record<X, string>`)까지 맞춰야 한다. 손 타입을 새로 추가하면 이 파일 목록에도 한 줄 추가한다.
- 백엔드가 `str`로 열어 둔 필드를 손 타입에서만 좁히면 가드가 못 잡는다 — 좁히려면 백엔드 출력 스키마도 `Literal`로 맞춘다.

## Absolute Rules

- **색상/상태**: 상태(`ok`/`warn`/`critical`, `info`/`warning`/`critical`), 카테고리 fixed/variable, 수입/지출 색은 항상 `utils/colors.ts` 함수로 가져온다. 컴포넌트에 `status === "critical" ? "text-red-600" : ...`를 직접 쓰지 않는다. 금액 부호 색 `amountToneClass`, accent 테두리 버튼·칩 `accentOutlineClass`, 단독 에러 문구 `errorMessageTextClass`, amber 주의/제안 `cautionTextClass`/`cautionCalloutClass`/`cautionCalloutTextClass`. 성공·에러 콜아웃 `successCallout*`/`errorCallout*`, 삭제·제거 같은 파괴적 동작 `dangerActionClass("outline"|"solid"|"hover"|"menu"|"icon")`, recharts 툴팁 `chartTooltipStyle(isDark)`, 할일·일정 "담당 X" 배지 `assigneeBadgeClass`·반복 주기 같은 중립 배지 `neutralBadgeClass`. raw `red-*`/`rose-*`도 CI grep 가드가 `colors.ts` 밖에서 실패시킨다.
- **accent**: `src/index.css` `@theme`의 `primary` 토큰(emerald 계열). 버튼·링크·hover·아이콘·배지에 raw `emerald-*`/`indigo-*`를 쓰지 않는다 — CI grep 가드가 `colors.ts` 밖의 사용을 실패시킨다.
- **금액**: 백엔드 응답의 `Decimal` 문자열 그대로 다루고, 표시 시점에만 `utils/format.ts`의 `formatKrw`/`formatKrwCompact`. 중간에 `parseFloat` 등으로 반올림하지 않는다. 표기 기준: 요약·헤더·차트 범례처럼 규모만 보면 되는 곳은 `formatKrwCompact`(아주 좁은 캘린더 셀·축은 `formatKrwAxis`), 항목 행·폼·툴팁처럼 정확한 값이 필요한 곳은 `formatKrw` — 만원 단위 반올림이라 "65,000원"이 "7만원"이 된다. 입력은 `common/AmountInput`(격자형은 `amountInputProps`). 수익률은 `formatReturnPct`(소수 첫째 자리, `signed`면 양수에 +).
- **긴 안내 문단**: 화면 하단 설명은 `common/CollapsibleHint`(모바일 한 줄 + "자세히").
- **터치 타깃**: 단독 액션 버튼은 `constants/uiSizes.ts`의 `TOUCH_TARGET_MIN`(44px), 조밀한 배지/탭은 `TOUCH_TARGET_COMPACT_MOBILE_ONLY`(36px). `Button`에 `!min-h-0 !py-1` 같은 override로 깎지 않는다. 글자는 `text-[11px]` 미만 금지 — 좁은 곳은 `formatKrwCompact`로 줄인다.
- **로딩·실패 vs 없음**: 쿼리 데이터가 아직 없거나 실패한 상태를 빈 상태("~이 없어요")로 그리지 않는다 — `common/QueryBoundary`(카드 안이면 `compact` + `SkeletonCard bare`)로 감싼다. 반대로 **데이터가 있으면 재요청이 실패해도 에러 화면으로 바꾸지 않는다**(`isError && data === undefined`일 때만 에러) — 바꾸면 안에서 열린 폼 모달이 언마운트돼 입력이 날아간다. 직접 분기하는 화면(`DashboardPage`·`AnnualPlanPanel` 등)도 같은 규칙. 확인 모달은 뮤테이션 `isPending`을 `ConfirmModal`의 `loading`으로 넘겨 연타를 막는다.
- **페이지 제목**: `Header.tsx`가 `<h1>`로 보여준다(`pageTitleFor`). 페이지 컴포넌트에 제목 `h1`을 두지 않는다.
- **label 연결**: `FormInput`은 알아서 한다. 직접 쓰는 `<label>` + `<select>`/`<textarea>`는 `useId()`로 `htmlFor`/`id`를 건다(정적 id 금지). 칩 묶음은 `role="group"` + `aria-labelledby`.
- **입력 스타일**: `constants/inputStyles.ts`의 `INPUT_SM`/`INPUT_MD`/`LABEL_SM`/`LABEL_MD`를 재사용한다.
- **쿼리 키**: `constants/queryKeys.ts`의 `QUERY_KEYS`만 쓴다(배열 리터럴 금지 — 무효화 누락 방지).
- **무효화·에러 토스트**: 여러 키는 `utils/queryClient.ts`의 `invalidateKeys(qc, keys)`로, 묶음은 `constants/queryKeys.ts`의 `*_RELATED_KEYS`(`ASSET`·`CATEGORY`·`USER`·`TRANSACTION`·`PLAN`)를 쓴다(반복거래 묶음 `RECURRING_RELATED_KEYS`는 그 뮤테이션만 쓰므로 `hooks/useRecurringMutations.ts` 안에 있다). 뮤테이션 실패 토스트는 전역 `createMutationCache`가 띄우므로 `onError: (err) => toast(extractErrorMessage(err), "error")` 같은 같은-문구 핸들러는 두지 않는다(문구가 다르거나 부수효과가 있을 때만). `staleTime`은 전역 기본값이 `STALE_TIME.SHORT`라 다를 때만 적는다. 계획 쿼리는 `hooks/usePlanQueries`.
- **참조 데이터**: 계좌·결제카드·지출 묶음·카테고리·저축상품·유저는 `hooks/useReferenceData.ts`의 `useAccounts`/`useCards`/`useExpenseProjects`/`useCategories`/`useSavingsProducts`/`useUsers`/`useMe`로만 조회한다. 순자산은 같은 파일의 `useNetWorth`, 할일·일정 목록은 `hooks/useScheduleQueries.ts`의 `useTodos`/`useEvents`.
- **탭 파라미터**: `?tab=`·`?view=`·`?section=`으로 고르는 탭은 `hooks/useTabParam`(유효성·기본값·replace, `pinDefault`·`legacyKeys`)으로 읽고 바꾼다.
- **영속 쿼리 캐시**: `main.tsx`의 `PersistQueryClientProvider`가 `PERSIST_QUERY_KEYS`(`constants/queryConfig.ts`) 응답을 localStorage에 24시간 보관해 재방문 시 즉시 그린다. 이 키들의 **응답 형태를 호환되지 않게 바꾸면**(필드 이름·타입 변경, 필수 필드 추가) `main.tsx`의 `buster`를 올린다 — 안 올리면 구 캐시가 최대 24시간 렌더돼 깨진다(필드 삭제만이면 보통 불필요). `DEFAULT_GC_TIME`은 `PERSIST_MAX_AGE` 이상으로 둔다.
- **다크모드**: `<html>`의 `.dark` 클래스(Tailwind v4 — `src/index.css`의 `@custom-variant dark`, 설정 파일 없음), `stores/themeStore.ts` — 저장값이 없으면 `prefers-color-scheme`.

## 구조 (`src/`)

- Import는 `@/` alias(`@/* → src/*`).
- 데이터 흐름: `api/client.ts`(axios + JWT 인터셉터) → `api/<리소스>.ts`(백엔드 라우터와 대체로 1:1) → 컴포넌트의 `useQuery`/`useMutation`. 여러 화면이 공유하는 것만 `hooks/`로 감싼다(`useCrudMutations`, `useRecurringMutations`, `useInvalidateTransactionRelated`, `useEventActions`·`useTodoActions`·`useTransactionActions`(삭제 확인은 공용 `useConfirmDelete`) 등). 할일·일정 완료 체크는 `common/CompleteCheckbox`, 연간계획 폼의 기간·월별 금액은 `financialPlan/PlanPeriodFields`(`MonthRangeSelect`) + `usePlanPeriodTargets`. Zustand(`stores/authStore`, `themeStore`)는 서버 캐시와 무관한 클라이언트 상태만.
- 컴포넌트: 페이지별 디렉토리(`home/`, `dashboard/`, `transactions/`, `plan/`, `financialPlan/`, `accounts/`, `categories/`, `settings/`, `schedule/`, `review/`, `todos/`, `expenseProjects/`)는 대체로 그 페이지 전용이다. 공용은 `common/`(growlio에서 옮긴 `Button`/`Modal`/`ConfirmModal`/`Tabs`/`FormInput`/`EmptyState` 등 + `CategoryPicker`, `GrowlioImportModal`, `QuickAddFab`, `MonthPicker`, `CollapsibleGroup`, `StatusBadge`, 회색 바탕 [A | B] 단일 선택 `SegmentedControl`(거래 유형·누가 썼나·상품 유형·가계부 필터 — `size` lg/md/sm, `layout` fill/fit/scroll, `role="group"` + `aria-pressed`)), 셸은 `layout/`(`AppLayout`/`Sidebar`/`Header`/`BottomNav`, 헤더 아래 `ServerWakingBanner` — 잠든 백엔드를 깨우는 중 안내, 판정은 `utils/serverWaking.ts`가 `api/client.ts` 인터셉터에서: 마지막 응답 뒤 14분이 지났거나 첫 요청이 3초를 넘기면, 또는 응답 없음(오프라인 제외)·게이트웨이 502/503/504 — 본문에 JSON `detail`이 있는 502/503은 앱이 낸 오류(growlio·인증 서버 장애)라 제외(`isGatewayFailure`). 그런 GET은 axios-retry가 시도마다 타임아웃을 새로 주고(`shouldResetTimeout`) 3회 다시 보낸다. 쓰기(POST/PUT/PATCH/DELETE)는 잠들었을 법하면(`mightBeAsleep`) 먼저 `/healthz`가 응답할 때까지(2초 간격, 최대 90초 — 3초를 넘기면 배너) 기다렸다 보낸다 — 잠든 서버에 보낸 쓰기가 타임아웃돼도 깨어난 뒤 처리돼 재저장 시 중복되기 때문. `/healthz`는 Vite 프록시·`render.yaml` rewrite가 백엔드로 넘긴다). 최상위 `ErrorBoundary`·`Toaster`(`nestlio:toast` 이벤트).

### 인증

- `stores/authStore.ts`가 `supabase.auth.signInWithPassword`로 로그인하고 `api/client.ts`가 `Authorization: Bearer`를 붙인다. 401이면 `refreshSession()`으로 1회 재시도, 그래도 실패하면 `nestlio:session-expired` 이벤트 → `App.tsx`가 로그아웃.
- 403 + `REMOVED_USER_DETAIL`(가구에서 제외된 계정)도 자동 로그아웃 — 문자열이 백엔드 `user_service.REMOVED_USER_DETAIL`과 정확히 같아야 한다.
- 공개 가입 폼은 없다. 같은 Supabase 프로젝트 계정으로 로그인하면 정원(2명)까지 백엔드가 자동 등록하고, 계정이 없는 배우자는 초대 링크 `/invite/accept?token=...`(`InviteAcceptPage`, `supabase.auth.signUp`) → 이메일 확인 `/auth/callback`(`AuthCallbackPage`)으로 가입한다. growlio의 `/find-account`·`/forgot-password`·`/reset-password`는 없다.

### 라우트 (`App.tsx`)

공개: `/login`, `/invite/accept`, `/auth/callback`. 나머지는 `AppLayout` 하위 `PrivateRoute`. 미매칭은 `/`로.

| 경로 | 페이지 | 메모 |
|---|---|---|
| `/` | `DashboardPage` | 항상 이번 달 기준: (예약 작업이 하루 넘게 멈췄으면 bootstrap `jobs_stale` → `JobsStaleBanner`) → (월초 1~7일) `MonthlyRetrospectiveCard`(펼치면 각자 모은 돈·계획 대비 실적·넘친 카테고리·"이번 달에 해볼 것" 링크 — 월간 메일 `email_templates.retrospective_links`와 같은 목적지) → `HomeGoalHero`(대표 목표 — 통합 목표, 없으면 순자산 목표가 있으면 그것, 함께 모은 돈·저축 리더·응원 보내기, 카드·응원 모두 목표 상세로, 스파크라인은 sm 이상만) → `MonthFlowCard`(앞으로 쓸 수 있는 돈 `MonthOutlook` + 계획 대비 미니 막대 + `InvestSurplusCard embedded`) → `AllowanceCard`(각자 용돈 — 설정에서 정한 사람만, 없으면 안 그림) → `CoachingInsights`(상위 2개, 위 카드와 겹치는 `budget_overrun`·`savings_execution`은 숨김) → `SavingsReviewLinkCard` → `TodayScheduleCard` → `TodoCard`. 배우자 응원은 `utils/cheers.ts::latestPartnerCheer` |
| `/transactions` | 가계부 | `[내역 \| 일정]` 세그먼트(`?view=`, 달력 위) + 월간 캘린더. 캘린더 칸(`LedgerDayCell`)도 탭을 따라 sm 이상에서 그날 거래 이름 또는 일정 제목을 2줄 + `+N`으로 미리 보여준다(문구 조립은 `ledgerCellPreview.ts`, 모바일은 내역=순액·일정=첫 제목 한 줄; 칸·상세 순액은 `utils/dayCashflow.ts` 한 기준 — 저축 제외). 날짜 클릭 → 아래 목록이 그날 이력 `LedgerDayDetail`(현재 탭 기준)로 바뀌고, 같은 날짜 재클릭·"한 달 전체"·달 이동으로 해제. 추가·수정은 아래 훅들의 독립 폼 모달. 일정 CRUD는 `hooks/useEventActions.tsx`, 거래 CRUD(추가 "취소"·삭제 "되돌리기" 토스트 포함 — 되돌리기는 `useRestoreDeletedTransaction`, 설정 › 데이터 지키기와 공유)는 같은 모양의 `hooks/useTransactionActions.tsx`. 거래 폼은 `TransactionForm`(배치) + `useTransactionForm`(상태) + `transactionPayment.ts`(결제 칸 값·선택지·카드↔계좌 규칙, 비활성 카드 판정, 저장 성공 뒤 마지막 결제 기억 — 순수 함수) + `TransactionFormFields`(선택 칸). '누가 썼나'(`OwnerSegment` [나 | 배우자 | 공통])는 '상세 입력' 밖에 있고, 새 지출의 결제·계좌는 사람별로 마지막 값을 기억한다(`utils/lastPayment.ts`, localStorage — **쓴 사람**(owner, 공통이면 기록한 사람) 키로 **저장 성공 뒤에만**(`onSubmit`이 `mutateAsync` Promise를 돌려줌), 프리필이 있으면 프리필 우선, 비활성 카드·계좌는 저장 시 뺌. '누가 썼나'를 바꾸면 결제·계좌를 직접 고르지 않은 한 그 사람의 마지막 값으로 바뀐다 — `changeOwner`). 가계부·계획 "가계부에 추가"의 '나'는 `/me`가 아니라 `useAuthStore`의 `userId`(서버가 깨어나는 동안 연 폼이 공통으로 저장되지 않게), 계획 항목에서 열면 그 항목의 사람(없으면 지출=나·수입=공통). 환불은 금액이 음수인 지출이라 부호 판단·표시는 `utils/refund.ts`(`isRefund`/`amountSign`/`absAmount`/`refundableAmount`)만 쓴다 — 목록은 "환불" 배지와 `+`, 입력은 항상 양수(서버가 부호를 붙인다), 기록은 수정 폼의 "환불 기록" → `RefundModal`. 메모를 먼저 쓰고 카테고리가 비었으면 `GET /transactions/category-suggestion`(CSV 가져오기와 같은 추론)으로 제안 칩만 띄운다(자동 선택 안 함, 쿼리 키는 `recentTransactionsAll` 하위). 반복 거래 관리는 `RecurringManageSheet`. `?date=YYYY-MM-DD`로 그 날 선택(다른 달이면 그 달을 받을 때까지 상세는 스켈레톤), 검색어가 걸린 채 날짜를 고르면 상세 위에 검색창(`LedgerSearchInput`)을 남긴다. `?category=<id>&month=YYYY-MM`(`ledgerCategoryLink` — 코칭·절감 점검의 "이 카테고리 지출 보기")은 그 달 지출을 그 카테고리로 거른다(`?date=`·`?category=&month=`·`?recurring=manage`는 `hooks/useLedgerDeepLinks`가 한 번의 replace로 함께 소비 — 소비 훅을 파라미터마다 두면 같은 틱의 replace가 서로 덮어쓴다). 월 합계 아래 '누가 썼나 합계' 칩(`LedgerOwnerChips` — 합계는 `utils/ownerSpending.ts`, "나" 먼저 순서·라벨은 같은 파일의 `meFirst`/`personLabel` — 공통·나·배우자 지출, 누르면 사람 필터)이 있다. 사람 필터(전체/나/배우자/공통)는 **기록한 사람이 아니라 실제로 쓴 사람**(`owner_user_id`, 공통=null) 기준이고 카테고리 분해도 `owner=`로 같은 축을 쓴다 |
| `/transactions/import` | 거래 데이터 | CSV 내보내기·가져오기(업로드 때 지출 묶음 항목을 골라 파일의 지출을 한 번에 묶을 수 있음 — 진행 중 묶음이 있을 때만 보임). 진입은 설정 › 고급뿐 |
| `/categories` | 카테고리 관리 | 메뉴에 없음 — 설정 › 고급·계획 섹션의 "카테고리" 버튼에서만 진입 |
| `/accounts` | 자산 | 계좌(결제카드 `CardsSection` 포함)/저축·투자/부동산/대출 4개 `CollapsibleGroup`(접힌 섹션은 마운트·쿼리 안 함). `?section=`. 맨 위 `GrowlioPushFailuresBanner`(growlio 반영을 포기한 저축·투자 입출금이 있을 때만, 다시 보내기). 상단 `AccountsSnapshotCard`의 "전체 동기화"가 **growlio 잔액 동기화의 유일한 수동 진입점**. 네 섹션은 같은 골격 — 상태·뮤테이션 `hooks/useAssetSection`(대출은 가져오기·행 동기화 없음) + `AssetSectionShell`, 행 `AssetRow`(growlio 배지·행 동기화 버튼·마지막 동기화 시각), 저축·부동산 행 조각 `productRowParts`(유형·목표 배지, 원금/매입가 줄), 폼은 섹션마다 `*FormModal.tsx`. 결제카드 `CardsSection`도 `useAssetSection`(가져오기·동기화 없음)과 `CardFormModal.tsx`를 쓰되, 계좌 섹션 안의 하위 목록이라 `AssetSectionShell` 대신 제목 줄을 직접 그린다 |
| `/plan` | `PlanPage` | `[이번 달 \| 연간]`(`?view=`). 아래 "계획 화면" 참고 |
| `/goals`, `/goals/:id` | `GoalsPage`(→ `financialPlan/GoalsTab`, 카드 `GoalListCard`), `GoalDetailPage`(카드는 `financialPlan/goalDetail/`) | 재무목표·챌린지·순자산 목표·통합 목표. 상세 맨 위 `GoalAchievedBanner`(달성 시 축하 + 보관(연결이 있으면 확인 모달에서 연결 풀기 여부 선택 — 해제해도 안 되살아남)·다음 목표 만들기(`/goals?new=goal` — `GoalsTab`이 소비해 새 목표 폼), 순자산·통합은 금액 올리기 안내, 보관한 목표면 해제), 응원·시나리오·growlio 인사이트. 목록은 진행 중 → 달성한 목표(`utils/goalStatus.ts::isGoalDone` — 배너와 같은 기준) → 보관함(`archived_at`) 접이식. 보관 목표는 홈 bootstrap에 아예 안 온다. 순자산·통합 목표는 가구당 하나, 목록·홈 Hero에서 항상 맨 앞(`pinHouseholdGoalsFirst` — 통합 > 순자산). 통합 목표 구성은 `financialPlan/CombinedMembersList`(카드 compact·상세 공용, growlio 구성은 동기화 시각 표시, 상세에서 내 값 "지금 동기화") |
| `/review` | `SavingsReviewPage` | 절감 점검 `[소비 \| 보험 \| 연말정산]`(`?tab=`). 연말정산 탭(`CardDeductionSection`)은 쿼리가 따로이고, 키 `cardDeduction`은 총급여가 localStorage에 남지 않게 `dashboardAll` 밖에 두고 `*_RELATED_KEYS` 묶음에 넣는다(11~2월엔 `SavingsReviewLinkCard`에 바로가기 줄). 주 메뉴에 없음 — 홈·계획 "실적 분석"의 `SavingsReviewLinkCard`로 진입. 컴포넌트는 `components/review/`(보험 계약 폼 `InsurancePolicyFormModal` + 순수 변환 `insurancePolicyDraft.ts`, 특약 `RiderListEditor`, 보장 현황 `CoverageStatusTable`·적정 기준 `InsuranceTargetsModal`). 쿼리 키 `savingsReview`는 `dashboardAll` 하위라 거래·계획·반복·카테고리·이름·임계값 변경에 자동 갱신되고, 보험 계약·적정 기준 저장만 `savingsReviewAll`을 직접 무효화한다 |
| `/todos` | `TodosPage` | 부부 할일 `[진행 중 \| 완료]`(`?tab=`) + 담당 필터 전체/나/배우자/공동(나·배우자는 담당자가 그 사람인 것만, 공동은 담당자 없음만 — 단 각자 완료 할일은 나·배우자·공동 모두에, 내 몫이 남았으면 "내 차례" 배지). 진행 중은 `sortOpenTodos`(우선순위 긴급 → 기한 긴급도 지남→오늘→3일 이내 → 우선순위 높음→보통→낮음 → 기한순) 순이고 홈 `TodoCard` 상위 3개도 같은 순서. 배지는 우선순위 `TodoPriorityBadge`(깃발, 보통은 없음)·긴급도 `todoUrgencyLabel`. 주 메뉴에 없음 — 홈 `TodoCard`로 진입. CRUD·완료는 `hooks/useTodoActions.tsx`, 표시 규칙은 `utils/todos.ts`. "각자 완료" 옵션(공동 할일만)은 두 사람이 각자 체크해야 완료 — 체크박스는 내 몫 기준(`isCheckedBy`), 진행 라벨 `completionProgressLabel`. 반복 할일은 회차마다 항목이 하나이고 완료하면 다음 회차가 새 항목으로 생긴다 |
| `/expense-projects`, `/:id` | `ExpenseProjectsPage`, `ExpenseProjectDetailPage` | 지출 묶음(결혼 준비 등 여러 달에 걸친 지출). 주 메뉴에 없고 가계부 상단 "지출 묶음" 버튼으로 진입. 상세는 총액·예산(`ProjectBudgetBar`)·사람별 합계·항목별 거래, "거래 묶기"(`ProjectAssignModal` — 지난 지출을 검색해 일괄 묶기·옮기기·풀기, **보이는** 선택만 적용). 컴포넌트는 `components/expenseProjects/`. 거래 폼은 지출일 때 `ProjectItemSelect`로 항목을 고른다(진행 중 묶음이 있을 때만 보임, "자주 쓰는 항목" 즉시 등록에는 싣지 않음). 저장·일괄 묶기는 `EXPENSE_PROJECT_RELATED_KEYS` |
| `/settings` | 설정 | 헤더 톱니 아이콘으로 진입. 순서: 계정(다크모드 스위치) → 가구·초대 → 각자 용돈(`AllowanceSection`) → 알림(Gmail 연결 상태 배지 포함) → 부부 사진 → 고급(카테고리·거래 데이터 링크, 코칭 민감도) → 데이터 지키기(`DataSafetySection` — 전체 JSON 내려받기 `GET /settings/export`, 최근 30일 지운 거래 되돌리기, 예약 작업 기록 `JobStatusList`) → 로그아웃. 켜고 끄는 항목은 `settings/shared.tsx`의 `ToggleRow` |

레거시 리다이렉트(지우지 않는다 — 외부 링크·메일 딥링크): `/calendar`·`/budgets`·`/recurring` → `/transactions`, `/schedule` → `/transactions?view=일정`(`LegacyScheduleRedirect`), `/financial-plan`(구 `?tab=`/`?view=` 포함) → `/goals` 또는 `/plan?view=`(`LegacyFinancialPlanRedirect`), `/reports/yearly` → `/plan?view=연간&section=분석`, `/transactions/:id/edit` → `/transactions`.

**새 페이지를 추가하면** `constants/routes.ts`의 `ROUTES`, `App.tsx`의 `<Route>`, `constants/nav.ts`를 함께 갱신한다(경로 문자열은 `ROUTES`로만 참조). `PRIMARY_NAV_ITEMS`(홈/가계부/계획/목표/자산)가 `BottomNav`·사이드바의 유일한 메뉴이고("더보기" 없음), 헤더 타이틀은 `PAGE_TITLES`에서 가장 긴 경로 prefix로 고른다.

### 계획 화면 (`/plan`)과 목표

- 두 뷰 모두 `PlanBalanceSummary` → `PlanSectionAccordion`(수입/고정/변동/비정기/저축·투자 섹션, 펼치면 편집 패널) 골격. `CashflowPlanTab`이 `view: "monthly" | "annual"`로 그리고(이번 달 본문은 `CashflowPlanMonthView` — 상태·뮤테이션 `useCashflowMonthActions`, 모달 `CashflowPlanMonthOverlays`), 연간은 `AnnualPlanPanel`(항목이 없으면 `PlanYearStartWizard`, 맨 아래 `YearlyReportSection` "실적 분석").
- **이번 달 뷰는 연간계획의 한 달 단면이다** — `CashflowPlanItemOut.id`가 연간 항목 id이고, 금액 수정은 연간계획의 그 달 값을, 삭제는 그 달 금액만 바꾼다(`deleteCashflowPlanItem({id, yearMonth})`). 저장 후 `PLAN_RELATED_KEYS`(`cashflowPlanAll`·`annualPlanAll`·`dashboardAll`)를 **함께** 무효화한다. 항목 행(`CashflowPlanItemRow`/`AnnualPlanItemRow`)은 이름 영역을 누르면 바로 수정 폼, 연간 월별 입력(`AnnualPlanMonthlyGrid`)은 2열(sm 3열) 격자 + "매달 같은 금액"/"총액 균등분배" 프리셋. 백엔드 모델은 [app/services/CLAUDE.md](../app/services/CLAUDE.md)의 "계획 원본은 연간계획 하나".
- 카테고리별 예산은 이번 달 뷰의 고정/변동/비정기 패널 안에 있고, 예산 대비 실적은 `GET /cashflow-plan`·`GET /annual-plan` 응답의 `category_budgets`로 온다(`/budgets` 라우터는 없다).
- 저축·투자 섹션은 `SavingsInvestmentPlanPanel`(상품별 월 계획 대비 실적, 행 `SavingsPlanProductRow`). 상품 계획액은 백엔드가 계산한다 — 그 해 `SavingsProductAnnualPlan`이 있으면 기간 밖 달 0·기간 안은 그리드 값, 없으면 `monthly_saving_amount`. 목표에 연동된 상품의 계획도 여기서 편집한다 — 연동 목표의 월 저축액은 상품 계획 합이라 목표 폼은 읽기 전용으로 보여준다. 상품 추가·수정 폼은 자산 탭과 공유하는 `accounts/SavingsProductFormModal.tsx`(`monthly_saving_amount`는 신규 등록에만). 계획 화면에는 growlio 동기화 버튼을 두지 않는다(자산 탭으로 일원화).
- 목표 vs 계획 분리 기준: 계획은 가구 전체의 **달력월** 기준, 목표는 각자의 목표일 기준이다. 또 흡수/분리를 고민할 때는 "같은 달력월 기준으로 계획 대비 실적을 비교하는가"로 판단한다.
- 목표 폼(`GoalFormModal` — 초안·유형 토글·저장 판정만, 입력 화면은 `financialPlan/goalForm/`의 유형별 `*GoalFields`(장기 목표는 단계별 `LongTermBasicsStep`/`LongTermFundingStep`/`LongTermPlanStep`), 공용 `goalFormShared`(growlio 불러오기 훅·자금원 후보), 필요 월 저축액 미리보기 `goalPlanPreview`): 장기 목표는 3단계, 챌린지·순자산·통합 목표는 한 화면(순자산 목표는 진행금액=가구 순자산(“부동산 제외” 체크 시 부동산·짝 담보대출 제외, 표시값은 `utils/netWorth.ts::realEstateNetForGoal`), 월 계획=저축·투자 상품 계획 합이라 연동·월별 계획·직접 입력이 없다. 자금원 선택지에는 부동산·짝 담보대출이 없다. 통합 목표는 장기 목표·가구 구성원 growlio 목표 체크리스트로 구성만 고르고 금액은 백엔드가 합산 — 만든 직후 내 growlio 값을 `refreshGrowlioGoalSnapshot`으로 불러온다). 장기목표/챌린지 토글은 **신규 생성 시에만** 뜬다(백엔드 `FinancialGoalUpdateIn`에 `kind`가 없다). 연동 목표의 월 달성액은 자동 계산(`is_auto_computed`), 미연동은 직접 입력. 균등분배는 프론트의 `utils/monthRange.ts::distributeAmountEvenly`.

## 테스트

Vitest + Testing Library, `src/test/setup.ts`(jsdom `matchMedia` 폴리필). `utils/`·공용 컴포넌트·store 위주이고, 일부 화면은 `__tests__`에 컴포넌트·페이지 테스트가 있다(API 모듈은 `vi.mock("@/api/...")`, 클릭은 `fireEvent` — `@testing-library/user-event`는 설치돼 있지 않다). 커버리지 임계값은 아직 없다.
