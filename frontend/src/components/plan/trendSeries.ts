import type { CategoryTrendOut, CategoryTrendSeriesOut } from "@/types";

/** 추세 차트 시리즈의 데이터 키 — 이름이 아니라 카테고리 id로 잡는다. 백엔드가 덧붙이는 묶음 "기타"(category_id
 * null)와 사용자가 만든 "기타" 카테고리가 이름이 같아도 서로 덮어쓰지 않게. */
export function trendSeriesKey(series: CategoryTrendSeriesOut): string {
  return series.category_id === null ? "other" : `c${series.category_id}`;
}

/** recharts 행: 달마다 `{ name: 표시용 달, [시리즈 키]: 금액 }`. */
export function trendChartRows(
  trend: CategoryTrendOut,
  formatMonth: (yearMonth: string) => string,
): Record<string, string | number>[] {
  return trend.months.map((month, i) => {
    const row: Record<string, string | number> = { name: formatMonth(month) };
    for (const series of trend.series) {
      row[trendSeriesKey(series)] = Number(series.amounts[i]);
    }
    return row;
  });
}
