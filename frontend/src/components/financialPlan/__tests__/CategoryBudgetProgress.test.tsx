import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import CategoryBudgetProgress from "@/components/financialPlan/CategoryBudgetProgress";
import type { BudgetRowOut } from "@/types";

const ROW: BudgetRowOut = {
  category_id: 1,
  name: "식비",
  type: "variable",
  color: "#000000",
  budget: "130000",
  planned_budget: "100000",
  carried: "30000",
  actual: "120000",
  pct: 92.3,
  status: "warn",
  suggested_amount: "100000",
};

describe("CategoryBudgetProgress", () => {
  it("이월이 있으면 계획 금액과 넘어온 금액을 함께 보여 준다", () => {
    render(<CategoryBudgetProgress row={ROW} />);
    expect(screen.getByText(/예산 130,000원/)).toBeInTheDocument();
    expect(screen.getByText(/계획 100,000원 · 지난달 이월/)).toBeInTheDocument();
    expect(screen.getByText("+30,000원", { normalizer: (s) => s.replace(/\s+/g, "") })).toBeInTheDocument();
  });

  it("넘친 달은 빼서 보여 준다", () => {
    render(<CategoryBudgetProgress row={{ ...ROW, budget: "70000", carried: "-30000" }} />);
    expect(screen.getByText("-30,000원")).toBeInTheDocument();
  });

  it("이월이 없으면 이월 줄이 없다", () => {
    render(<CategoryBudgetProgress row={{ ...ROW, budget: "100000", carried: null }} />);
    expect(screen.queryByText(/지난달 이월/)).not.toBeInTheDocument();
  });

  it("평균 제안은 상한이 아니라 계획 금액과 견준다 — 계획과 같으면 권하지 않는다", () => {
    render(<CategoryBudgetProgress row={ROW} />);
    expect(screen.queryByText(/최근 3개월 평균/)).not.toBeInTheDocument();
  });
});
