import { challengePeriodDays, draftFromGoal, type Draft } from "@/components/financialPlan/goalDraft";
import { monthBounds, shiftDateIso, shiftYearMonth } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import type { FinancialGoalOut } from "@/types";

/** 오래전에 끝난 달 단위 챌린지를 이번 달부터 다시 할 수 있는 마지막 날 — 그 뒤엔 다음 달부터(이미 지난 날이 많은 달로
 * 시작하지 않게). */
export const REPEAT_THIS_MONTH_UNTIL_DAY = 7;

type ChallengeLike = Pick<FinancialGoalOut, "kind" | "status" | "target_date">;

/** "다시 하기"를 보일 챌린지 — 성공으로 저장됐거나 종료일이 지났다(기간 지남·넘었어요 포함). 진행 중엔 없다. */
export function canRepeatChallenge(goal: ChallengeLike, today: string): boolean {
  if (goal.kind !== "challenge") return false;
  return goal.status === "succeeded" || (goal.target_date !== null && goal.target_date < today);
}

/** 시작일이 1일이고 종료일이 어떤 달의 말일이면 그 개월 수, 아니면 null. */
function wholeMonths(start: string, end: string): number | null {
  const startYm = start.slice(0, 7);
  const endYm = end.slice(0, 7);
  if (start !== `${startYm}-01` || end !== monthBounds(endYm).date_to || endYm < startYm) return null;
  const [sy, sm] = startYm.split("-").map(Number);
  const [ey, em] = endYm.split("-").map(Number);
  return (ey - sy) * 12 + (em - sm) + 1;
}

/** 다시 할 기간 — 지난 기간이 1일 ~ 말일(N개월)이면 지난 종료일 다음 달 1일부터 N개월. 그 시작이 이번 달이거나 그보다
 * 앞이면 이번 달 1일부터(오늘이 8일 이후면 다음 달 1일부터). 달 단위가 아니면 오늘부터 같은 일수. */
export function repeatPeriod(start: string, end: string, today: string): { start_date: string; target_date: string } {
  const months = wholeMonths(start, end);
  if (months !== null) {
    const thisYm = today.slice(0, 7);
    let startYm = shiftYearMonth(end.slice(0, 7), 1);
    if (startYm <= thisYm) {
      startYm = Number(today.slice(8, 10)) <= REPEAT_THIS_MONTH_UNTIL_DAY ? thisYm : shiftYearMonth(thisYm, 1);
    }
    return { start_date: `${startYm}-01`, target_date: monthBounds(shiftYearMonth(startYm, months - 1)).date_to };
  }
  const days = challengePeriodDays(start, end) ?? 1;
  return { start_date: today, target_date: shiftDateIso(today, days - 1) };
}

/** 끝난 챌린지로 새 챌린지 초안 — 이름·종류·목표(금액·날 수·상한)·설명·묶은 카테고리를 가져오고 새 기간을 넣는다.
 * 진행 금액은 0, 자금원·월별 목표는 비운다. 상한 챌린지는 지금 쓰는 카테고리(`activeCategoryIds`)만 남긴다 — 새로 묶는
 * 것은 활성 카테고리만 받는다(서버 400). */
export function repeatDraft(
  goal: FinancialGoalOut,
  today: string,
  activeCategoryIds: ReadonlySet<string>,
): { draft: Draft; droppedCategories: number } {
  const base = draftFromGoal(goal);
  const period =
    goal.start_date && goal.target_date
      ? repeatPeriod(goal.start_date, goal.target_date, today)
      : { start_date: today, target_date: base.target_date };
  const isCap = goal.challenge_metric === "category_cap";
  const categoryIds = isCap ? base.category_ids.filter((id) => activeCategoryIds.has(id)) : base.category_ids;
  const periodDays = challengePeriodDays(period.start_date, period.target_date);
  const targetDays =
    goal.challenge_metric === "no_spend_days" && periodDays !== null && Number(base.target_days) > periodDays
      ? String(periodDays)
      : base.target_days;
  return {
    draft: {
      ...base,
      ...period,
      current_amount: "0",
      savings_product_ids: [],
      account_ids: [],
      loan_ids: [],
      monthly_targets: [],
      category_ids: categoryIds,
      target_days: targetDays,
    },
    droppedCategories: base.category_ids.length - categoryIds.length,
  };
}

/** 다시 하기 폼 위의 지난번 결과 한 줄. */
export function repeatResultLine(
  goal: Pick<
    FinancialGoalOut,
    "challenge_metric" | "current_amount" | "required_amount" | "current_days" | "target_days" | "effective_status"
  >,
): string {
  const done = goal.effective_status === "succeeded";
  if (goal.challenge_metric === "category_cap") {
    const kept = goal.effective_status !== "exceeded";
    return `지난번 쓴 돈 ${formatKrw(goal.current_amount)} / 상한 ${formatKrw(goal.required_amount)} · ${kept ? "지켰어요" : "넘었어요"}`;
  }
  const outcome = done ? "성공했어요" : "못 채웠어요";
  if (goal.challenge_metric === "no_spend_days") {
    return `지난번 무지출 ${goal.current_days ?? 0}일 / ${goal.target_days ?? 0}일 · ${outcome}`;
  }
  return `지난번 ${formatKrw(goal.current_amount)} / ${formatKrw(goal.required_amount)} · ${outcome}`;
}
