import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import AmountInput from "@/components/common/AmountInput";
import AmountCalculator from "@/components/transactions/AmountCalculator";

function Harness({ initial = "" }: { initial?: string }) {
  const [amount, setAmount] = useState(initial);
  return (
    <>
      <AmountInput label="금액" value={amount} onChange={setAmount} />
      <AmountCalculator amount={amount} onChange={setAmount} />
    </>
  );
}

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: RegExp | string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("AmountCalculator", () => {
  it("appears once there is an amount", () => {
    render(<Harness />);
    expect(screen.queryByRole("group", { name: "계산기" })).toBeNull();
    type("금액", "48000");
    expect(screen.getByRole("group", { name: "계산기" })).toBeInTheDocument();
  });

  it("puts the result straight into the amount and continues from it", () => {
    render(<Harness initial="12000" />);
    press("+ 더하기");
    expect(screen.getByLabelText(/더할 돈/)).toHaveFocus();
    type(/더할 돈/, "3000");
    expect(screen.getByLabelText("금액")).toHaveValue("15,000");

    press("+ 더하기");
    type(/더할 돈/, "5000");
    expect(screen.getByLabelText("금액")).toHaveValue("20,000");

    press("÷ 나눠 내기");
    type(/사람 수/, "2");
    expect(screen.getByLabelText("금액")).toHaveValue("10,000");

    // 지우면 나누기 전 금액으로 돌아온다
    type(/사람 수/, "");
    expect(screen.getByLabelText("금액")).toHaveValue("20,000");
    press("÷ 나눠 내기");
    expect(screen.queryByLabelText(/사람 수/)).toBeNull();
  });

  it("empties the amount when too much is taken off, and recovers the base on the next press", () => {
    render(<Harness initial="5000" />);
    press("− 빼기");
    type(/뺄 돈/, "6000");
    expect(screen.getByLabelText("금액")).toHaveValue("");
    expect(screen.getByRole("alert")).toHaveTextContent("원래 금액보다 작아야");

    press("+ 더하기");
    expect(screen.getByLabelText("금액")).toHaveValue("5,000");
    expect(screen.getByLabelText(/더할 돈/)).toHaveValue("");
  });

  it("closes when the amount is edited directly", () => {
    render(<Harness initial="5000" />);
    press("+ 더하기");
    type(/더할 돈/, "1000");
    type("금액", "7000");
    expect(screen.queryByLabelText(/더할 돈/)).toBeNull();
    expect(screen.getByLabelText("금액")).toHaveValue("7,000");
  });
});
