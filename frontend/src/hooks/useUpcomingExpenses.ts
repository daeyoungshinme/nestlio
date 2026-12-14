import { useQuery } from "@tanstack/react-query";
import { fetchUpcomingExpenses } from "@/api/dashboard";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";

/** 다가오는 큰 지출 — 이번 달 계획 화면과 월말의 홈이 같은 캐시를 쓴다. `yearMonth`는 이번 달(서버가 오늘로 계산한다). */
export function useUpcomingExpenses(yearMonth: string, enabled = true) {
  return useQuery({
    queryKey: QUERY_KEYS.upcomingExpenses(yearMonth),
    queryFn: () => fetchUpcomingExpenses(),
    staleTime: STALE_TIME.MEDIUM,
    enabled,
  });
}
