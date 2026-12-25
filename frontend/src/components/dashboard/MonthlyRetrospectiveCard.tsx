import { memo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronDown, Crown } from "lucide-react";
import SkeletonCard from "@/components/common/SkeletonCard";
import { fetchMonthlyRetrospective } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ROUTES, ledgerCategoryLink, monthCloseLink, planViewLink } from "@/constants/routes";
import { accentOutlineClass, cautionTextClass } from "@/utils/colors";
import { diffAmounts } from "@/utils/amount";
import { coupleContribution } from "@/utils/contribution";
import { formatKrw, formatKrwCompact, formatYearMonth } from "@/utils/format";
import { netExpenseLabel } from "@/utils/refund";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import type { CashflowPlanSummaryOut } from "@/types";

const PLAN_SECTIONS: { key: "income" | "fixed" | "variable" | "irregular"; label: string }[] = [
  { key: "income", label: "수입" },
  { key: "fixed", label: "고정" },
  { key: "variable", label: "변동" },
  { key: "irregular", label: "비정기" },
];

/** 계획이 있던 섹션만 "실적 / 계획(%)". */
function planRows(summary: CashflowPlanSummaryOut) {
  return PLAN_SECTIONS.flatMap(({ key, label }) => {
    const row = summary[key];
    if (Number(row.planned) <= 0 || row.actual === null) return [];
    return [{ key, label, planned: row.planned, actual: row.actual, pct: row.pct }];
  });
}

const actionLinkClass = `inline-flex items-center px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full text-xs font-medium ${accentOutlineClass()}`;

/** `yearMonth`: 홈을 연 달 — 회고는 그 전달 것이라 달이 바뀌면 새로 받는다. */
function MonthlyRetrospectiveCard({ yearMonth }: { yearMonth: string }) {
  const [open, setOpen] = useState(false);
  const { data, isLoading, isError } = useQuery({
    queryKey: QUERY_KEYS.monthlyRetrospective(yearMonth),
    queryFn: fetchMonthlyRetrospective,
  });

  // 지난달 회고는 보조 위젯이라, 불러오지 못하면 대시보드에 에러를 띄우기보다 조용히 숨긴다.
  if (isError && !data) {
    return null;
  }
  if (isLoading || !data) {
    return <SkeletonCard rows={2} />;
  }

  const { total: totalSavings, leaderName } = coupleContribution(data.owner_totals);
  // 영속 캐시(24h)의 옛 응답엔 이 필드가 없다 — 없으면 빈 목록으로 본다.
  const overspent = data.overspent_categories ?? [];

  return (
    <div className="card">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`w-full flex items-center justify-between gap-2 ${TOUCH_TARGET_MIN_HEIGHT}`}
      >
        <div className="text-left">
          <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300">
            {formatYearMonth(data.year_month)} 우리 부부 회고
          </h3>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            함께 {formatKrw(totalSavings)} 모았어요
            {leaderName && (
              <span className="ml-1 inline-flex items-center gap-0.5 text-primary-600 dark:text-primary-400">
                <Crown size={11} aria-hidden="true" />
                저축 리더 {leaderName}
              </span>
            )}
          </p>
        </div>
        <ChevronDown
          size={18}
          className={`shrink-0 text-gray-400 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <div className="mt-4 space-y-4 border-t border-gray-100 dark:border-gray-800 pt-4">
          {data.owner_totals.length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">각자 모은 돈</p>
              <div className="space-y-1">
                {data.owner_totals.map((o) => (
                  <div key={o.owner_user_id ?? "shared"} className="flex items-center justify-between text-sm">
                    <span className="text-gray-700 dark:text-gray-300">{o.display_name}</span>
                    <span className="text-gray-500 dark:text-gray-400">{formatKrw(o.savings)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {data.plan_summary && planRows(data.plan_summary).length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">계획 대비 실적</p>
              <div className="space-y-1">
                {planRows(data.plan_summary).map((r) => (
                  <div key={r.key} className="flex items-center justify-between text-sm">
                    <span className="text-gray-700 dark:text-gray-300">{r.label}</span>
                    <span className="text-gray-500 dark:text-gray-400">
                      {formatKrwCompact(Number(r.actual))} / {formatKrwCompact(Number(r.planned))}
                      {r.pct !== null && ` (${Math.round(r.pct)}%)`}
                    </span>
                  </div>
                ))}
              </div>
              {overspent.map((c) => (
                <p key={c.category_id} className={`mt-1 text-xs ${cautionTextClass()}`}>
                  {c.name} 예산보다 {formatKrw(diffAmounts(c.actual, c.budget))} 더 썼어요
                </p>
              ))}
            </div>
          )}
          {data.top_categories.length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">많이 쓴 카테고리</p>
              <div className="space-y-1">
                {data.top_categories.map((c) => (
                  <div key={c.category_id} className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-1.5 min-w-0">
                      <span
                        className="size-2 rounded-full shrink-0"
                        style={{ backgroundColor: c.color }}
                        aria-hidden="true"
                      />
                      <span className="text-gray-700 dark:text-gray-300 truncate">{c.name}</span>
                    </span>
                    <span className="text-gray-500 dark:text-gray-400 shrink-0">{netExpenseLabel(c.amount)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div>
            <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">이번 달에 해볼 것</p>
            <div className="flex flex-wrap gap-1.5">
              <Link to={monthCloseLink(data.year_month)} className={actionLinkClass}>
                지난달 정리하기
              </Link>
              <Link to={planViewLink("이번 달")} className={actionLinkClass}>
                이번 달 계획 다듬기
              </Link>
              {overspent.map((c) => (
                <Link key={c.category_id} to={ledgerCategoryLink(c.category_id, data.year_month)} className={actionLinkClass}>
                  {c.name} 지출 보기
                </Link>
              ))}
              <Link to={ROUTES.savingsReview} className={actionLinkClass}>
                절감 점검 보기
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default memo(MonthlyRetrospectiveCard);
