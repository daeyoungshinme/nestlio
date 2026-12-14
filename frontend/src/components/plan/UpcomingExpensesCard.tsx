import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { addAnnualPlanIrregularMonth } from "@/api/annualPlan";
import Button from "@/components/common/Button";
import { PLAN_RELATED_KEYS } from "@/constants/queryKeys";
import { annualPlanLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useUpcomingExpenses } from "@/hooks/useUpcomingExpenses";
import { yearOf } from "@/utils/date";
import { formatKrw, formatYearMonth } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { UpcomingExpenseOut } from "@/types";

function sourceLabel(item: UpcomingExpenseOut): string {
  if (item.source === "plan") return "계획";
  if (item.source === "recurring") return item.due_date ? `매년 반복 · ${Number(item.due_date.slice(8, 10))}일` : "매년 반복";
  const origin =
    item.source === "insurance"
      ? `보험 갱신${item.due_date ? ` · ${Number(item.due_date.slice(8, 10))}일` : ""}`
      : item.memo
        ? `작년 이맘때 "${item.memo}"`
        : "작년 이맘때";
  return item.plan_action ? `${origin} · 계획에 없음` : origin;
}

/** 이번 달 계획 아래 "다가오는 큰 지출" — 다음 달부터 석 달 안의 비정기 지출과, 미리 매달 떼어 둘 금액. 보조 정보라 없거나
 * 조회에 실패하면 그리지 않는다. */
export default function UpcomingExpensesCard({ yearMonth }: { yearMonth: string }) {
  const { data } = useUpcomingExpenses(yearMonth);
  const queryClient = useQueryClient();
  const addToPlan = useMutation({
    mutationFn: addAnnualPlanIrregularMonth,
    onSuccess: (_, { year_month, amount }) => {
      toast(`${formatYearMonth(year_month)} 계획에 ${formatKrw(amount)}을 넣었어요. 금액은 연간 계획에서 고칠 수 있어요.`, "success");
      // 새 목록이 오기 전에 한 번 더 눌러도 서버가 거절한다(409)
      invalidateKeys(queryClient, PLAN_RELATED_KEYS);
    },
  });
  if (!data || data.months.length === 0) return null;
  const emptyPlan = data.months.find((m) => m.items.some((i) => i.plan_action === "start_plan"));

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
              <li key={`${item.source}-${item.name}-${i}`} className="flex items-center justify-between gap-3">
                <span className="min-w-0">
                  <span className="block truncate text-sm text-gray-900 dark:text-gray-50">{item.name}</span>
                  <span className="block truncate text-xs text-gray-500 dark:text-gray-400">{sourceLabel(item)}</span>
                </span>
                <span className="flex shrink-0 items-center gap-2">
                  <span className="text-sm tabular-nums text-gray-900 dark:text-gray-50">{formatKrw(item.amount)}</span>
                  {item.plan_action === "add" && item.category_id !== null && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={addToPlan.isPending}
                      aria-label={`${item.name} ${formatYearMonth(month.year_month)} 계획에 넣기`}
                      onClick={() =>
                        addToPlan.mutate({ year_month: month.year_month, category_id: item.category_id!, amount: item.amount })
                      }
                    >
                      계획에 넣기
                    </Button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {emptyPlan && (
        <Link
          to={annualPlanLink(yearOf(emptyPlan.year_month))}
          className={`inline-flex items-center text-xs font-semibold text-primary-600 dark:text-primary-400 ${TOUCH_TARGET_MIN_HEIGHT}`}
        >
          {yearOf(emptyPlan.year_month)}년 계획 시작하기
        </Link>
      )}
    </section>
  );
}
