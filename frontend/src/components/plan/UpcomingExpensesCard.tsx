import { Link } from "react-router-dom";
import { annualPlanLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useUpcomingExpenses } from "@/hooks/useUpcomingExpenses";
import { yearOf } from "@/utils/date";
import { formatKrw, formatYearMonth } from "@/utils/format";
import type { UpcomingExpenseOut } from "@/types";

function sourceLabel(item: UpcomingExpenseOut): string {
  if (item.source === "plan") return "계획";
  if (item.source === "recurring") return item.due_date ? `매년 반복 · ${Number(item.due_date.slice(8, 10))}일` : "매년 반복";
  return item.memo ? `작년 이맘때 "${item.memo}" · 계획에 없음` : "작년 이맘때 · 계획에 없음";
}

/** 이번 달 계획 아래 "다가오는 큰 지출" — 다음 달부터 석 달 안의 비정기 지출과, 미리 매달 떼어 둘 금액. 보조 정보라 없거나
 * 조회에 실패하면 그리지 않는다. */
export default function UpcomingExpensesCard({ yearMonth }: { yearMonth: string }) {
  const { data } = useUpcomingExpenses(yearMonth);
  if (!data || data.months.length === 0) return null;
  const unplanned = data.months.find((m) => m.items.some((i) => i.source === "last_year"));

  return (
    <section className="card space-y-3" aria-labelledby="upcoming-expenses-title">
      <div>
        <h2 id="upcoming-expenses-title" className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          다가오는 큰 지출
        </h2>
        <p className="mt-1 text-sm text-gray-900 dark:text-gray-50">
          석 달 안에 {formatKrw(data.total)} · 이번 달부터 매달 <strong>{formatKrw(data.monthly_reserve)}</strong>씩 떼어 두면 돼요
        </p>
      </div>
      {data.months.map((month) => (
        <div key={month.year_month}>
          <div className="flex justify-between gap-3 text-xs font-medium text-gray-500 dark:text-gray-400">
            <span>{formatYearMonth(month.year_month)}</span>
            <span className="tabular-nums">{formatKrw(month.total)}</span>
          </div>
          <ul className="mt-1 space-y-1">
            {month.items.map((item, i) => (
              <li key={`${item.source}-${item.name}-${i}`} className="flex items-baseline justify-between gap-3">
                <span className="min-w-0">
                  <span className="block truncate text-sm text-gray-900 dark:text-gray-50">{item.name}</span>
                  <span className="block truncate text-xs text-gray-500 dark:text-gray-400">{sourceLabel(item)}</span>
                </span>
                <span className="shrink-0 text-sm tabular-nums text-gray-900 dark:text-gray-50">{formatKrw(item.amount)}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {unplanned && (
        <Link
          to={annualPlanLink(yearOf(unplanned.year_month))}
          className={`inline-flex items-center text-xs font-semibold text-primary-600 dark:text-primary-400 ${TOUCH_TARGET_MIN_HEIGHT}`}
        >
          연간 계획에 넣기
        </Link>
      )}
    </section>
  );
}
