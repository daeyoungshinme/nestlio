import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import MonthPaceLine, { monthPaceSentence } from "@/components/home/MonthPaceLine";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { MonthPaceOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const PACE: MonthPaceOut = {
  year_month: "2026-08",
  day: 15,
  last_day: 15,
  this_total: "205000",
  last_total: "120000",
  diff: "85000",
  increases: [{ category_id: 1, name: "식비", amount: "160000", last_amount: "80000", diff: "80000" }],
};

afterEach(() => resetApiMock());

describe("monthPaceSentence", () => {
  it("says more, less or similar against the same day last month", () => {
    expect(monthPaceSentence(PACE)).toBe("지난달 15일까지보다 생활비를 9만원 더 썼어요");
    expect(monthPaceSentence({ ...PACE, diff: "-120000" })).toBe("지난달 15일까지보다 생활비를 12만원 덜 썼어요");
    expect(monthPaceSentence({ ...PACE, diff: "5000" })).toBe("지난달 15일까지와 비슷하게 생활비를 쓰고 있어요");
    expect(monthPaceSentence({ ...PACE, day: 31, last_day: 30 })).toBe(
      "지난달 말일(30일)까지보다 생활비를 9만원 더 썼어요",
    );
  });
});

describe("MonthPaceLine", () => {
  it("links the categories that grew to the ledger", async () => {
    mockApi({ "GET /dashboard/month-pace": PACE });
    renderPage(<MonthPaceLine today="2026-08-15" />);

    const link = await screen.findByRole("link", { name: "식비 +8만원" });
    expect(link).toHaveAttribute("href", "/transactions?category=1&month=2026-08");
  });

  it("draws nothing without a comparison", async () => {
    mockApi({ "GET /dashboard/month-pace": null });
    const { container } = renderPage(<MonthPaceLine today="2026-08-15" />);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
  });
});
