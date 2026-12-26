import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import NoSpendLine, { noSpendSentence } from "@/components/home/NoSpendLine";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { NoSpendOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const NO_SPEND: NoSpendOut = {
  year_month: "2026-08",
  days: ["2026-08-03", "2026-08-09", "2026-08-10", "2026-08-12"],
  count: 4,
  counted_days: 14,
  previous: { count: 2, counted_days: 14 },
};

afterEach(() => resetApiMock());

describe("noSpendSentence", () => {
  it("compares with the same days last month when there is one", () => {
    expect(noSpendSentence(NO_SPEND)).toBe("이번 달 무지출 4일 · 지난달 이맘때 2일");
    expect(noSpendSentence({ ...NO_SPEND, previous: null })).toBe("이번 달 무지출 4일");
  });
});

describe("NoSpendLine", () => {
  it("asks for this month and links to its ledger", async () => {
    let asked: unknown;
    mockApi({
      "GET /dashboard/no-spend": (params: unknown) => {
        asked = params;
        return NO_SPEND;
      },
    });
    renderPage(<NoSpendLine today="2026-08-15" />);

    const link = await screen.findByRole("link", { name: "이번 달 무지출 4일 · 지난달 이맘때 2일" });
    expect(link).toHaveAttribute("href", "/transactions?month=2026-08");
    expect(asked).toEqual({ year_month: "2026-08" });
  });

  it("draws nothing on the 1st, when no day has been counted yet", async () => {
    mockApi({ "GET /dashboard/no-spend": { ...NO_SPEND, days: [], count: 0, counted_days: 0, previous: null } });
    const { container } = renderPage(<NoSpendLine today="2026-08-01" />);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
  });
});
