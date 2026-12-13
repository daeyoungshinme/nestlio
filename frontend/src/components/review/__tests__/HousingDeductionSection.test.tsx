import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_LOAN_DRAFT, toLoanPayload } from "@/components/accounts/LoanFormModal";
import { draftFromProduct, toSavingsProductPayload } from "@/components/accounts/SavingsProductFormModal";
import HousingDeductionSection from "@/components/review/HousingDeductionSection";
import { housingDeductionAdvice } from "@/components/review/housingDeductionAdvice";
import { mockApi } from "@/test/apiMock";
import { ME, savingsProduct } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { HousingDeductionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const ESTIMATE = {
  subscription_eligible: true,
  deduction: "480000",
  limit: "4000000",
  subscription_room: "1800000",
  extra_deduction: "720000",
};

function deduction(overrides: Partial<HousingDeductionOut> = {}): HousingDeductionOut {
  return {
    year: 2026,
    rule_registered: true,
    can_still_pay: true,
    has_subscription: true,
    has_jeonse: false,
    people: [{ user_id: ME.id, display_name: "나", subscription_paid: "1200000", jeonse_repaid: "0", estimate: ESTIMATE }],
    unassigned: "0",
    ...overrides,
  };
}

const show = (data: HousingDeductionOut) => {
  mockApi({ "GET /dashboard/housing-deduction": data });
  renderPage(<HousingDeductionSection year={data.year} />, { route: "/review" });
};

describe("housingDeductionAdvice", () => {
  it("총급여가 넘거나 더 늘릴 공제가 없으면 넣으라고 하지 않는다", () => {
    expect(housingDeductionAdvice({ ...ESTIMATE, subscription_eligible: false })).toContain("공제되지 않아요");
    expect(housingDeductionAdvice({ ...ESTIMATE, subscription_room: "0" })).toContain("더 늘릴 수 있는 공제는 없어요");
  });
});

describe("HousingDeductionSection", () => {
  it("예상 공제액과 더 넣을 수 있는 청약저축을 보인다", async () => {
    show(deduction());
    expect(await screen.findByText("예상 공제액 480,000원")).toBeInTheDocument();
    expect(screen.getByText("12월 31일까지 청약저축에 1,800,000원 더 넣으면 공제액이 720,000원 늘어요.")).toBeInTheDocument();
  });

  it("끝난 해에는 더 넣으라고 하지 않는다", async () => {
    show(deduction({ can_still_pay: false }));
    expect(await screen.findByText("예상 공제액 480,000원")).toBeInTheDocument();
    expect(screen.queryByText(/^12월 31일까지 청약/)).not.toBeInTheDocument();
  });

  it("전세대출만 있으면 청약저축 안내를 붙이지 않는다", async () => {
    show(deduction({ has_subscription: false, has_jeonse: true }));
    expect(await screen.findByText("예상 공제액 480,000원")).toBeInTheDocument();
    expect(screen.queryByText(/^12월 31일까지 청약/)).not.toBeInTheDocument();
  });

  it("전세대출에 연결된 상환이 없으면 지난 상환을 연결하라고 알린다", async () => {
    show(deduction({ has_jeonse: true }));
    expect(await screen.findByRole("link", { name: "지난 상환 연결하기" })).toBeInTheDocument();
  });

  it("표시한 것이 없으면 자산으로 보낸다", async () => {
    show(deduction({ has_subscription: false }));
    expect(await screen.findByRole("link", { name: "청약저축 표시하기" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "전세대출 표시하기" })).toBeInTheDocument();
  });

  it("공통 소유에 낸 돈은 빠졌다고 알린다", async () => {
    show(deduction({ unassigned: "300000" }));
    expect(await screen.findByRole("link", { name: "상품 소유자 정하기" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "대출 소유자 정하기" })).not.toBeInTheDocument();
  });
});

describe("폼 저장 값", () => {
  it("주택청약 표시는 저축 유형일 때만, 연금과 겹치지 않게 보낸다", () => {
    const draft = draftFromProduct(savingsProduct({ is_housing_subscription: true }));
    expect(toSavingsProductPayload(draft)).toMatchObject({ is_housing_subscription: true, pension_type: null });
    expect(toSavingsProductPayload({ ...draft, product_type: "investment" }).is_housing_subscription).toBe(false);
    expect(toSavingsProductPayload({ ...draft, deduction_kind: "irp" })).toMatchObject({
      is_housing_subscription: false,
      pension_type: "irp",
    });
  });

  it("전세대출 표시를 함께 보낸다", () => {
    expect(toLoanPayload({ ...EMPTY_LOAN_DRAFT, name: "전세", is_jeonse: true }).is_jeonse).toBe(true);
  });
});
