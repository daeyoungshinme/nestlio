import { useState } from "react";
import { useCashflowPlan } from "@/hooks/usePlanQueries";
import { useGoals } from "@/hooks/useReferenceData";
import { useWeekBudget } from "@/hooks/useWeekBudget";
import { capChallengeLeft, categoryBudgetLeft, weekBudgetLeft, type LeftMessage } from "@/utils/categoryBudget";
import { cautionTextClass } from "@/utils/colors";
import type { CategoryOut } from "@/types";
import { currentDateIso } from "@/utils/date";

interface Props {
  categoryId: string;
  /** 고른 카테고리 — 변동 카테고리일 때만 이번 주 생활비 몫을 보인다. */
  category: Pick<CategoryOut, "type" | "is_savings"> | undefined;
  /** 거래 날짜("YYYY-MM-DD") — 이 날이 든 달의 예산을 본다. */
  transactionDate: string;
  amount: string;
}

/** 새 지출에 고른 카테고리의 남은 예산 한 줄 — 저장한 뒤 알림이 아니라 적는 동안 알게. 예산이 없거나 못 받으면 그리지
 * 않는다. "계획" 칩(TransactionQuickPicks)과 같은 캐시라 요청이 늘지 않는다. 그 카테고리가 든 진행 중 지출 상한 챌린지가
 * 있으면 남은 여유도 한 줄씩(목표 목록 캐시 — 거래를 저장하면 함께 무효화된다). 변동 카테고리이고 이번 주 날짜면 이번 주
 * 생활비 몫도(홈과 같은 캐시). */
export default function CategoryBudgetLine({ categoryId, category, transactionDate, amount }: Props) {
  const yearMonth = transactionDate.slice(0, 7);
  const { data } = useCashflowPlan(yearMonth, { enabled: yearMonth.length === 7 });
  const { data: goals } = useGoals();
  const [today] = useState(currentDateIso);
  // 이번 달 거래일 때만 묻는다 — 이번 주는 늘 이번 달 안이다.
  const { data: week } = useWeekBudget(today, { enabled: yearMonth === today.slice(0, 7) });
  const row = data?.category_budgets.find((r) => String(r.category_id) === categoryId);
  const budget = categoryBudgetLeft(row, yearMonth, amount);
  const lines: LeftMessage[] = [
    ...(budget ? [budget] : []),
    ...capChallengeLeft(goals ?? [], categoryId, transactionDate, amount),
  ];
  const weekLeft = weekBudgetLeft(week, category, transactionDate, amount);
  if (weekLeft) lines.push(weekLeft);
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
