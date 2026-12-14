import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchMerchantSpending } from "@/api/reports";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import SegmentedControl from "@/components/common/SegmentedControl";
import type { SegmentedOption } from "@/components/common/SegmentedControl";
import SkeletonCard from "@/components/common/SkeletonCard";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerSearchLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { formatKrw } from "@/utils/format";
import type { MerchantSpendingOut } from "@/types";

const PERIODS: SegmentedOption<1 | 12>[] = [
  { value: 1, label: "한 달" },
  { value: 12, label: "12개월" },
];
const COLLAPSED_COUNT = 5;

/** 절감 점검 › 소비의 "어디에 많이 썼나" — 거래 메모로 묶은 가게별 지출. 누르면 가계부에서 그 이름을 전체 기간으로 찾는다. */
export default function MerchantSpendingSection({ yearMonth, owner }: { yearMonth: string; owner?: string }) {
  const [months, setMonths] = useState<1 | 12>(1);
  const query = useQuery({
    queryKey: QUERY_KEYS.merchantSpending(yearMonth, months, owner),
    queryFn: () => fetchMerchantSpending(yearMonth, months, owner),
    staleTime: STALE_TIME.MEDIUM,
    placeholderData: keepPreviousData,
  });
  return (
    <section className="card space-y-3" aria-labelledby="merchant-spending-title">
      <div className="flex items-center justify-between gap-3">
        <h2 id="merchant-spending-title" className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          어디에 많이 썼나
        </h2>
        <SegmentedControl options={PERIODS} value={months} onChange={setMonths} ariaLabel="기간" size="sm" />
      </div>
      <QueryBoundary query={query} errorMessage="가게별 지출을 불러오지 못했어요." loadingFallback={<SkeletonCard rows={4} />}>
        {(data) => (
          <div className={query.isPlaceholderData ? "opacity-60 transition-opacity" : ""} aria-busy={query.isPlaceholderData}>
            <MerchantList data={data} />
          </div>
        )}
      </QueryBoundary>
    </section>
  );
}

function MerchantList({ data }: { data: MerchantSpendingOut }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? data.items : data.items.slice(0, COLLAPSED_COUNT);
  const total = Number(data.total_expense);
  return (
    <div className="space-y-2">
      {data.items.length === 0 ? (
        <EmptyState compact title="메모가 있는 지출이 없어요" description="내역에 가게 이름을 적어 두면 모아서 보여 드려요." />
      ) : (
        <ol className="divide-y divide-gray-100 dark:divide-gray-800">
          {shown.map((item) => {
            const share = total > 0 ? Math.round((Number(item.amount) / total) * 100) : 0;
            return (
              <li key={item.name}>
                <Link
                  to={ledgerSearchLink(item.name)}
                  className={`flex items-center justify-between gap-3 py-2 ${TOUCH_TARGET_MIN_HEIGHT}`}
                >
                  <span className="min-w-0">
                    <span className="block truncate text-sm text-gray-900 dark:text-gray-50">{item.name}</span>
                    <span className="block text-xs text-gray-500 dark:text-gray-400">
                      {item.category_name} · {item.count}번
                      {item.count > 1 && item.average_amount !== null && ` · 한 번에 ${formatKrw(item.average_amount)}`}
                    </span>
                  </span>
                  <span className="shrink-0 text-right">
                    <span className="block text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                      {formatKrw(item.amount)}
                    </span>
                    {share > 0 && <span className="block text-xs text-gray-500 dark:text-gray-400">지출의 {share}%</span>}
                  </span>
                </Link>
              </li>
            );
          })}
        </ol>
      )}
      {data.items.length > COLLAPSED_COUNT && (
        <Button size="sm" variant="secondary" className="w-full justify-center" onClick={() => setExpanded(!expanded)}>
          {expanded ? "접기" : `${data.items.length}곳 모두 보기`}
        </Button>
      )}
      <p className="text-xs text-gray-500 dark:text-gray-400">
        내역의 메모로 묶은 추정이에요. 누르면 전체 기간에서 찾아요.
        {data.unlabeled_count > 0 && ` 메모 없는 지출 ${data.unlabeled_count}건 ${formatKrw(data.unlabeled_amount)}은 빠져 있어요.`}
      </p>
    </div>
  );
}
