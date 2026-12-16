export type AmountOp = "add" | "subtract" | "divide";

/** 금액 칸의 간단 계산 — 콤마 없는 숫자 문자열을 받아 원 단위로 반올림한 문자열을 돌려준다. 값을 아직 안 적었으면(나누기는 0명도)
 * 원래 금액 그대로이고, 원래 금액 이상을 빼면 저장되지 않게 빈 값이다. */
export function calcAmount(base: string, op: AmountOp, operand: string): string {
  const a = Number(base);
  const b = Number(operand);
  if (!operand || !b) return base;
  if (op === "add") return String(Math.round(a + b));
  if (op === "divide") return String(Math.round(a / b));
  const rest = Math.round(a - b);
  return rest > 0 ? String(rest) : "";
}
