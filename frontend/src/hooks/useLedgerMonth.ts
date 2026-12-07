import { useMemo } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { fetchTransactions } from "@/api/transactions";
import { useEvents } from "@/hooks/useScheduleQueries";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { monthBounds, occurrenceDate } from "@/utils/date";
import type { EventOut, RecurringOut, TransactionFilters, TransactionOut } from "@/types";
import { sumAmounts } from "@/utils/amount";

const EMPTY_TRANSACTIONS: TransactionOut[] = [];

/** 가계부 한 달치 데이터 계층 — 거래/일정 쿼리와, 캘린더 셀·합계에 쓰는 날짜별 그룹핑을 한곳에 모은다. */
export function useLedgerMonth(yearMonth: string, debouncedQuery: string) {
  const { date_from, date_to } = monthBounds(yearMonth);

  const transactionsQuery = useQuery({
    queryKey: QUERY_KEYS.transactions({ date_from, date_to, q: debouncedQuery || undefined }),
    queryFn: () => fetchTransactions({ date_from, date_to, q: debouncedQuery || undefined }),
    placeholderData: keepPreviousData,
  });

  const eventsQuery = useEvents(date_from, date_to, { keepPrevious: true });

  const items = transactionsQuery.data?.items ?? EMPTY_TRANSACTIONS;
  const eventData = eventsQuery.data;

  const transactionsByDate = useMemo(() => {
    const map = new Map<string, TransactionOut[]>();
    for (const tx of items) {
      const list = map.get(tx.transaction_date) ?? [];
      list.push(tx);
      map.set(tx.transaction_date, list);
    }
    return map;
  }, [items]);

  const savingsTotal = useMemo(
    () => sumAmounts(items.filter((tx) => tx.category.is_savings), (tx) => tx.amount),
    [items],
  );

  const eventsByDate = useMemo(() => {
    const map = new Map<string, EventOut[]>();
    for (const item of eventData?.items ?? []) {
      const date = occurrenceDate(item.occurrence_start);
      const list = map.get(date) ?? [];
      list.push(item);
      map.set(date, list);
    }
    return map;
  }, [eventData]);

  const recurringDueByDate = useMemo(() => {
    const map = new Map<string, RecurringOut[]>();
    for (const item of eventData?.recurring_due ?? []) {
      const list = map.get(item.next_due_date) ?? [];
      list.push(item);
      map.set(item.next_due_date, list);
    }
    return map;
  }, [eventData]);

  return {
    dateFrom: date_from,
    dateTo: date_to,
    transactionsQuery,
    eventsQuery,
    items,
    totals: transactionsQuery.data?.totals,
    /** 달을 옮긴 직후 아직 이전 달 데이터를 보여 주는 중(keepPreviousData) — 날짜 상세가 "내역 없음"으로 깜빡이지 않게. */
    isPlaceholder: transactionsQuery.isPlaceholderData || eventsQuery.isPlaceholderData,
    transactionsByDate,
    eventsByDate,
    recurringDueByDate,
    savingsTotal,
  };
}

/** 가계부 "전체 기간에서" 검색 — 기간 없이 검색어와 필터를 서버로 보낸다(서버가 최근 500건까지, `truncated`).
 * 달력·월 합계는 그대로 그 달(`useLedgerMonth`)을 본다. */
export function useLedgerSearchAll(q: string, filters: TransactionFilters, enabled: boolean) {
  const params = { ...filters, q };
  return useQuery({
    queryKey: QUERY_KEYS.transactions({ scope: "all", ...params }),
    queryFn: () => fetchTransactions(params),
    enabled: enabled && q !== "",
    placeholderData: keepPreviousData,
  });
}
