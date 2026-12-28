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

- 타입체크는 `strict: true`. oxlint(`.oxlintrc.json`)는 `correctness` 전체 + `react/rules-of-hooks`·`react/exhaustive-deps`·`react/button-has-type`·`import/no-cycle`·`import/no-self-import`이 error(정본은 `.oxlintrc.json`). vitest는 `TZ=Asia/Seoul`, `pool: "vmThreads"`(워커 재사용 + 파일별 VM 격리 — 기본 풀은 jsdom 생성이 시간의 60%였다)로 돈다(`vite.config.ts`) — 날짜 테스트는 `toISOString()`(UTC) 대신 `utils/date`의 로컬 날짜 헬퍼를 쓴다.
- **아이콘**: 소스는 `public/favicon.svg` 하나다(앱 accent와 별개인 브랜드 마크). 수정하면 `npm run generate:icons`를 직접 돌려 `public/icons/*.png`·`favicon.ico`를 재생성한다 — 빌드에 포함되어 있지 않다.

## 환경 변수 (`frontend/.env`, `.env.example` 참고)

- `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY` — growlio와 같은 Supabase 프로젝트. 배포 시 `render.yaml`이 주입.
- `VITE_GROWLIO_APP_URL` — 비면 growlio 딥링크 CTA를 숨긴다(`src/constants/growlio.ts`).

> **빈 화면 주의**: `.env` 값은 빌드 시 번들에 굳는다. `.env`가 없거나 오래된 채로 `npm run build`하면 `src/lib/supabase.ts`가 모듈 로드 단계에서 throw해 React 마운트 전에 죽는다 — `ErrorBoundary`도 못 잡아 **에러 표시 없는 완전한 빈 화면**이 된다. `.env`를 바꿨으면 재빌드한다(`npm run dev`는 매번 새로 읽는다).

## API 타입과 드리프트 가드

- **정본 타입은 손으로 쓴 `src/types/`** 다 — 도메인별 파일(`transactions.ts`·`plan.ts`·`goals.ts` 등)에 나뉘어 있고 `index.ts`가 모두 다시 내보내므로 화면은 `@/types`에서 가져온다. 새 타입은 맞는 도메인 파일에, 다른 도메인 타입은 `import type`으로 가져오되 파일 사이 순환은 `import/no-cycle`이 막는다. `src/types/api.generated.ts`는 백엔드 OpenAPI에서 생성한 추적용 참조 산출물이다.
- `app/schemas/*.py`를 바꾼 PR은 `npm run generate:api-types`(백엔드를 띄우지 않고 `app.openapi()` 덤프; `.venv`를 쓰려면 `PYTHON`에 **절대 경로**, 예: Git Bash에서 `PYTHON="$(cd .. && pwd -W)/.venv/Scripts/python.exe"` — 스크립트가 저장소 루트를 cwd로 python을 실행해 `../.venv` 같은 상대 경로는 ENOENT)로 갱신해 함께 커밋한다 — 안 하면 CI `api-types-drift`가 `git diff --exit-code`로 실패한다. 백엔드가 떠 있으면 `generate:api-types:live`도 된다.
- 그다음 손 타입을 diff에 맞춰 사람이 고친다. 잊으면 `src/types/apiDrift.check.ts`가 손 타입과 생성 타입의 **필드 이름**과 **문자열 리터럴 유니온 값 집합**이 어긋날 때 `tsc`를 실패시킨다 — 백엔드 `Literal`에 값을 추가하면 손 타입 alias와 그 라벨 맵(`Record<X, string>`)까지 맞춰야 한다. 손 타입을 새로 추가하면 이 파일 목록에도 한 줄 추가한다.
- 백엔드가 `str`로 열어 둔 필드를 손 타입에서만 좁히면 가드가 못 잡는다 — 좁히려면 백엔드 출력 스키마도 `Literal`로 맞춘다.

## Absolute Rules

- **색상/상태**: 상태(`ok`/`warn`/`critical`, `info`/`warning`/`critical`), 카테고리 fixed/variable, 수입/지출 색은 항상 `utils/colors.ts` 함수로 가져온다. 컴포넌트에 `status === "critical" ? "text-red-600" : ...`를 직접 쓰지 않는다. 금액 부호 색 `amountToneClass`, accent 테두리 버튼·칩 `accentOutlineClass`, 단독 에러 문구 `errorMessageTextClass`, amber 주의/제안 `cautionTextClass`/`cautionCalloutClass`/`cautionCalloutTextClass`. 성공·에러 콜아웃 `successCallout*`/`errorCallout*`, 삭제·제거 같은 파괴적 동작 `dangerActionClass("outline"|"solid"|"hover"|"menu"|"icon")`, recharts 툴팁 `chartTooltipStyle(isDark)`, 할일·일정 "담당 X" 배지 `assigneeBadgeClass`·반복 주기 같은 중립 배지 `neutralBadgeClass`. CI grep 가드가 `colors.ts` 밖의 **gray를 뺀 모든 Tailwind 팔레트**(`amber-*`·`green-*`·`blue-*`·`red-*` 등)와 임의 색 `-[#...]`을 실패시킨다 — 중립은 gray, 그 밖의 색은 헬퍼로.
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
- **참조 데이터**: 계좌·결제카드·지출 묶음·카테고리·저축상품·유저·태그는 `hooks/useReferenceData.ts`의 `useAccounts`/`useCards`/`useExpenseProjects`/`useCategories`/`useSavingsProducts`/`useUsers`/`useMe`/`useTags`로만 조회한다. 순자산은 같은 파일의 `useNetWorth`, 할일·일정 목록은 `hooks/useScheduleQueries.ts`의 `useTodos`/`useEvents`.
- **탭 파라미터**: `?tab=`·`?view=`·`?section=`으로 고르는 탭은 `hooks/useTabParam`(유효성·기본값·replace, `pinDefault`·`legacyKeys`)으로 읽고 바꾼다.
- **영속 쿼리 캐시**: `main.tsx`의 `PersistQueryClientProvider`가 `PERSIST_QUERY_KEYS`(`constants/queryConfig.ts` — 검색어가 걸린 거래 목록은 `shouldPersistQueryKey`가 뺀다) 응답을 localStorage에 24시간 보관해 재방문 시 즉시 그린다. 이 키들의 **응답 형태를 호환되지 않게 바꾸면**(필드 이름·타입 변경, 필수 필드 추가) `main.tsx`의 `buster`를 올린다 — 안 올리면 구 캐시가 최대 24시간 렌더돼 깨진다(필드 삭제만이면 보통 불필요). `DEFAULT_GC_TIME`은 `PERSIST_MAX_AGE` 이상으로 둔다.
- **다크모드**: `<html>`의 `.dark` 클래스(Tailwind v4 — `src/index.css`의 `@custom-variant dark`, 설정 파일 없음), `stores/themeStore.ts`(`mode` 시스템/밝게/어둡게 — 저장값 없음 = 시스템, 시스템이면 OS 전환을 바로 따름; `applyTheme`이 `.dark`와 `theme-color` 메타를 함께 바꾼다). 첫 페인트 전 적용은 `public/theme-init.js`(CSP가 인라인 스크립트를 막아 별도 파일 — 키·색을 스토어와 같이 바꾼다).
- **차트(recharts)는 lazy로만**: 홈·계획 화면 진입 청크에 recharts가 끼면 `scripts/check-bundle-size.mjs`(`NO_RECHARTS_ENTRIES`)가 실패한다 — 차트 컴포넌트는 `lazy()` + `Suspense`(`AccountsSnapshotCard`, `AnnualPlanPanel`의 실적 분석).

## 구조 (`src/`)

- Import는 `@/` alias(`@/* → src/*`).
- 데이터 흐름: `api/client.ts`(axios + JWT 인터셉터) → `api/<리소스>.ts`(백엔드 라우터와 대체로 1:1) → 컴포넌트의 `useQuery`/`useMutation`. 여러 화면이 공유하는 것만 `hooks/`로 감싼다(`useCrudMutations`, `useRecurringMutations`, `useInvalidateTransactionRelated`, `useEventActions`·`useTodoActions`·`useTransactionActions`(삭제 확인은 공용 `useConfirmDelete`) 등). 할일·일정 완료 체크는 `common/CompleteCheckbox`, 연간계획 폼의 기간·월별 금액은 `financialPlan/PlanPeriodFields`(`MonthRangeSelect`) + `usePlanPeriodTargets`. Zustand(`stores/authStore`, `themeStore`)는 서버 캐시와 무관한 클라이언트 상태만.
- 컴포넌트: 페이지별 디렉토리(`home/`, `dashboard/`, `transactions/`, `plan/`, `financialPlan/`, `accounts/`, `categories/`, `settings/`, `schedule/`, `review/`, `todos/`, `expenseProjects/`, `gifts/`, `wishItems/`)는 대체로 그 페이지 전용이다. 공용은 `common/`(growlio에서 옮긴 `Button`/`Modal`/`ConfirmModal`/`Tabs`/`FormInput`/`EmptyState` 등 + `CategoryPicker`, `GrowlioImportModal`, `QuickAddFab`, `MonthPicker`, `CollapsibleGroup`, `StatusBadge`, 회색 바탕 [A | B] 단일 선택 `SegmentedControl`(거래 유형·누가 썼나·상품 유형·가계부 필터 — `size` lg/md/sm, `layout` fill/fit/scroll, `role="group"` + `aria-pressed`)), 셸은 `layout/`(`AppLayout`/`Sidebar`/`Header`(종 알림함 — 서버가 주는 최신 50건 중 이레 지난 읽은 알림은 "지난 알림 N건 더 보기"로 접고(`utils/notificationInbox.ts`), 응원 이모지 줄은 안 읽었고 아직 응원하지 않은 알림만 펼치고 나머지는 응원 요약 한 줄 + "응원하기"/"바꾸기")/`BottomNav`, 헤더 아래 `ServerWakingBanner` — 잠든 백엔드를 깨우는 중 안내, 규칙은 [frontend-api.md](../.claude/rules/frontend-api.md); 오프라인(`hooks/useOnlineStatus`)이면 대신 `OfflineBanner`). 스크롤은 창이 아니라 `<main>`이 하므로 `AppLayout`이 경로가 바뀌면(뒤로가기 제외, 같은 경로의 쿼리 변경 제외) 맨 위로 돌리고 헤더 제목 `h1`(`constants/layout.PAGE_TITLE_ID`)에 포커스를 옮긴다. 로그인 화면은 열릴 때 `/healthz`로 서버를 미리 깨운다(`api/client.prewarmServer`). 최상위 `ErrorBoundary`·`Toaster`(`nestlio:toast` 이벤트).

### 인증

- `stores/authStore.ts`가 `supabase.auth.signInWithPassword`로 로그인하고 `api/client.ts`가 `Authorization: Bearer`를 붙인다. 401이면 `refreshSession()`으로 1회 재시도, 그래도 실패하면 `nestlio:session-expired` 이벤트 → `App.tsx`가 로그아웃.
- 403 + `REMOVED_USER_DETAIL`(가구에서 제외된 계정)도 자동 로그아웃 — 문자열이 백엔드 `user_service.REMOVED_USER_DETAIL`과 정확히 같아야 한다.
- 공개 가입 폼은 없다. 같은 Supabase 프로젝트 계정으로 로그인하면 정원(2명)까지 백엔드가 자동 등록하고, 계정이 없는 배우자는 초대 링크 `/invite/accept?token=...`(`InviteAcceptPage`, `supabase.auth.signUp`) → 이메일 확인 `/auth/callback`(`AuthCallbackPage`)으로 가입한다. growlio의 `/find-account`·`/forgot-password`·`/reset-password`는 없다.

### 라우트 (`App.tsx`)

화면별 상세는 `.claude/rules/`에 있고 해당 컴포넌트를 열면 자동으로 로드된다 — [frontend-screens.md](../.claude/rules/frontend-screens.md), [frontend-ledger.md](../.claude/rules/frontend-ledger.md), [frontend-plan-goals.md](../.claude/rules/frontend-plan-goals.md). 화면 동작을 바꾸면 그 문서를 고친다.

공개: `/login`, `/invite/accept`, `/auth/callback`. 나머지는 `AppLayout` 하위 `PrivateRoute`. 미매칭은 `/`로.

| 경로 | 페이지 | 메모 |
|---|---|---|
| `/` | `DashboardPage` | 항상 이번 달 기준 카드 묶음. 상세 `frontend-screens.md` |
| `/transactions` | 가계부 | `[내역 \| 일정]`(`?view=`) + 월간 캘린더, `?date=`·`?category=&month=`·`?recurring=manage`. 상세 `frontend-ledger.md` |
| `/transactions/import` | 거래 데이터 | CSV 내보내기·가져오기(업로드 때 지출 묶음 항목을 골라 파일의 지출을 한 번에 묶을 수 있음 — 진행 중 묶음이 있을 때만 보임, 가져온 내역이 곧 자동으로 적힐 반복 내역과 같아 보이면 결과 아래 `ImportUpcomingRecurring`에서 이번 회차 건너뛰기). 결과 카드의 자동 분류·합친 묶음·건너뛴 행 목록은 5줄만 보이고 "N건 더 보기"로 전부 펼친다. 진입은 설정 › 고급뿐 |
| `/categories` | 카테고리 관리 | 메뉴에 없음 — 설정 › 고급·계획 섹션의 "카테고리" 버튼에서만 진입. 고정·변동·비정기·수입 묶음마다 목록 하나 — 모바일은 카드 한 장 안의 촘촘한 줄, sm 이상은 칸마다 카드 |
| `/accounts` | 자산 | 계좌/저축·투자/부동산/대출(`?section=`). growlio 잔액 동기화의 유일한 수동 진입점. 상세 `frontend-screens.md` |
| `/plan` | `PlanPage` | `[이번 달 \| 연간]`(`?view=`). 상세 `frontend-plan-goals.md` |
| `/goals`, `/goals/:id` | `GoalsPage`(→ `financialPlan/GoalsTab`, 카드 `GoalListCard`), `GoalDetailPage`(카드는 `financialPlan/goalDetail/`) | 재무목표·챌린지·순자산·통합 목표. 상세 `frontend-plan-goals.md` |
| `/review` | `SavingsReviewPage` | 절감 점검 `[소비 \| 보험 \| 연말정산]`(`?tab=`). 주 메뉴에 없음. 상세 `frontend-screens.md` |
| `/year-review` | `YearReviewPage` | 연말 부부 결산(`?year=`, 올해까지). 주 메뉴에 없음 — 12~1월 홈 `SavingsReviewLinkCard`의 결산 줄, 계획 "실적 분석"(그해)의 `YearReviewLink`로 진입. 상세 `frontend-screens.md` |
| `/month-close` | `MonthClosePage` | 월말 정리 — 그 달을 닫으며 볼 다섯 단계(`?month=`, 1~7일 기본은 지난달). 주 메뉴에 없음 — 말일 사흘 전~다음 달 7일 홈 `HomeMonthCloseCard`, 월초 회고 칩, 월간 메일 첫 링크로 진입. 상세 `frontend-screens.md` |
| `/todos` | `TodosPage` | 부부 할일 `[진행 중 \| 완료]`(`?tab=`). 주 메뉴에 없음 — 홈 `TodoCard`로 진입. 상세 `frontend-screens.md` |
| `/expense-projects`, `/:id` | `ExpenseProjectsPage`, `ExpenseProjectDetailPage` | 지출 묶음. 주 메뉴에 없음 — 가계부 상단 버튼. 상세 `frontend-screens.md` |
| `/gifts` | `GiftLedgerPage` | 경조사 장부 `[사람별 \| 기록]`(`?tab=`). 주 메뉴에 없음 — 가계부 상단 버튼. 상세 `frontend-screens.md` |
| `/wishlist` | `WishListPage` | 함께 사기 목록(사고 싶은 물건·배우자 의견·샀어요·목표로 만들기). 주 메뉴에 없음 — 목표 화면 위 버튼·알림함. 상세 `frontend-screens.md` |
| `/settings` | 설정 | 헤더 톱니 아이콘으로 진입. 상세 `frontend-screens.md` |

레거시 리다이렉트(지우지 않는다 — 외부 링크·메일 딥링크): `/calendar`·`/budgets`·`/recurring` → `/transactions`, `/schedule` → `/transactions?view=일정`(`LegacyScheduleRedirect`), `/financial-plan`(구 `?tab=`/`?view=` 포함) → `/goals` 또는 `/plan?view=`(`LegacyFinancialPlanRedirect`), `/reports/yearly` → `/plan?view=연간&section=분석`, `/transactions/:id/edit` → `/transactions`.

**새 페이지를 추가하면** `constants/routes.ts`의 `ROUTES`, `App.tsx`의 `<Route>`, `constants/nav.ts`를 함께 갱신한다(경로 문자열은 `ROUTES`로만 참조). `PRIMARY_NAV_ITEMS`(홈/가계부/계획/목표/자산)가 `BottomNav`·사이드바의 유일한 메뉴이고("더보기" 없음), 헤더 타이틀은 `PAGE_TITLES`에서 가장 긴 경로 prefix로 고른다.

## 테스트

Vitest + Testing Library, `src/test/setup.ts`(jsdom에 없는 `matchMedia`·`ResizeObserver`·`scrollIntoView` 스텁). `utils/`·공용 컴포넌트·store와 주요 화면의 페이지 테스트(`pages/__tests__`)가 있다.
- **페이지 테스트**는 API 모듈을 하나씩 목하지 않고 `@/api/client`를 URL로 목한다 — `vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock)` 뒤 `mockApi({ "GET /settings": SETTINGS, ... })`(값이 함수면 `params`로 응답을 만들고, `httpError(status, detail)`이면 실패). 등록하지 않은 GET은 404라 그 카드만 에러로 그려진다. 쓰기 호출은 `apiWrites`. 그리기는 `test/renderPage`(새 QueryClient·재시도 없음·`path`로 `:id`), 공용 데이터는 `test/fixtures`(`ME`·`PARTNER`·`SETTINGS`·`goal()`·`account()`·`savingsProduct()`·`NET_WORTH`).
- 기존 컴포넌트 테스트는 `vi.mock("@/api/...")` + `fireEvent`도 그대로 쓴다. 키보드·포커스(Tab 순환·Esc)나 입력 흐름은 `@testing-library/user-event`(`userEvent.setup()`)로.
- 커버리지는 게이트 없이 리포트만(`npm run test:coverage` — CI가 HTML을 `frontend-coverage` 아티팩트로 올린다).
