import { describe, expect, it } from "vitest";
import { trendChartRows, trendSeriesKey } from "@/components/plan/trendSeries";
import type { CategoryTrendOut } from "@/types";

describe("trendChartRows", () => {
  it("keeps a user category named 기타 apart from the backend catch-all 기타", () => {
    const trend = {
      months: ["2026-10", "2026-11"],
      series: [
        { category_id: 7, name: "기타", color: "#111", amounts: ["1000", "2000"] },
        { category_id: null, name: "기타", color: "#999", amounts: ["30", "40"] },
      ],
    } as unknown as CategoryTrendOut;

    const rows = trendChartRows(trend, (m) => m);

    expect(trend.series.map(trendSeriesKey)).toEqual(["c7", "other"]);
    expect(rows).toEqual([
      { name: "2026-10", c7: 1000, other: 30 },
      { name: "2026-11", c7: 2000, other: 40 },
    ]);
  });
});
