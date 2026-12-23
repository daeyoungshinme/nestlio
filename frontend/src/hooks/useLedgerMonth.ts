import { useMemo } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { fetchTransactions } from "@/api/transactions";
import { useEvents } from "@/hooks/useScheduleQueries";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { monthBounds } from "@/utils/date";
import { eventDays } from "@/utils/eventSpan";
import { nextPostDate } from "@/utils/recurringSchedule";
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

  // 여러 날 일정(여행 등)은 걸친 날마다 — 지난달에 시작한 것도 이 달 칸에 이어서 보인다.
  const eventsByDate = useMemo(() => {
    const map = new Map<string, EventOut[]>();
    for (const item of eventData?.items ?? []) {
      for (const date of eventDays(item, date_from, date_to)) {
        const list = map.get(date) ?? [];
        list.push(item);
        map.set(date, list);
      }
    }
    return map;
  }, [eventData, date_from, date_to]);

  // 반복 거래는 회차 날짜로 — 다음 달 이후의 회차, 한 달에 여러 번 나가는 회차도 그 날에 보인다. 회차 목록이 없는
  // 응답(배포 직후 옛 서버·영속 캐시)이면 다음 회차가 적힐 날 하나로 표시한다.
  const recurringDueByDate = useMemo(() => {
    const map = new Map<string, RecurringOut[]>();
    const add = (date: string, item: RecurringOut) => map.set(date, [...(map.get(date) ?? []), item]);
    const due = eventData?.recurring_due ?? [];
    const occurrences = eventData?.recurring_occurrences;
    if (occurrences) {
      const byId = new Map(due.map((item) => [item.id, item]));
      for (const { recurring_id, date } of occurrences) {
        const item = byId.get(recurring_id);
        if (item) add(date, item);
      }
    } else {
      for (const item of due) add(nextPostDate(item), item);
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
