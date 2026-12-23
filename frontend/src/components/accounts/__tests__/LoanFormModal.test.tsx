import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LoanFormModal, { EMPTY_LOAN_DRAFT, loanTermErrors } from "@/components/accounts/LoanFormModal";
import type { LoanDraft } from "@/components/accounts/LoanFormModal";

const draft = (overrides: Partial<LoanDraft>): LoanDraft => ({ ...EMPTY_LOAN_DRAFT, name: "주택담보대출", ...overrides });

describe("loanTermErrors", () => {
  it("빈 칸과 맞는 기간은 통과한다", () => {
    expect(loanTermErrors(draft({}))).toEqual({});
    expect(loanTermErrors(draft({ term_months: "360", repayment_method: "grace_period", grace_months: "12" }))).toEqual({});
  });

  it("0·음수·너무 긴 대출기간을 막는다", () => {
    for (const term_months of ["0", "-12", "601", "1.5"]) {
      expect(loanTermErrors(draft({ term_months })).term).toBeDefined();
    }
  });

  it("거치 기간이 음수이거나 대출기간 이상이면 막고, 거치식이 아니면 보지 않는다", () => {
    const grace = { term_months: "12", repayment_method: "grace_period" as const };
    expect(loanTermErrors(draft({ ...grace, grace_months: "-1" })).grace).toBeDefined();
    expect(loanTermErrors(draft({ ...grace, grace_months: "12" })).grace).toBe("대출기간보다 짧아야 해요.");
    expect(loanTermErrors(draft({ term_months: "12", repayment_method: "equal_payment", grace_months: "12" }))).toEqual({});
  });
});

describe("LoanFormModal", () => {
  it("거치 기간이 대출기간 이상이면 칸에 알리고 저장을 막는다", () => {
    const onSubmit = vi.fn();
    render(
      <LoanFormModal
        initial={draft({ term_months: "24", repayment_method: "grace_period", grace_months: "6" })}
        title="대출 수정"
        submitLabel="저장"
        submitting={false}
        users={[]}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />,
    );
    expect(screen.getByRole("button", { name: "저장" })).toBeEnabled();

    fireEvent.change(screen.getByLabelText(/^거치 기간/), { target: { value: "24" } });
    expect(screen.getByText("대출기간보다 짧아야 해요.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "저장" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/^대출기간/), { target: { value: "0" } });
    expect(screen.getByText("1~600개월로 적어 주세요.")).toBeInTheDocument();
    fireEvent.submit(screen.getByRole("button", { name: "저장" }).closest("form")!);
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
