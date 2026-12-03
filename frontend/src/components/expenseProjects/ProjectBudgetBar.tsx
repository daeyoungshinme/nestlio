import ProgressBar from "@/components/common/ProgressBar";
import { planStatusBarClass, planStatusTextClass } from "@/utils/colors";
import { projectBudgetView } from "@/utils/expenseProjects";
import { formatKrw, formatPercent } from "@/utils/format";

/** 예산 막대와 남은(또는 넘친) 금액 — 예산을 안 정했으면 그리지 않는다. */
export default function ProjectBudgetBar({ spent, budget }: { spent: string; budget: string }) {
  const view = projectBudgetView(spent, budget);
  if (!view) return null;
  return (
    <div className="space-y-1">
      <ProgressBar pct={view.pct} barClassName={planStatusBarClass(view.status)} />
      <div className="flex flex-wrap justify-between gap-x-3 text-xs text-gray-500 dark:text-gray-400">
        <span>
          예산 {formatKrw(budget)} 중 {formatPercent(view.pct)}
        </span>
        <span className={view.over ? planStatusTextClass(view.status) : ""}>
          {view.over ? `${formatKrw(-view.remaining)} 초과` : `${formatKrw(view.remaining)} 남음`}
        </span>
      </div>
    </div>
  );
}
