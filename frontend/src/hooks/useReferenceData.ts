import { useQuery } from "@tanstack/react-query";
import { fetchAccounts } from "@/api/accounts";
import { fetchCards } from "@/api/cards";
import { fetchCategories } from "@/api/categories";
import { fetchDashboardBootstrap } from "@/api/dashboardBootstrap";
import { fetchExpenseProjects } from "@/api/expenseProjects";
import { fetchGoals } from "@/api/goals";
import { fetchLoans } from "@/api/loans";
import { fetchNetWorth } from "@/api/netWorth";
import { fetchRecurring } from "@/api/recurring";
import { fetchSavingsProducts } from "@/api/savingsProducts";
import { fetchSettings } from "@/api/settings";
import { fetchTags } from "@/api/tags";
import { fetchMe, fetchUsers } from "@/api/users";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";

/** 여러 화면이 공유하는, 느리게 변하는 참조 데이터(계좌·카드·카테고리·저축상품·유저·설정·목표·대출·순자산) 쿼리 훅.
 *
 * raw `useQuery` + 제각각 `staleTime`(LONG/MEDIUM/미지정)으로 ~15개 파일 30여 곳에서
 * 재선언되던 것을 하나로 모아, 쿼리 키(`QUERY_KEYS`)와 기본 `staleTime`을 한 곳에서
 * 관리한다. 참조 데이터는 관련 mutation이 성공 시 해당 키를 invalidate하므로
 * `staleTime`은 정합성이 아니라 백그라운드 리페치 빈도에만 영향을 준다.
 *
 * 호출부가 마운트 조건(`enabled`)이나 리페치 주기(`staleTime`)를 조정해야 하면
 * `options`로 넘겨 기본값을 덮어쓴다. */
type RefDataOptions = { enabled?: boolean; staleTime?: number };

export function useAccounts(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.accounts,
    queryFn: fetchAccounts,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useCards(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.cards,
    queryFn: fetchCards,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useExpenseProjects(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.expenseProjects,
    queryFn: fetchExpenseProjects,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

/** 거래 태그(자동완성·설정 관리). */
export function useTags(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.tags,
    queryFn: fetchTags,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useCategories(kind?: "income" | "expense", options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.categories(kind),
    queryFn: () => fetchCategories(kind),
    staleTime: STALE_TIME.LONG,
    ...options,
  });
}

export function useSavingsProducts(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.savingsProducts,
    queryFn: fetchSavingsProducts,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useUsers(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.users,
    queryFn: fetchUsers,
    staleTime: STALE_TIME.LONG,
    ...options,
  });
}

export function useMe(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.me,
    queryFn: fetchMe,
    staleTime: STALE_TIME.LONG,
    ...options,
  });
}

export function useSettings(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.settings,
    queryFn: fetchSettings,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useGoals(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.financialGoals,
    queryFn: fetchGoals,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useLoans(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.loans,
    queryFn: fetchLoans,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

export function useNetWorth(months = 12, options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.netWorth(months),
    queryFn: () => fetchNetWorth(months),
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

/** 대시보드 첫 화면 전용 — settings/net-worth/financial-goals/savings-products/users를
 * 하나의 요청으로 묶어서 가져온다(고지연 환경에서 병렬 요청 수를 줄이기 위함). 다른 화면은
 * 계속 위 개별 훅을 쓴다. */
export function useDashboardBootstrap(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.dashboardBootstrap,
    queryFn: fetchDashboardBootstrap,
    staleTime: STALE_TIME.MEDIUM,
    ...options,
  });
}

/** 배우자(나를 뺀 가구 구성원) — useMe/useUsers와 같은 캐시를 읽는다. 아직 로딩 중이거나 혼자면 undefined. */
export function useSpouse() {
  const me = useMe().data;
  const users = useUsers().data;
  return me ? users?.find((u) => u.id !== me.id) : undefined;
}

/** 반복 내역 전체(중지된 것 포함) — 반복 내역 관리 시트와 보험 계약의 "연결할 반복 내역"이 같은 캐시를 쓴다. */
export function useRecurringAll(options?: RefDataOptions) {
  return useQuery({
    queryKey: QUERY_KEYS.recurring,
    queryFn: () => fetchRecurring({ include_inactive: true }),
    ...options,
  });
}
