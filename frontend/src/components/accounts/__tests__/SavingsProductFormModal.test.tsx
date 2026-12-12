import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MaturityText } from "@/components/accounts/productRowParts";
import SavingsProductFormModal, {
  draftFromProduct,
  EMPTY_PRODUCT_DRAFT,
  toSavingsProductPayload,
} from "@/components/accounts/SavingsProductFormModal";
import { savingsProduct } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

const MATURING = {
  opened_on: "2026-03-15",
  maturity_date: "2027-03-15",
  interest_rate: "3.50",
  deposit_kind: "lump" as const,
};

describe("SavingsProductFormModal 만기", () => {
  it("저축 유형에서만 만기 칸을 보인다", async () => {
    const user = userEvent.setup();
    renderPage(
      <SavingsProductFormModal
        initial={EMPTY_PRODUCT_DRAFT}
        product={null}
        title="추가"
        submitLabel="추가"
        submitting={false}
        users={[]}
        onClose={vi.fn()}
        onSubmit={vi.fn()}
      />,
      { route: "/" },
    );
    expect(screen.getByLabelText("만기일")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "투자" }));
    expect(screen.queryByLabelText("만기일")).toBeNull();
  });

  it("저축이 아니거나 만기일을 비우면 만기 값을 보내지 않는다", () => {
    const draft = draftFromProduct(savingsProduct(MATURING));
    expect(toSavingsProductPayload(draft)).toMatchObject(MATURING);
    expect(toSavingsProductPayload({ ...draft, product_type: "investment" })).toMatchObject({
      opened_on: null,
      maturity_date: null,
      interest_rate: null,
      deposit_kind: null,
    });
    expect(toSavingsProductPayload({ ...draft, maturity_date: "" })).toMatchObject({ maturity_date: null, deposit_kind: null });
  });
});

describe("MaturityText", () => {
  it("예상 수령액을 추정으로 보이고, 만기가 되면 할 일을 안내한다", () => {
    const estimate = { principal: "10000000", interest: "400000", interest_after_tax: "338400", total_after_tax: "10338400" };
    renderPage(
      <MaturityText
        maturity={{ product_id: 1, name: "예금", maturity_date: "2027-03-15", days_left: 0, estimate }}
      />,
      { route: "/" },
    );
    expect(screen.getByText(/10,338,400원.*추정/)).toBeInTheDocument();
    expect(screen.getByText(/오늘 만기/)).toBeInTheDocument();
    expect(screen.getByText(/비활성화해 주세요/)).toBeInTheDocument();
  });
});
