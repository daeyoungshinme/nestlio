import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AccountFormModal, { EMPTY_ACCOUNT_DRAFT } from "@/components/accounts/AccountFormModal";
import type { UserOut } from "@/types";

const USERS = [{ id: "u1", display_name: "나" }] as UserOut[];

function renderForm(onSubmit = vi.fn()) {
  render(
    <AccountFormModal
      initial={{ ...EMPTY_ACCOUNT_DRAFT, name: "통장" }}
      title="계좌 추가"
      amountLabel="초기 잔액"
      submitLabel="추가"
      submitting={false}
      users={USERS}
      onClose={() => {}}
      onSubmit={onSubmit}
    />,
  );
  return onSubmit;
}

describe("AccountFormModal 용도", () => {
  it("용돈 통장은 소유자가 없으면 안내하고 저장을 막는다", () => {
    const onSubmit = renderForm();
    fireEvent.change(screen.getByLabelText("용도"), { target: { value: "allowance" } });

    expect(screen.getByRole("alert")).toHaveTextContent("용돈 통장은 소유자를 지정해야 해요.");
    expect(screen.getByRole("button", { name: "추가" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("소유자"), { target: { value: "u1" } });
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ role: "allowance", owner_user_id: "u1" }));
  });

  it("생활비 통장은 공통으로 저장할 수 있다", () => {
    const onSubmit = renderForm();
    fireEvent.change(screen.getByLabelText("용도"), { target: { value: "living" } });
    fireEvent.click(screen.getByRole("button", { name: "추가" }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ role: "living", owner_user_id: "" }));
  });
});
