import { useQuery } from "@tanstack/react-query";
import { fetchTransactionQuestions } from "@/api/transactionQuestions";
import { QUERY_KEYS } from "@/constants/queryKeys";

/** 해결 안 된 거래 질문 — 가계부 카드·목록 행 배지·홈 줄이 같은 캐시를 본다. 두 사람인 가구에서만 묻는다(`enabled`). */
export function useOpenTransactionQuestions(enabled: boolean) {
  return useQuery({
    queryKey: QUERY_KEYS.openTransactionQuestions,
    queryFn: () => fetchTransactionQuestions(true),
    enabled,
  });
}
