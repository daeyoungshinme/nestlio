import { type SetStateAction, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FolderHeart, Gift, ListChecks, Repeat } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { LEDGER_VIEWS, ROUTES } from "@/constants/routes";
import { useTabParam } from "@/hooks/useTabParam";
import Tabs from "@/components/common/Tabs";
import LedgerScheduleList from "@/components/transactions/LedgerScheduleList";
import { useEventActions } from "@/hooks/useEventActions";
import InlineStatsBar from "@/components/common/InlineStatsBar";
import MonthPicker from "@/components/common/MonthPicker";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import QuickAddFab from "@/components/common/QuickAddFab";
import BulkEditModal from "@/components/transactions/BulkEditModal";
import DuplicateReviewCard from "@/components/transactions/DuplicateReviewCard";
import EstimatedAmountCard from "@/components/transactions/EstimatedAmountCard";
import LedgerCalendar from "@/components/transactions/LedgerCalendar";
import LedgerListControls, { type SearchScope } from "@/components/transactions/LedgerListControls";
import LedgerResults from "@/components/transactions/LedgerResults";
import LedgerSearchInput from "@/components/transactions/LedgerSearchInput";
import LedgerDayDetail from "@/components/transactions/LedgerDayDetail";
import RecurringManageSheet from "@/components/transactions/RecurringManageSheet";
import TransactionQuestionModal from "@/components/transactions/TransactionQuestionModal";
import TransactionQuestionsCard from "@/components/transactions/TransactionQuestionsCard";
import { TransactionQuestionsContext } from "@/components/transactions/transactionQuestionsContext";
import { useOpenTransactionQuestions } from "@/hooks/useOpenTransactionQuestions";
import { openQuestionTxIds } from "@/utils/transactionQuestions";
import { useSwipeMonth } from "@/hooks/useSwipeMonth";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { ledgerServerFilters, useFilteredLedger, useLedgerFilterState } from "@/hooks/useLedgerFilters";
import { SHARED_OWNER_FILTER } from "@/types/ledgerFilters";
import { useLedgerMonth, useLedgerSearchAll } from "@/hooks/useLedgerMonth";
import { LEDGER_MONTH_PARAM, ledgerMonth, useLedgerDeepLinks } from "@/hooks/useLedgerDeepLinks";
import { useTransactionActions } from "@/hooks/useTransactionActions";
import { useNoSpendDays } from "@/hooks/useNoSpendDays";
import { useAccounts, useCategories, useMe, useSavingsProducts, useUsers } from "@/hooks/useReferenceData";
import { currentDateIso, currentYearMonth, shiftYearMonth } from "@/utils/date";
import { formatKrwCompact } from "@/utils/format";
import { netExpenseCompactLabel } from "@/utils/refund";
import { meFirst, personLabel } from "@/utils/ownerSpending";
import { useAuthStore } from "@/stores/authStore";
import LedgerOwnerChips from "@/components/transactions/LedgerOwnerChips";
import LedgerSettlementCard from "@/components/transactions/LedgerSettlementCard";
import LedgerWeekBudgetLine from "@/components/transactions/LedgerWeekBudgetLine";
import type { TransactionOut } from "@/types";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

const EMPTY_ITEMS: TransactionOut[] = [];

function defaultDateHint(yearMonth: string): string {
  return yearMonth === currentYearMonth() ? currentDateIso() : `${yearMonth}-01`;
}

/** 가계부 — 부부의 거래 기록과 일정을 한 캘린더에서 공유한다. 달력 위의 `?view=내역|일정` 탭이 캘린더 칸
 * 미리보기와 아래 목록을 함께 바꾼다. 날짜를 누르면 아래 목록이 그날 이력(`LedgerDayDetail`)으로 좁혀지고, 같은 날짜를 다시
 * 누르거나 "한 달 전체"로 돌아온다(구 독립 `/schedule` 페이지는 "일정" 보기로 병합됐고, `?date=YYYY-MM-DD`로
 * 들어오면 그 날을 선택한다). */
export default function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [view, changeView] = useTabParam("view", LEDGER_VIEWS, "내역");
  // 보고 있는 달은 주소(`?month=`)에 둔다 — 다른 화면에 다녀오거나 뒤로가기·새로고침해도 남게. 딥링크(?date=·?settlement=)가
  // 가리키는 달은 지우기 전부터 그 달이다(useLedgerDeepLinks가 지울 때 같은 달을 남긴다).
  const yearMonth = ledgerMonth(searchParams);
  const setYearMonth = (next: SetStateAction<string>) =>
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        params.set(LEDGER_MONTH_PARAM, typeof next === "function" ? next(ledgerMonth(prev)) : next);
        return params;
      },
      { replace: true },
    );
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [searchScope, setSearchScope] = useState<SearchScope>("month");
  const [showRecurringSheet, setShowRecurringSheet] = useState(false);
  const [showSettlement, setShowSettlement] = useState(false);
  const [showBulkEdit, setShowBulkEdit] = useState(false);
  const [showQuestions, setShowQuestions] = useState(false);
  const [questionId, setQuestionId] = useState<number | null>(null);
  // 큰 지출 알림의 "물어보기"(`?ask=`) — 그 거래의 물어보기 창.
  const [askTransactionId, setAskTransactionId] = useState<number | null>(null);
  const debouncedQuery = useDebouncedValue(searchInput.trim(), 300);
  const calendarRef = useRef<HTMLDivElement>(null);
  const dayDetailRef = useRef<HTMLDivElement>(null);

  // 달을 옮기면 고른 날짜는 그 달 밖이 되므로 한 달 전체 목록으로 돌아간다.
  const changeMonth = (next: string) => {
    setYearMonth(next);
    setSelectedDate(null);
  };
  useSwipeMonth(calendarRef, (direction) => {
    setYearMonth((prev) => shiftYearMonth(prev, direction));
    setSelectedDate(null);
  });
  // 칸(LedgerDayCell)이 memo라 렌더마다 새 함수를 넘기면 42칸이 전부 다시 그려진다.
  const toggleDate = useCallback((date: string) => setSelectedDate((prev) => (prev === date ? null : date)), []);

  // 모바일은 캘린더가 화면 대부분을 차지해 아래 상세가 안 보일 수 있다 — 고르면 상세가 보이게 스크롤한다.
  useEffect(() => {
    if (selectedDate) dayDetailRef.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [selectedDate]);

  const categoriesQuery = useCategories();
  const accountsQuery = useAccounts();
  const savingsProductsQuery = useSavingsProducts();
  const { data: me } = useMe();
  const authUserId = useAuthStore((s) => s.userId);
  const { data: users } = useUsers();

  const month = useLedgerMonth(yearMonth, debouncedQuery);
  const noSpendDays = useNoSpendDays(yearMonth, view === "내역");
  const eventActions = useEventActions({ users });
  const txActions = useTransactionActions({
    categories: categoriesQuery.data,
    accounts: accountsQuery.data,
    savingsProducts: savingsProductsQuery.data,
    users,
    // '나'는 로그인 정보로 바로 안다 — /me를 기다리면 서버가 깨어나는 동안 연 폼의 '누가 썼나'가 공통으로 저장된다.
    currentUserId: authUserId ?? undefined,
  });

  // 필터 상태는 목록보다 먼저 — "전체 기간에서" 검색은 필터를 서버로 보내(500건으로 자르기 전에 거르게) 목록을 받는다.
  const filterState = useLedgerFilterState();
  const searchAll = searchScope === "all" && debouncedQuery !== "";
  const allSearch = useLedgerSearchAll(debouncedQuery, ledgerServerFilters(filterState.values), searchAll);
  const listQuery = searchAll ? allSearch : month.transactionsQuery;
  const listItems = searchAll ? (allSearch.data?.items ?? EMPTY_ITEMS) : month.items;
  const filters = { ...filterState, ...useFilteredLedger(listItems, filterState.values) };

  // 딥링크는 한 훅이 한 번의 replace로 지운다(파라미터마다 소비 훅을 두면 같은 틱의 삭제가 서로 덮어쓴다).
  // 이미 마운트된 상태에서 ?date=만 바뀌어도 맞는 달의 거래를 보이도록 달도 함께 맞춘다.
  useLedgerDeepLinks({
    onDate: (d) => setSelectedDate(d),
    // 코칭 조언의 "보기"가 그 카테고리 지출을 그 달로 연다.
    onCategory: (categoryId) => {
      setSelectedDate(null);
      filters.onChangeTopFilter("expense");
      filters.onChangeCategoryFilter(categoryId);
    },
    onRecurringManage: () => setShowRecurringSheet(true),
    onQuestion: (id) => setQuestionId(id),
    onOpenQuestions: () => setShowQuestions(true),
    onAsk: (id) => setAskTransactionId(id),
    onSettlement: () => {
      setSelectedDate(null);
      setShowSettlement(true);
    },
    onSearch: (query) => {
      setSelectedDate(null);
      setSearchInput(query);
      setSearchScope("all");
    },
    onTag: (tagId, query) => {
      setSelectedDate(null);
      filters.onChangeTagFilter(tagId);
      if (query) {
        setSearchInput(query);
        setSearchScope("all");
      }
    },
  });

  const userOptions = useMemo(() => {
    if (!me || !users) return [];
    return [
      { value: "all", label: "전체" },
      ...meFirst(users, me.id).map((u) => ({ value: u.id, label: personLabel(u, me.id) })),
      { value: SHARED_OWNER_FILTER, label: "공통" },
    ];
  }, [me, users]);
  // 사람이 둘 이상일 때만 의미가 있다(혼자면 전부 나 아니면 공통).
  const showUser = (users?.length ?? 0) > 1;
  const openQuestions = useOpenTransactionQuestions(showUser);
  const askedTxIds = useMemo(() => openQuestionTxIds(openQuestions.data), [openQuestions.data]);

  return (
    <QueryBoundary
      queries={[categoriesQuery, accountsQuery, savingsProductsQuery]}
      errorMessage="가계부 정보를 불러오지 못했습니다."
      loadingFallback={<SkeletonCard rows={5} />}
    >
      <TransactionQuestionsContext.Provider value={askedTxIds}>
      <div className="space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <MonthPicker yearMonth={yearMonth} onChange={changeMonth} />
          <div className="flex gap-2">
            <Link
              to={ROUTES.expenseProjects}
              className={`flex items-center gap-1.5 px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-sm font-medium text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors`}
            >
              <FolderHeart size={16} aria-hidden="true" />
              지출 묶음
            </Link>
            <Link
              to={ROUTES.gifts}
              className={`flex items-center gap-1.5 px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-sm font-medium text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors`}
            >
              <Gift size={16} aria-hidden="true" />
              경조사
            </Link>
            <button
              type="button"
              onClick={() => setShowRecurringSheet(true)}
              className={`flex items-center gap-1.5 px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-sm font-medium text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors`}
            >
              <Repeat size={16} aria-hidden="true" />
              {/* 월급·고정비 자동 기록의 유일한 진입점이라 모바일에서도 글자로 보인다(아이콘만으로는 찾기 어려움). */}
              반복 거래
            </button>
          </div>
        </div>

        {month.totals && (
          <InlineStatsBar
            columns={3}
            items={[
              { label: "수입", value: formatKrwCompact(Number(month.totals.income)), tone: "positive" },
              {
                label: "지출",
                value: netExpenseCompactLabel(month.totals.expense),
                // 환불만 있는 달("환불 3만원")을 지출 빨간색으로 그리지 않는다.
                tone: Number(month.totals.expense) < 0 ? "default" : "negative",
              },
              { label: "저축", value: formatKrwCompact(Number(month.savingsTotal)) },
            ]}
          />
        )}
        {month.totals && <LedgerWeekBudgetLine yearMonth={yearMonth} />}
        {month.totals && showUser && users && (
          <LedgerOwnerChips
            items={month.items}
            users={users}
            meId={me?.id}
            userFilter={filters.userFilter}
            onChangeUserFilter={filters.onChangeUserFilter}
          />
        )}
        {showUser && users && (
          <LedgerSettlementCard
            yearMonth={yearMonth}
            users={users}
            meId={me?.id}
            open={showSettlement}
            onOpenChange={setShowSettlement}
          />
        )}

        {view === "내역" && <EstimatedAmountCard />}
        {view === "내역" && <DuplicateReviewCard />}
        {/* 알림함 링크로 연 질문 창은 보기와 상관없이 뜬다 — 카드는 두 사람일 때만 그린다. */}
        {showUser && (
          <TransactionQuestionsCard
            meId={authUserId ?? me?.id}
            listOpen={showQuestions}
            onListOpenChange={setShowQuestions}
            questionId={questionId}
            onQuestionChange={setQuestionId}
          />
        )}

        <Tabs tabs={LEDGER_VIEWS} activeTab={view} onChange={changeView} variant="pill" fullWidth />

        <div ref={calendarRef}>
          <LedgerCalendar
            yearMonth={yearMonth}
            view={view}
            selectedDate={selectedDate}
            queries={[month.transactionsQuery, month.eventsQuery]}
            transactionsByDate={month.transactionsByDate}
            eventsByDate={month.eventsByDate}
            recurringDueByDate={month.recurringDueByDate}
            noSpendDays={noSpendDays}
            onSelectDate={toggleDate}
          />
        </div>

        {selectedDate ? (
          <div ref={dayDetailRef} className="scroll-mt-4 space-y-3">
            {/* 검색어가 걸린 채 날짜를 고르면 상세도 검색 결과만 보인다 — 검색창을 남겨 지울 수 있게 한다. */}
            {view === "내역" && searchInput !== "" && (
              <LedgerSearchInput value={searchInput} onChange={setSearchInput} />
            )}
            <QueryBoundary
              queries={[month.transactionsQuery, month.eventsQuery]}
              compact
              errorMessage="이 날 이력을 불러오지 못했습니다."
              loadingFallback={<SkeletonCard rows={3} />}
            >
              {/* 다른 달로 막 옮겼으면 아직 이전 달 데이터라 "이 날 내역 없음"으로 보인다 — 받을 때까지 스켈레톤. */}
              {() =>
                month.isPlaceholder ? (
                  <SkeletonCard rows={3} />
                ) : (
                  <LedgerDayDetail
                    date={selectedDate}
                    view={view}
                    transactions={month.transactionsByDate.get(selectedDate) ?? []}
                    events={month.eventsByDate.get(selectedDate) ?? []}
                    recurringDue={month.recurringDueByDate.get(selectedDate) ?? []}
                    searchActive={debouncedQuery !== ""}
                    showUser={showUser}
                    users={users}
                    onClear={() => setSelectedDate(null)}
                    onAddTransaction={() => txActions.openCreate(selectedDate)}
                    onEditTransaction={txActions.openEdit}
                    onAddEvent={() => eventActions.openCreate(selectedDate)}
                    onEditEvent={eventActions.openEdit}
                    onDeleteEvent={eventActions.openDelete}
                    onToggleEventComplete={eventActions.toggleComplete}
                  />
                )
              }
            </QueryBoundary>
          </div>
        ) : view === "일정" ? (
          // 목록은 쿼리별로 경계를 둔다 — 실패를 "일정 없음"으로 보이지 않게(캘린더는 둘 다 있어야 그린다).
          <QueryBoundary
            query={month.eventsQuery}
            compact
            errorMessage="일정을 불러오지 못했습니다."
            loadingFallback={<SkeletonCard rows={3} />}
          >
            {(events) => (
              <LedgerScheduleList
                events={events.items}
                monthStart={month.dateFrom}
                users={users}
                onEdit={eventActions.openEdit}
                onDelete={eventActions.openDelete}
                onToggleComplete={eventActions.toggleComplete}
              />
            )}
          </QueryBoundary>
        ) : (
          <>
            <LedgerListControls
              search={{ input: searchInput, onChange: setSearchInput, scope: searchScope, onScopeChange: setSearchScope }}
              filters={filterState}
              categoryOptions={filters.categoryOptions}
              userOptions={userOptions}
            />
            {searchAll && allSearch.data?.truncated && (
              <p className="text-xs text-gray-500 dark:text-gray-400">
                전체 기간에서 최근 500건만 보여요(합계는 전체 기준). 검색어나 필터를 더 좁혀 보세요.
              </p>
            )}
            {filters.filteredTransactions.length > 0 && (
              <div className="flex items-center justify-between text-sm text-gray-500 dark:text-gray-400">
                <span>{filters.filteredTransactions.length}건</span>
                <button
                  type="button"
                  onClick={() => setShowBulkEdit(true)}
                  className={`flex items-center gap-1.5 px-2 -mr-2 ${TOUCH_TARGET_MIN_HEIGHT} font-medium text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors`}
                >
                  <ListChecks size={16} aria-hidden="true" />
                  한꺼번에 고치기
                </button>
              </div>
            )}

            <QueryBoundary
              query={listQuery}
              compact
              errorMessage="내역을 불러오지 못했습니다."
              loadingFallback={<SkeletonCard rows={4} />}
            >
              {() => (
                <LedgerResults
                  dateFrom={month.dateFrom}
                  dateTo={month.dateTo}
                  topFilter={filters.topFilter}
                  expenseTypeFilter={filters.expenseTypeFilter}
                  userFilter={filters.userFilter}
                  showExpenseGroups={filters.showExpenseGroups}
                  searchActive={debouncedQuery !== ""}
                  filteredTransactions={filters.filteredTransactions}
                  transactionsByCategory={filters.transactionsByCategory}
                  totalExpense={(searchAll ? allSearch.data?.totals.expense : month.totals?.expense) ?? "0"}
                  users={users}
                  showUser={showUser}
                  onEdit={txActions.openEdit}
                  onResetFilters={
                    filters.isFiltered || searchInput
                      ? () => {
                          filters.resetFilters();
                          setSearchInput("");
                        }
                      : undefined
                  }
                />
              )}
            </QueryBoundary>
          </>
        )}

        <QuickAddFab
          onClick={() =>
            (view === "일정" ? eventActions : txActions).openCreate(selectedDate ?? defaultDateHint(yearMonth))
          }
        />
        {eventActions.modals}

        {txActions.modals}

        {showBulkEdit && (
          <BulkEditModal
            transactions={filters.filteredTransactions}
            categories={categoriesQuery.data!}
            users={users}
            meId={authUserId ?? me?.id}
            onClose={() => setShowBulkEdit(false)}
          />
        )}

        {askTransactionId !== null && (
          <TransactionQuestionModal
            target={{ transactionId: askTransactionId }}
            meId={authUserId ?? me?.id}
            onClose={() => setAskTransactionId(null)}
          />
        )}

        {showRecurringSheet && (
          <RecurringManageSheet
            categories={categoriesQuery.data!}
            onClose={() => setShowRecurringSheet(false)}
          />
        )}
      </div>
      </TransactionQuestionsContext.Provider>
    </QueryBoundary>
  );
}
