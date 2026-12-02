import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TrendingUp } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { trendChartRows, trendSeriesKey } from "@/components/plan/trendSeries";
import { fetchCategoryTrend } from "@/api/reports";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { STALE_TIME } from "@/constants/queryConfig";
import { useThemeStore } from "@/stores/themeStore";
import { chartTooltipStyle } from "@/utils/colors";
import { formatKrw, formatKrwAxis, formatYearMonth } from "@/utils/format";

const CATEGORY_TREND_MONTHS = 6;
const TREND_TICK_FORMATTER = (value: string) => value.replace(/^\d+년\s*/, "");

/** 최근 N개월 카테고리별 소비 추이 — 고른 해와 무관해 연간 실적 분석과 따로 불러오고 따로 실패한다(연간 보고서가
 * 실패하거나 해를 바꾸는 동안에도 그대로 보인다). 범례를 누르면 그 시리즈를 숨긴다(키는 `trendSeriesKey`). */
export default function CategoryTrendCard() {
  const isDark = useThemeStore((s) => s.isDark);
  const [hiddenSeries, setHiddenSeries] = useState<Set<string>>(new Set());
  const toggleSeries = (key: string) => {
    setHiddenSeries((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  };

  const trendQuery = useQuery({
    queryKey: QUERY_KEYS.categoryTrend(CATEGORY_TREND_MONTHS),
    queryFn: () => fetchCategoryTrend(CATEGORY_TREND_MONTHS),
    staleTime: STALE_TIME.MEDIUM,
  });
  const trend = trendQuery.data;
  const trendData = useMemo(() => (trend ? trendChartRows(trend, formatYearMonth) : undefined), [trend]);

  return (
    <div className="card">
      <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">
        카테고리별 소비 추이 (최근 {CATEGORY_TREND_MONTHS}개월)
      </h3>
      <QueryBoundary
        query={trendQuery}
        compact
        loadingFallback={<SkeletonCard rows={2} />}
        errorMessage="소비 추이를 불러오지 못했어요"
      >
        {(loaded) =>
          loaded.series.length === 0 ? (
            <EmptyState icon={TrendingUp} title="최근 지출 내역이 없어요" compact />
          ) : (
            <div className="h-[240px] sm:h-[280px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendData}>
                  <CartesianGrid strokeDasharray="3 3" className="stroke-gray-200 dark:stroke-gray-700" />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11 }}
                    tickFormatter={TREND_TICK_FORMATTER}
                    interval="preserveStartEnd"
                    minTickGap={8}
                  />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatKrwAxis(Number(v))} width={44} />
                  <Tooltip {...chartTooltipStyle(isDark)} formatter={(v) => formatKrw(Number(v))} />
                  <Legend
                    onClick={(e) => toggleSeries(String(e.dataKey))}
                    wrapperStyle={{ cursor: "pointer" }}
                    formatter={(value, entry) => (
                      <span
                        className={`inline-block py-1 px-0.5 ${hiddenSeries.has(String(entry.dataKey)) ? "line-through opacity-40" : ""}`}
                      >
                        {value}
                      </span>
                    )}
                  />
                  {loaded.series.map((series) => (
                    <Line
                      key={trendSeriesKey(series)}
                      type="monotone"
                      dataKey={trendSeriesKey(series)}
                      name={series.name}
                      stroke={series.color}
                      strokeWidth={2}
                      dot={{ r: 3 }}
                      hide={hiddenSeries.has(trendSeriesKey(series))}
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          )
        }
      </QueryBoundary>
    </div>
  );
}
