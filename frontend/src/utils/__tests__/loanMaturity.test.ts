import { describe, expect, it } from "vitest";
import { loanMaturity } from "@/utils/loanMaturity";

const JEONSE = {
  balance: "200000000",
  origination_year_month: "2025-03",
  term_months: 24,
  repayment_method: "bullet",
} as const;

describe("loanMaturity", () => {
  it("한꺼번에 갚을 대출은 3개월 전부터 강조한다", () => {
    expect(loanMaturity(JEONSE, "2026-11")).toEqual({ label: "만기 2027년 3월", caution: false });
    expect(loanMaturity(JEONSE, "2026-12")?.caution).toBe(true);
    expect(loanMaturity({ ...JEONSE, repayment_method: null }, "2027-03")?.caution).toBe(true);
  });

  it("나눠 갚는 대출은 만기 달만 보인다", () => {
    expect(loanMaturity({ ...JEONSE, repayment_method: "equal_payment" }, "2027-02")?.caution).toBe(false);
  });

  it("만기가 지났는데 잔액이 남았으면 기간을 고치라고 안내한다", () => {
    expect(loanMaturity(JEONSE, "2027-04")?.label).toContain("대출기간을 고쳐 주세요");
  });

  it("대출연월·기간이 없거나 다 갚았으면 보이지 않는다", () => {
    expect(loanMaturity({ ...JEONSE, term_months: null }, "2026-12")).toBeNull();
    expect(loanMaturity({ ...JEONSE, origination_year_month: null }, "2026-12")).toBeNull();
    expect(loanMaturity({ ...JEONSE, balance: "0.00" }, "2027-04")).toBeNull();
  });
});
