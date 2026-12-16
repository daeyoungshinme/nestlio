import type { AllowanceStatusOut, BudgetRowOut, CategoryOut } from "@/types";
import { formatKrw, formatMonthOnly } from "@/utils/format";

export interface LeftMessage {
  text: string;
  over: boolean;
}

/** 한도에서 쓴 돈과 지금 적는 금액을 뺀 나머지를 말한다(금액이 비었으면 지금 남은 돈). */
function leftMessage(label: string, limit: string, used: string, amount: string): LeftMessage {
  const entering = Number(amount) || 0;
  const left = Number(limit) - Number(used) - entering;
  const over = left < 0;
  const money = formatKrw(Math.abs(left));
  if (entering > 0) return { text: over ? `적으면 ${label}을 ${money} 넘겨요` : `적으면 ${label}이 ${money} 남아요`, over };
  return { text: over ? `${label}을 이미 ${money} 넘겼어요` : `${label}이 ${money} 남았어요`, over };
}

/** 새 지출을 적을 때 고른 카테고리의 그 달 예산이 얼마 남는지 한 문장. 예산을 안 정한 카테고리면 null.
 * `amount`는 아직 저장하지 않은 금액(비었으면 지금 남은 예산을 말한다). */
export function categoryBudgetLeft(
  row: Pick<BudgetRowOut, "name" | "budget" | "actual"> | undefined,
  yearMonth: string,
  amount: string,
): LeftMessage | null {
  if (!row || Number(row.budget) <= 0) return null;
  return leftMessage(`${formatMonthOnly(yearMonth)} ${row.name} 예산`, row.budget, row.actual, amount);
}

/** 이 카테고리의 지출이 쓴 사람의 용돈에서 빠지는지 — 변동·비정기만, 저축 제외(서버 `allowance_service`와 같은 기준). */
export function countsAsAllowance(category: Pick<CategoryOut, "type" | "is_savings"> | undefined): boolean {
  return category !== undefined && !category.is_savings && category.type !== "fixed";
}

/** 새 지출을 적을 때 쓴 사람의 그 달 용돈이 얼마 남는지. 용돈을 안 정한 사람이면 null. */
export function allowanceLeft(
  row: Pick<AllowanceStatusOut, "user_id" | "display_name" | "allowance" | "spent"> | undefined,
  meId: string | undefined,
  yearMonth: string,
  amount: string,
): LeftMessage | null {
  if (!row) return null;
  const whose = row.user_id === meId ? "내" : row.display_name;
  return leftMessage(`${formatMonthOnly(yearMonth)} ${whose} 용돈`, row.allowance, row.spent, amount);
}
