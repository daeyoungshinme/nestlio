import { useCashflowPlan } from "@/hooks/usePlanQueries";
import { categoryBudgetLeft } from "@/utils/categoryBudget";
import { cautionTextClass } from "@/utils/colors";

interface Props {
  categoryId: string;
  /** 거래 날짜("YYYY-MM-DD") — 이 날이 든 달의 예산을 본다. */
  transactionDate: string;
  amount: string;
}

/** 새 지출에 고른 카테고리의 남은 예산 한 줄 — 저장한 뒤 알림이 아니라 적는 동안 알게. 예산이 없거나 못 받으면 그리지
 * 않는다. "계획" 칩(TransactionQuickPicks)과 같은 캐시라 요청이 늘지 않는다. */
export default function CategoryBudgetLine({ categoryId, transactionDate, amount }: Props) {
  const yearMonth = transactionDate.slice(0, 7);
  const { data } = useCashflowPlan(yearMonth, { enabled: yearMonth.length === 7 });
  const row = data?.category_budgets.find((r) => String(r.category_id) === categoryId);
  const left = categoryBudgetLeft(row, yearMonth, amount);
  if (!left) return null;
  return (
    <p className={`-mt-1 text-xs ${left.over ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}>{left.text}</p>
  );
}
