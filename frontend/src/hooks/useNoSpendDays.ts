import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchNoSpend } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { currentDateIso, currentYearMonth } from "@/utils/date";

const EMPTY: ReadonlySet<string> = new Set();

/** 가계부 달력의 무지출 날(생활비를 안 쓴 날) — 보는 달을 서버에 묻는다(홈 무지출 줄과 같은 엔드포인트).
 * 오지 않은 달은 서버도 빈 결과라 묻지 않는다. 표시만 하는 보조 정보라 로딩 중·실패면 빈 집합. */
export function useNoSpendDays(yearMonth: string, enabled: boolean): ReadonlySet<string> {
  const today = currentDateIso();
  const { data } = useQuery({
    queryKey: QUERY_KEYS.noSpend(yearMonth, today),
    queryFn: () => fetchNoSpend(yearMonth),
    enabled: enabled && yearMonth <= currentYearMonth(),
  });
  return useMemo(() => (data ? new Set(data.days) : EMPTY), [data]);
}
