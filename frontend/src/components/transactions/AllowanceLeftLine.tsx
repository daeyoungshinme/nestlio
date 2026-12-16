import { useQuery } from "@tanstack/react-query";
import { fetchAllowanceStatus } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { allowanceLeft } from "@/utils/categoryBudget";
import { cautionTextClass } from "@/utils/colors";

interface Props {
  ownerId: string;
  currentUserId?: string;
  /** 거래 날짜("YYYY-MM-DD") — 이 날이 든 달의 용돈을 본다. */
  transactionDate: string;
  amount: string;
}

/** 새 지출을 쓴 사람의 남은 용돈 한 줄(홈 "각자 용돈"과 같은 캐시). 용돈을 안 정했거나 못 받으면 그리지 않는다. */
export default function AllowanceLeftLine({ ownerId, currentUserId, transactionDate, amount }: Props) {
  const yearMonth = transactionDate.slice(0, 7);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.allowanceStatus(yearMonth),
    queryFn: () => fetchAllowanceStatus(yearMonth),
    enabled: yearMonth.length === 7,
  });
  const left = allowanceLeft(data?.find((r) => r.user_id === ownerId), currentUserId, yearMonth, amount);
  if (!left) return null;
  return (
    <p className={`-mt-1 text-xs ${left.over ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}>{left.text}</p>
  );
}
