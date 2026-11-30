/** API 금액(Decimal 문자열)을 합산한다 — `.reduce((sum, x) => sum + Number(x.f), 0)`가 컴포넌트마다
 * 흩어져 있던 것을 한 곳으로. 목록이 아직 없으면(undefined/null) 0. 원 단위 정수 금액이라 Number
 * 합산의 정밀도 문제는 없지만(2^53 원), 금액 연산 방식을 바꿀 때 이 함수 하나만 고치면 된다. */
export function sumAmounts<T>(
  items: readonly T[] | null | undefined,
  pick: (item: T) => string | number | null | undefined,
): number {
  if (!items) return 0;
  let total = 0;
  for (const item of items) {
    const n = Number(pick(item) ?? 0);
    // 비운 입력칸("")은 0, 숫자가 아닌 값도 합계를 NaN으로 망치지 않게 0으로 본다.
    if (Number.isFinite(n)) total += n;
  }
  return total;
}

/** 금액 차이(a − b) — 표시 직전 계산만. 숫자가 아니면 0으로 본다(sumAmounts와 같은 규칙). */
export function diffAmounts(a: string | number | null | undefined, b: string | number | null | undefined): number {
  const x = Number(a ?? 0);
  const y = Number(b ?? 0);
  return (Number.isFinite(x) ? x : 0) - (Number.isFinite(y) ? y : 0);
}
