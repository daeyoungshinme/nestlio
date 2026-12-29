import type { AllowanceStatusOut, BudgetRowOut, CategoryOut, FinancialGoalOut, WeekBudgetOut } from "@/types";
import { formatKrw, formatMonthOnly } from "@/utils/format";
import { inWeek } from "@/utils/weekBudget";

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

/** 새 지출을 적을 때 고른 카테고리가 든 진행 중 지출 상한 챌린지마다 상한이 얼마 남는지. 그 거래 날짜가 기간 밖이거나
 * 이미 넘었거나 보관한 챌린지는 뺀다. 쓴 돈은 오늘까지라 미래 날짜 거래도 그날이 오면 들어간다. */
export function capChallengeLeft(
  goals: Pick<
    FinancialGoalOut,
    "kind" | "challenge_metric" | "effective_status" | "archived_at" | "category_ids" | "start_date" | "target_date" | "name" | "required_amount" | "current_amount"
  >[],
  categoryId: string,
  transactionDate: string,
  amount: string,
): LeftMessage[] {
  return goals
    .filter(
      (g) =>
        g.kind === "challenge" &&
        g.challenge_metric === "category_cap" &&
        g.effective_status === "active" &&
        g.archived_at === null &&
        (g.category_ids ?? []).some((id) => String(id) === categoryId) &&
        (!g.start_date || transactionDate >= g.start_date) &&
        (!g.target_date || transactionDate <= g.target_date),
    )
    .map((g) => leftMessage(`챌린지 '${g.name}' 상한`, g.required_amount, g.current_amount, amount));
}

/** 새 지출을 적을 때 이번 주 생활비 몫이 얼마 남는지 — 변동 카테고리(저축 제외)이고 거래 날짜가 이번 주(이번 달 안으로
 * 자른 월~일)일 때만(서버 `week_budget_service`와 같은 기준). 아니면 null. */
export function weekBudgetLeft(
  week: Pick<WeekBudgetOut, "week_start" | "week_end" | "budget" | "spent"> | null | undefined,
  category: Pick<CategoryOut, "type" | "is_savings"> | undefined,
  transactionDate: string,
  amount: string,
): LeftMessage | null {
  if (!week || !category || category.is_savings || category.type !== "variable") return null;
  if (!inWeek(week, transactionDate)) return null;
  return leftMessage("이번 주 생활비 몫", week.budget, week.spent, amount);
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
