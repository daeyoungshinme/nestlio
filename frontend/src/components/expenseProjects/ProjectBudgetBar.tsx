import ProgressBar from "@/components/common/ProgressBar";
import { planStatusBarClass, planStatusTextClass } from "@/utils/colors";
import { projectBudgetView } from "@/utils/expenseProjects";
import { formatKrw, formatPercent } from "@/utils/format";

/** 예산 막대와 남은(또는 넘친) 금액 — 예산을 안 정했으면 그리지 않는다. `unbudgeted`(묶음 전체 막대만)는 사용액에 섞인
 * 예산 없는 항목의 몫 — 있으면 한 줄로 밝힌다. */
export default function ProjectBudgetBar({
  spent,
  budget,
  unbudgeted = 0,
}: {
  spent: string;
  budget: string;
  unbudgeted?: number;
}) {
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
      {unbudgeted > 0 && (
        <p className="text-xs text-gray-500 dark:text-gray-400">예산을 정하지 않은 항목에서 쓴 {formatKrw(unbudgeted)}도 들어 있어요.</p>
      )}
    </div>
  );
}
