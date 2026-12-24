import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import GoalFundingSourcesCard from "@/components/financialPlan/goalDetail/GoalFundingSourcesCard";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { goal } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { FinancialGoalOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const sources = (count: number) =>
  Array.from({ length: count }, (_, i) => ({
    type: "savings_product",
    id: i + 1,
    name: `연금${i + 1}`,
    amount: "100000",
  })) as FinancialGoalOut["funding_sources"];

beforeEach(() => {
  resetApiMock();
  mockApi({ "GET /savings-products": [] });
});

describe("GoalFundingSourcesCard", () => {
  it("자금원이 여섯 개 이하면 다 보이고 펼치기 버튼이 없다", () => {
    renderPage(<GoalFundingSourcesCard goal={goal({ funding_sources: sources(6) })} />);
    expect(screen.getByText("연금6")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /전체 보기/ })).toBeNull();
  });

  it("많으면 여섯 개만 보이고 전체 보기로 펼친다", () => {
    renderPage(<GoalFundingSourcesCard goal={goal({ funding_sources: sources(14) })} />);
    expect(screen.getByText("연금6")).toBeInTheDocument();
    expect(screen.queryByText("연금7")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "전체 보기 (14개)" }));
    expect(screen.getByText("연금14")).toBeInTheDocument();
  });
});
