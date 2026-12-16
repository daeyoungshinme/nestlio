import type { BudgetRowOut } from "@/types";
import { formatKrw, formatMonthOnly } from "@/utils/format";

/** 새 지출을 적을 때 고른 카테고리의 그 달 예산이 얼마 남는지 한 문장. 예산을 안 정한 카테고리면 null.
 * `amount`는 아직 저장하지 않은 금액(비었으면 지금 남은 예산을 말한다). */
export function categoryBudgetLeft(
  row: Pick<BudgetRowOut, "name" | "budget" | "actual"> | undefined,
  yearMonth: string,
  amount: string,
): { text: string; over: boolean } | null {
  if (!row || Number(row.budget) <= 0) return null;
  const label = `${formatMonthOnly(yearMonth)} ${row.name} 예산`;
  const entering = Number(amount) || 0;
  const left = Number(row.budget) - Number(row.actual) - entering;
  const over = left < 0;
  const money = formatKrw(Math.abs(left));
  if (entering > 0) return { text: over ? `적으면 ${label}을 ${money} 넘겨요` : `적으면 ${label}이 ${money} 남아요`, over };
  return { text: over ? `${label}을 이미 ${money} 넘겼어요` : `${label}이 ${money} 남았어요`, over };
}
