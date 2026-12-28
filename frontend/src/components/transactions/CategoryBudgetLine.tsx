import { useCashflowPlan } from "@/hooks/usePlanQueries";
import { useGoals } from "@/hooks/useReferenceData";
import { capChallengeLeft, categoryBudgetLeft, type LeftMessage } from "@/utils/categoryBudget";
import { cautionTextClass } from "@/utils/colors";

interface Props {
  categoryId: string;
  /** 거래 날짜("YYYY-MM-DD") — 이 날이 든 달의 예산을 본다. */
  transactionDate: string;
  amount: string;
}

/** 새 지출에 고른 카테고리의 남은 예산 한 줄 — 저장한 뒤 알림이 아니라 적는 동안 알게. 예산이 없거나 못 받으면 그리지
 * 않는다. "계획" 칩(TransactionQuickPicks)과 같은 캐시라 요청이 늘지 않는다. 그 카테고리가 든 진행 중 지출 상한 챌린지가
 * 있으면 남은 여유도 한 줄씩(목표 목록 캐시 — 거래를 저장하면 함께 무효화된다). */
export default function CategoryBudgetLine({ categoryId, transactionDate, amount }: Props) {
  const yearMonth = transactionDate.slice(0, 7);
  const { data } = useCashflowPlan(yearMonth, { enabled: yearMonth.length === 7 });
  const { data: goals } = useGoals();
  const row = data?.category_budgets.find((r) => String(r.category_id) === categoryId);
  const budget = categoryBudgetLeft(row, yearMonth, amount);
  const lines: LeftMessage[] = [
    ...(budget ? [budget] : []),
    ...capChallengeLeft(goals ?? [], categoryId, transactionDate, amount),
  ];
  if (lines.length === 0) return null;
  return (
    <>
      {lines.map((left, i) => (
        <p
          key={`${i}:${left.text}`}
          className={`-mt-1 text-xs ${left.over ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}
        >
          {left.text}
        </p>
      ))}
    </>
  );
}
