import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import InvestSurplusCard from "@/components/dashboard/InvestSurplusCard";
import { savingsProduct } from "@/test/fixtures";

vi.mock("@/constants/growlio", async (orig) => ({
  ...(await orig<typeof import("@/constants/growlio")>()),
  GROWLIO_APP_URL: "https://growlio.test",
  growlioPortfolioUrl: (id: string) => `https://growlio.test/portfolio?account=${id}`,
}));

const invest = (id: number, name: string) =>
  savingsProduct({ id, name, product_type: "investment", growlio_account_id: `g${id}` });
const PRODUCTS = [invest(1, "ISA계좌"), invest(2, "KIS일반"), invest(3, "연금(22)")];
const SURPLUS = { emergency_fund_portion: "0", investable_portion: "3863354" };

describe("InvestSurplusCard", () => {
  it("계좌가 여러 개여도 고르는 칸 하나와 버튼 두 개만 그린다", () => {
    render(<InvestSurplusCard surplusAllocation={SURPLUS} investmentProducts={PRODUCTS} onRecordInvestment={vi.fn()} />);
    expect(screen.getAllByRole("button", { name: /저축 기록/ })).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: /포트폴리오 열기/ })).toHaveLength(1);
    expect(screen.getAllByRole("option")).toHaveLength(3);
  });

  it("목표에 연결된 계좌가 기본이고, 다른 계좌를 고르면 링크·기록·앞당김 문구가 따라 바뀐다", () => {
    const onRecord = vi.fn();
    render(
      <InvestSurplusCard
        surplusAllocation={SURPLUS}
        investmentProducts={PRODUCTS}
        onRecordInvestment={onRecord}
        topGoalGrowlioAccountId="g2"
        topGoalAcceleration={{ monthsSaved: 3, newMonthsRemaining: 9 }}
      />,
    );
    const select = screen.getByLabelText("넣을 계좌") as HTMLSelectElement;
    expect(select.value).toBe("2");
    expect(screen.getAllByRole("option")[0]).toHaveTextContent("KIS일반 · 목표 연결");
    expect(screen.getByText(/3개월 앞당길 수 있어요/)).toBeInTheDocument();

    fireEvent.change(select, { target: { value: "3" } });
    expect(screen.queryByText(/앞당길 수 있어요/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /포트폴리오 열기/ })).toHaveAttribute(
      "href",
      "https://growlio.test/portfolio?account=g3",
    );
    fireEvent.click(screen.getByRole("button", { name: /저축 기록/ }));
    expect(onRecord).toHaveBeenCalledWith(expect.objectContaining({ id: 3 }), "3863354");
  });

  it("계좌가 하나면 고르는 칸 없이 이름만 보인다", () => {
    render(<InvestSurplusCard surplusAllocation={SURPLUS} investmentProducts={[PRODUCTS[0]]} onRecordInvestment={vi.fn()} />);
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.getByText("ISA계좌")).toBeInTheDocument();
  });

  it("투자 가능분이 없고 비상금만 부족하면 경고만 그린다", () => {
    render(
      <InvestSurplusCard
        surplusAllocation={{ emergency_fund_portion: "2240016", investable_portion: "0" }}
        investmentProducts={PRODUCTS}
        onRecordInvestment={vi.fn()}
      />,
    );
    expect(screen.getByText(/비상금이 목표치보다 부족해요/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /저축 기록/ })).not.toBeInTheDocument();
  });
});
