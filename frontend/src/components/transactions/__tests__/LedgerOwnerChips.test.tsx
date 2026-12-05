import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LedgerOwnerChips from "@/components/transactions/LedgerOwnerChips";
import type { TransactionOut, UserOut } from "@/types";

function tx(amount: string, owner: string | null): TransactionOut {
  return { type: "expense", amount, owner_user_id: owner, category: { is_savings: false } } as unknown as TransactionOut;
}

describe("LedgerOwnerChips", () => {
  it("환불이 더 많은 사람은 '-'가 아니라 환불로 보여준다", () => {
    const users = [{ id: "me", display_name: "대영" }] as UserOut[];
    render(
      <LedgerOwnerChips
        items={[tx("50000.00", null), tx("-30000.00", "me")]}
        users={users}
        meId="me"
        userFilter="all"
        onChangeUserFilter={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "공통 5만원" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "나 환불 3만원" })).toBeInTheDocument();
  });
});
