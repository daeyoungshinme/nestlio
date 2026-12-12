import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import LoanProjectionModal from "@/components/accounts/LoanProjectionModal";
import { mockApi } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { LoanOut, LoanProjectionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const LOAN = { id: 7, name: "신용대출", balance: "100000000" } as LoanOut;

const BASE: LoanProjectionOut = {
  loan_id: 7,
  unavailable_reason: null,
  missing_fields: [],
  next_interest: "500000",
  next_principal: "500000",
  base: { payoff_month: "2038-07", months: 139, total_interest: "38975000", balloon: "0" },
  with_extra: null,
};

function open(onEdit = vi.fn()) {
  renderPage(<LoanProjectionModal loan={LOAN} onClose={vi.fn()} onEdit={onEdit} />, { route: "/" });
  return onEdit;
}

describe("LoanProjectionModal", () => {
  it("다 갚는 달과 남은 이자를 보이고, 더 갚을 금액을 넣으면 줄어드는 기간·이자를 보인다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /loans/7/projection": (params: Record<string, unknown> | undefined) =>
        params?.extra_monthly === "500000"
          ? {
              ...BASE,
              with_extra: {
                payoff_month: "2033-10",
                months: 82,
                total_interest: "21900000",
                balloon: "0",
                months_saved: 57,
                interest_saved: "17075000",
              },
            }
          : BASE,
    });
    open();

    expect(await screen.findByText("11년 7개월 남음")).toBeInTheDocument();
    expect(screen.getByText("38,975,000원")).toBeInTheDocument();

    await user.type(screen.getByLabelText("매달 더 갚으면"), "500000");
    expect(await screen.findByText("4년 9개월")).toBeInTheDocument();
    expect(screen.getByText("17,075,000원")).toBeInTheDocument();
  });

  it("빠진 칸이 있으면 무엇을 넣어야 하는지 알리고 수정 폼으로 보낸다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /loans/7/projection": {
        ...BASE,
        unavailable_reason: "missing_fields",
        missing_fields: ["interest_rate", "term_months"],
        next_interest: null,
        next_principal: null,
        base: null,
      },
    });
    const onEdit = open();

    expect(await screen.findByText(/이자율·대출기간/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "대출 정보 고치기" }));
    expect(onEdit).toHaveBeenCalled();
  });
});
