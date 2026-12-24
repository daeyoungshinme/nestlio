import ProgressBar from "@/components/common/ProgressBar";
import SuggestionHint from "@/components/financialPlan/SuggestionHint";
import { formatKrw, formatPercent } from "@/utils/format";
import { amountToneClass, planStatusBarClass, planStatusTextClass } from "@/utils/colors";
import { netExpenseLabel, netExpensePct } from "@/utils/refund";
import type { BudgetRowOut } from "@/types";

interface Props {
  row: BudgetRowOut;
  nextYearMonthLabel?: string;
  onApplySuggestion?: (row: BudgetRowOut) => void;
  applyingCategoryId?: number | null;
}

export default function CategoryBudgetProgress({ row, nextYearMonthLabel, onApplySuggestion, applyingCategoryId }: Props) {
  // 제안은 계획에 적을 금액과 견준다 — 상한(`budget`)에는 지난달 이월이 섞여 있다.
  const showSuggestion =
    row.status !== "ok" && row.suggested_amount !== null && Number(row.suggested_amount) !== Number(row.planned_budget);

  return (
    <div className="py-2">
      <div className="flex items-center justify-between text-xs text-gray-500 dark:text-gray-400">
        <span className="flex items-center gap-1.5 min-w-0">
          <span
            className="inline-block w-2 h-2 rounded-full shrink-0"
            style={{ backgroundColor: row.color }}
          />
          <span className="truncate">{row.name}</span>
        </span>
        <span className={`shrink-0 font-semibold ${planStatusTextClass(row.status)}`}>
          {formatPercent(netExpensePct(row.pct))} 사용
        </span>
      </div>
      <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
        실제 {netExpenseLabel(row.actual)} / 예산 {formatKrw(row.budget)}
      </p>
      {row.carried !== null && Number(row.carried) !== 0 && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          계획 {formatKrw(row.planned_budget)} · 지난달 이월{" "}
          <span className={amountToneClass(Number(row.carried) > 0 ? "positive" : "negative")}>
            {Number(row.carried) > 0 ? "+" : ""}
            {formatKrw(row.carried)}
          </span>
        </p>
      )}
      <div className="mt-1">
        <ProgressBar pct={netExpensePct(row.pct)} barClassName={planStatusBarClass(row.status)} />
      </div>
      {showSuggestion && (
        <SuggestionHint
          className="mt-1.5"
          actionLabel="다음 달에 반영"
          applying={applyingCategoryId === row.category_id}
          onApply={onApplySuggestion && (() => onApplySuggestion(row))}
        >
          최근 3개월 평균은 {formatKrw(row.suggested_amount!)}이에요.
          {nextYearMonthLabel ? ` ${nextYearMonthLabel} 예산에 반영해볼까요?` : ""}
        </SuggestionHint>
      )}
    </div>
  );
}
