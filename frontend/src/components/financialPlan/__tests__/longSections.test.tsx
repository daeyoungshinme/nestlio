import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import PlanItemGroups from "@/components/financialPlan/PlanItemGroups";
import { normalizeAnnualItem, normalizeMonthItem } from "@/components/financialPlan/savingsPlanItems";
import type { NormalizedItem } from "@/components/financialPlan/savingsPlanItems";
import type { SavingsProductAnnualPlanItemOut, SavingsProductPlanItemOut } from "@/types";

vi.mock("@/components/financialPlan/SavingsPlanProductRow", () => ({
  default: ({ item }: { item: NormalizedItem }) => <p>{item.name}</p>,
}));
const { default: SavingsPlanTypeGroup } = await import("@/components/financialPlan/SavingsPlanTypeGroup");

const planItem = (id: number, categoryId: number) => ({
  id,
  name: `항목${id}`,
  amount: "10000",
  category_id: categoryId,
  category_name: `카테고리${categoryId}`,
  category_color: null,
});

function renderGroups(count: number) {
  // 두 카테고리에 나눠 담아 접이식 묶음으로 그리게 한다.
  const items = Array.from({ length: count }, (_, i) => planItem(i + 1, (i % 2) + 1));
  render(
    <PlanItemGroups
      items={items}
      categories={[]}
      amountOf={(item) => item.amount}
      renderItem={(item) => <p key={item.id}>{item.name}</p>}
    />,
  );
}

describe("PlanItemGroups", () => {
  it("항목이 20개 이하면 카테고리 묶음을 펼친 채로 시작한다", () => {
    renderGroups(20);
    expect(screen.getByText("항목20")).toBeInTheDocument();
  });

  it("항목이 많으면 묶음을 접고 제목 줄(합계)만 보인다", () => {
    renderGroups(21);
    expect(screen.queryByText("항목1")).toBeNull();
    expect(screen.getByText("카테고리1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /카테고리1/ }));
    expect(screen.getByText("항목1")).toBeInTheDocument();
  });
});

const monthItem = (id: number, planned: string, actual: string) =>
  normalizeMonthItem({
    id,
    name: `상품${id}`,
    product_type: "investment",
    planned,
    actual,
    pct: 0,
    status: "ok",
    suggested_monthly_saving_amount: null,
  } as SavingsProductPlanItemOut);

const SUMMARY = { planned: "0", actual: "0", pct: 0, status: "ok" } as never;

describe("SavingsPlanTypeGroup", () => {
  it("계획도 납입도 없는 상품은 아래 접힌 묶음으로 모은다", () => {
    render(
      <SavingsPlanTypeGroup
        label="투자"
        summary={SUMMARY}
        headerValueText="계획 0원"
        items={[monthItem(1, "300000", "0"), monthItem(2, "0", "50000"), monthItem(3, "0", "0"), monthItem(4, "0", "0")]}
        productById={new Map()}
        users={[]}
        yearMonth="2026-12"
        year={2026}
      />,
    );
    // 계획이 있거나 이번 달 넣은 상품은 그대로 보인다.
    expect(screen.getByText("상품1")).toBeInTheDocument();
    expect(screen.getByText("상품2")).toBeInTheDocument();
    expect(screen.queryByText("상품3")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /계획·납입 없는 상품\s*2개/ }));
    expect(screen.getByText("상품3")).toBeInTheDocument();
    expect(screen.getByText("상품4")).toBeInTheDocument();
  });

  it("연간 보기는 연간 목표와 누적 납입으로 가른다", () => {
    const annual = (annual_target: string, actual: string) =>
      normalizeAnnualItem({ id: 1, name: "a", product_type: "savings", annual_target, target_to_date: "0", actual, pct: 0, status: "ok" } as SavingsProductAnnualPlanItemOut);
    expect(annual("0", "0").idle).toBe(true);
    expect(annual("1200000", "0").idle).toBe(false);
    expect(annual("0", "10000").idle).toBe(false);
  });
});
