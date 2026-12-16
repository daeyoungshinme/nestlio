import { describe, expect, it } from "vitest";
import { calcAmount } from "@/utils/amountCalc";

describe("calcAmount", () => {
  it.each([
    ["12000", "add", "3500", "15500"],
    ["12000", "subtract", "3500", "8500"],
    ["48000", "divide", "3", "16000"],
    ["10000", "divide", "3", "3333"],
    ["20000", "divide", "3", "6667"],
    ["12000", "add", "", "12000"],
    ["12000", "divide", "0", "12000"],
    ["12000", "subtract", "12000", ""],
    ["12000", "subtract", "15000", ""],
  ] as const)("%s %s %s → %s", (base, op, operand, expected) => {
    expect(calcAmount(base, op, operand)).toBe(expected);
  });
});
