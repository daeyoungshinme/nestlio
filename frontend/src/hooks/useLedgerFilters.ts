import { useMemo, useState } from "react";
import {
  SHARED_OWNER_FILTER,
  type ExpenseTypeFilter,
  type PaymentFilter,
  type SourceFilter,
  type TopFilter,
  type UserFilter,
} from "@/types/ledgerFilters";
import type { CategoryOut, TransactionFilters, TransactionOut } from "@/types";

export const CARD_FILTER_PREFIX = "card:";
export const ACCOUNT_FILTER_PREFIX = "account:";

/** 가계부 목록 필터 값 — 화면(한 달치를 받아 브라우저에서 거름)과 전체 기간 검색(서버가 거름, `ledgerServerFilters`)이
 * 같은 값을 쓴다. 금액은 입력칸 문자열 그대로(빈 값 = 제한 없음). */
export interface LedgerFilterValues {
  topFilter: TopFilter;
  categoryFilter: number | "all";
  expenseTypeFilter: ExpenseTypeFilter;
  userFilter: UserFilter;
  amountMin: string;
  amountMax: string;
  paymentFilter: PaymentFilter;
  sourceFilter: SourceFilter;
  /** 태그 id 또는 "all" */
  tagFilter: number | "all";
}

const DEFAULT_VALUES: LedgerFilterValues = {
  topFilter: "all",
  categoryFilter: "all",
  expenseTypeFilter: "all",
  userFilter: "all",
  amountMin: "",
  amountMax: "",
  paymentFilter: "all",
  sourceFilter: "all",
  tagFilter: "all",
};

/** 사람 필터는 기록한 사람이 아니라 실제로 쓴 사람(owner_user_id) 기준 — 목록 행·부부별 집계와 같은 축이다.
 * 배우자 몫을 내가 대신 입력해도 배우자 쪽에 잡히고, "shared"는 쓴 사람이 지정되지 않은 공통 거래다. */
function matchesOwner(tx: TransactionOut, userFilter: UserFilter): boolean {
  if (userFilter === "all") return true;
  if (userFilter === SHARED_OWNER_FILTER) return tx.owner_user_id === null;
  return tx.owner_user_id === userFilter;
}

/** 결제 필터 — 계좌는 거래가 빠져나간 계좌(account_id)라 그 계좌가 결제계좌인 카드 거래도 걸린다(서버와 같은 기준). */
function matchesPayment(tx: TransactionOut, paymentFilter: PaymentFilter): boolean {
  if (paymentFilter.startsWith(CARD_FILTER_PREFIX)) return String(tx.card_id) === paymentFilter.slice(CARD_FILTER_PREFIX.length);
  if (paymentFilter.startsWith(ACCOUNT_FILTER_PREFIX)) {
    return String(tx.account_id) === paymentFilter.slice(ACCOUNT_FILTER_PREFIX.length);
  }
  return true;
}

/** 금액 범위는 절댓값으로 본다 — 환불(음수 지출)도 화면처럼 양수로 비교한다(서버와 같은 기준). */
function matchesAmount(tx: TransactionOut, min: string, max: string): boolean {
  const amount = Math.abs(Number(tx.amount));
  if (min !== "" && amount < Number(min)) return false;
  if (max !== "" && amount > Number(max)) return false;
  return true;
}

/** 가계부 목록의 필터 조건이 모두 거래에 맞는지 검사한다. */
function matchesFilter(tx: TransactionOut, f: LedgerFilterValues): boolean {
  if (!matchesOwner(tx, f.userFilter)) return false;
  if (!matchesPayment(tx, f.paymentFilter)) return false;
  if (!matchesAmount(tx, f.amountMin, f.amountMax)) return false;
  if (f.sourceFilter !== "all" && tx.source !== f.sourceFilter) return false;
  // 영속 캐시의 옛 응답엔 tags가 없다 — 그때는 태그 필터에 걸리지 않는다
  if (f.tagFilter !== "all" && !tx.tags?.some((t) => t.id === f.tagFilter)) return false;
  if (f.topFilter === "savings") return tx.category.is_savings;
  if (f.topFilter !== "all" && tx.type !== f.topFilter) return false;
  if (f.topFilter === "expense" && tx.category.is_savings) return false;
  if (f.topFilter !== "all" && f.categoryFilter !== "all" && tx.category.id !== f.categoryFilter) return false;
  if (f.topFilter === "expense" && f.expenseTypeFilter !== "all" && tx.category.type !== f.expenseTypeFilter) return false;
  return true;
}

/** 전체 기간 검색에 함께 보낼 서버 필터 — 서버가 최근 500건으로 자르기 **전에** 거르도록 화면 필터의 모든 축을 보낸다
 * (화면도 받은 목록을 같은 조건으로 한 번 더 거른다 — 한 달 보기와 같은 코드). */
export function ledgerServerFilters(f: LedgerFilterValues): TransactionFilters {
  const typed = f.topFilter === "income" || f.topFilter === "expense";
  const card = f.paymentFilter.startsWith(CARD_FILTER_PREFIX) ? Number(f.paymentFilter.slice(CARD_FILTER_PREFIX.length)) : undefined;
  const account = f.paymentFilter.startsWith(ACCOUNT_FILTER_PREFIX)
    ? Number(f.paymentFilter.slice(ACCOUNT_FILTER_PREFIX.length))
    : undefined;
  return {
    type: typed ? (f.topFilter as "income" | "expense") : undefined,
    category_id: typed && f.categoryFilter !== "all" ? f.categoryFilter : undefined,
    owner: f.userFilter === "all" ? undefined : f.userFilter,
    card_id: card,
    account_id: account,
    min_amount: f.amountMin || undefined,
    max_amount: f.amountMax || undefined,
    source: f.sourceFilter === "all" ? undefined : f.sourceFilter,
    // "저축"은 저축·투자만, "지출"은 저축·투자를 뺀 지출만(화면의 구분과 같은 기준)
    savings: f.topFilter === "savings" ? true : f.topFilter === "expense" ? false : undefined,
    category_type: f.topFilter === "expense" && f.expenseTypeFilter !== "all" ? f.expenseTypeFilter : undefined,
    tag_id: f.tagFilter === "all" ? undefined : f.tagFilter,
  };
}

/** 필터 상태와 바꾸는 함수 — 상위 필터를 바꾸면 하위 필터(지출유형·카테고리)는 "전체"로 되돌린다. 목록을 받기 전에도
 * 필요해(전체 기간 검색 쿼리가 필터를 보낸다) 파생 목록(`useFilteredLedger`)과 나눠 둔다. */
export function useLedgerFilterState() {
  const [values, setValues] = useState<LedgerFilterValues>(DEFAULT_VALUES);
  const patch = (next: Partial<LedgerFilterValues>) => setValues((v) => ({ ...v, ...next }));

  const activeCount =
    (values.topFilter !== "all" ? 1 : 0) +
    (values.expenseTypeFilter !== "all" ? 1 : 0) +
    (values.categoryFilter !== "all" ? 1 : 0) +
    (values.userFilter !== "all" ? 1 : 0) +
    (values.amountMin !== "" || values.amountMax !== "" ? 1 : 0) +
    (values.paymentFilter !== "all" ? 1 : 0) +
    (values.sourceFilter !== "all" ? 1 : 0) +
    (values.tagFilter !== "all" ? 1 : 0);

  return {
    ...values,
    values,
    onChangeTopFilter: (topFilter: TopFilter) => patch({ topFilter, categoryFilter: "all", expenseTypeFilter: "all" }),
    onChangeExpenseTypeFilter: (expenseTypeFilter: ExpenseTypeFilter) => patch({ expenseTypeFilter, categoryFilter: "all" }),
    onChangeCategoryFilter: (categoryFilter: number | "all") => patch({ categoryFilter }),
    onChangeUserFilter: (userFilter: UserFilter) => patch({ userFilter, categoryFilter: "all" }),
    onChangeAmountRange: (amountMin: string, amountMax: string) => patch({ amountMin, amountMax }),
    onChangePaymentFilter: (paymentFilter: PaymentFilter) => patch({ paymentFilter }),
    onChangeSourceFilter: (sourceFilter: SourceFilter) => patch({ sourceFilter }),
    onChangeTagFilter: (tagFilter: number | "all") => patch({ tagFilter }),
    activeCount,
    isFiltered: activeCount > 0,
    resetFilters: () => setValues(DEFAULT_VALUES),
  };
}

export type LedgerFilterState = ReturnType<typeof useLedgerFilterState>;

/** 필터가 만들어내는 파생 목록 — 필터된 거래(최신 날짜순), 카테고리별 그룹, 카테고리 칩 옵션. */
export function useFilteredLedger(items: TransactionOut[], values: LedgerFilterValues) {
  const filteredTransactions = useMemo(
    () =>
      items
        .filter((tx) => matchesFilter(tx, values))
        .slice()
        .sort((a, b) => b.transaction_date.localeCompare(a.transaction_date) || b.id - a.id),
    [items, values],
  );

  const transactionsByCategory = useMemo(() => {
    const map = new Map<number, TransactionOut[]>();
    for (const tx of filteredTransactions) {
      const list = map.get(tx.category.id) ?? [];
      list.push(tx);
      map.set(tx.category.id, list);
    }
    return map;
  }, [filteredTransactions]);

  const { topFilter, expenseTypeFilter, userFilter, categoryFilter } = values;
  const categoryOptions = useMemo<CategoryOut[]>(() => {
    if (topFilter === "all" || topFilter === "savings") return [];
    const byId = new Map<number, CategoryOut>();
    for (const tx of items) {
      if (tx.type !== topFilter || tx.category.is_savings) continue;
      if (!matchesOwner(tx, userFilter)) continue;
      byId.set(tx.category.id, tx.category);
    }
    const options = Array.from(byId.values());
    const scoped =
      topFilter === "expense" && expenseTypeFilter !== "all"
        ? options.filter((c) => c.type === expenseTypeFilter)
        : options;
    return scoped.sort((a, b) => a.sort_order - b.sort_order);
  }, [items, topFilter, expenseTypeFilter, userFilter]);

  return {
    filteredTransactions,
    transactionsByCategory,
    categoryOptions,
    showExpenseGroups: topFilter === "expense" && categoryFilter === "all",
  };
}

/** 가계부 목록 필터(구분/카테고리/지출유형/사람/금액/결제/출처/태그) 상태와 파생 목록을 한 번에 — 목록이 필터와 무관하게
 * 정해질 때(한 달치) 쓴다. */
export function useLedgerFilters(items: TransactionOut[]) {
  const state = useLedgerFilterState();
  return { ...state, ...useFilteredLedger(items, state.values) };
}
