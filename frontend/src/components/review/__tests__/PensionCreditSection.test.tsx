import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import PensionCreditSection from "@/components/review/PensionCreditSection";
import { pensionCreditAdvice } from "@/components/review/pensionCreditAdvice";
import { mockApi } from "@/test/apiMock";
import { ME } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { PensionCreditOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const ESTIMATE = {
  credited: "4000000",
  room: "5000000",
  pension_room: "2000000",
  refund: "660000",
  extra_refund: "825000",
};

function credit(overrides: Partial<PensionCreditOut> = {}): PensionCreditOut {
  return {
    year: 2026,
    rule_registered: true,
    can_still_pay: true,
    has_products: true,
    people: [{ user_id: ME.id, display_name: "나", pension_paid: "4000000", irp_paid: "0", estimate: ESTIMATE }],
    unassigned: "0",
    ...overrides,
  };
}

describe("pensionCreditAdvice", () => {
  it("연금저축에 넣을 몫과 IRP에 넣을 몫을 나눠 알려준다", () => {
    expect(pensionCreditAdvice(ESTIMATE)).toBe(
      "12월 31일까지 5,000,000원 더 넣으면 약 825,000원을 더 돌려받아요. 연금저축에는 2,000,000원까지, 나머지는 IRP에 넣어야 해요.",
    );
    expect(pensionCreditAdvice({ ...ESTIMATE, room: "3000000", pension_room: "0" })).toContain("IRP에 넣어야 해요");
  });

  it("총급여를 모르면 금액 없이, 다 채웠으면 다 채웠다고 한다", () => {
    expect(pensionCreditAdvice({ ...ESTIMATE, extra_refund: null })).toContain("더 넣으면 한도를 다 채워요.");
    expect(pensionCreditAdvice({ ...ESTIMATE, room: "0", pension_room: "0" })).toBe("올해 한도를 다 채웠어요.");
  });
});

describe("PensionCreditSection", () => {
  it("사람별 납입액과 돌려받는 세금, 남은 한도를 보인다", async () => {
    mockApi({ "GET /dashboard/pension-credit": credit() });
    renderPage(<PensionCreditSection year={2026} />, { route: "/review" });

    expect(await screen.findByText("약 660,000원 돌려받아요")).toBeInTheDocument();
    expect(screen.getByText(/공제 대상 4,000,000원 \/ 9,000,000원/)).toBeInTheDocument();
    expect(screen.getByText(/^12월 31일까지 5,000,000원/)).toBeInTheDocument();
  });

  it("끝난 해에는 더 넣으라고 하지 않는다", async () => {
    mockApi({ "GET /dashboard/pension-credit": credit({ can_still_pay: false }) });
    renderPage(<PensionCreditSection year={2025} />, { route: "/review" });
    expect(await screen.findByText("약 660,000원 돌려받아요")).toBeInTheDocument();
    expect(screen.queryByText(/^12월 31일까지/)).not.toBeInTheDocument();
  });

  it("표시한 상품이 없으면 자산으로 보낸다", async () => {
    mockApi({ "GET /dashboard/pension-credit": credit({ has_products: false }) });
    renderPage(<PensionCreditSection year={2026} />, { route: "/review" });
    expect(await screen.findByRole("link", { name: "저축·투자에서 표시하기" })).toBeInTheDocument();
  });

  it("공통 소유 상품에 넣은 돈은 빠졌다고 알린다", async () => {
    mockApi({ "GET /dashboard/pension-credit": credit({ unassigned: "300000" }) });
    renderPage(<PensionCreditSection year={2026} />, { route: "/review" });
    expect(await screen.findByRole("link", { name: "상품 소유자 정하기" })).toBeInTheDocument();
  });
});
