import { useState } from "react";
import { useWeekBudget } from "@/hooks/useWeekBudget";
import { cautionTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { weekBudgetOver, weekSpentSentence } from "@/utils/weekBudget";

/** 가계부 요약 아래 한 줄 — 이번 주 쓴 생활비와 이번 주 몫. 이번 달을 볼 때만, 변동비 예산이 없거나 못 받으면 그리지 않는다. */
export default function LedgerWeekBudgetLine({ yearMonth }: { yearMonth: string }) {
  const [today] = useState(currentDateIso);
  const thisMonth = yearMonth === today.slice(0, 7);
  const { data } = useWeekBudget(today, { enabled: thisMonth });
  if (!thisMonth || !data) return null;
  return (
    <p className={`text-xs ${weekBudgetOver(data) ? cautionTextClass() : "text-gray-600 dark:text-gray-300"}`}>
      {weekSpentSentence(data)}
      {data.basis === "average" && <span className="ml-1 text-[11px] text-gray-500 dark:text-gray-400">(지난 3개월 평균)</span>}
    </p>
  );
}
