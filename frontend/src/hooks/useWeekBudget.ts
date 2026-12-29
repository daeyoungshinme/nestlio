import { useQuery } from "@tanstack/react-query";
import { fetchWeekBudget } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";

/** 이번 주 생활비 — 홈·거래 폼·가계부가 같은 캐시를 쓴다. 보조 정보라 쓰는 곳은 로딩·실패·null이면 그리지 않는다. */
export function useWeekBudget(today: string, options?: { enabled?: boolean }) {
  return useQuery({ queryKey: QUERY_KEYS.weekBudget(today), queryFn: fetchWeekBudget, ...options });
}
