import type { FinancialGoalOut } from "@/types";
import type { PlanStatus, ProgressStatus } from "@/utils/colors";
import { parseDateIso } from "@/utils/date";
import { formatKrwCompact } from "@/utils/format";

/** kind="challenge"(단기 부부 챌린지)의 effective_status(active/succeeded/expired/exceeded)를 목표 카드가
 * 공유하는 ProgressStatus로 매핑한다 — 챌린지는 "월 저축 페이스"라는 개념이 없어 아래
 * computeGoalStatus의 suggested_monthly_amount 기반 판정을 쓰면 안 맞는다(적립 목표가 아니라
 * 기간제 미션이므로). */
function computeChallengeStatus(goal: FinancialGoalOut): ProgressStatus {
  if (goal.effective_status === "succeeded") return "achieved";
  if (goal.effective_status === "expired") return "expired";
  if (goal.effective_status === "exceeded") return "exceeded";
  return "on_track";
}

/** 지출 상한 챌린지인지 — 진행률이 모은 비율이 아니라 쓴 비율이다. */
export function isCapChallenge(goal: Pick<FinancialGoalOut, "kind" | "challenge_metric">): boolean {
  return goal.kind === "challenge" && goal.challenge_metric === "category_cap";
}

/** 상한 챌린지 막대 색 — 넘었으면 위험, 80% 이상 쓰면 주의(서버 알림 `CAP_WARNING_PCT`와 같은 선). */
export function capSpendStatus(goal: Pick<FinancialGoalOut, "effective_status" | "progress_pct">): PlanStatus {
  if (goal.effective_status === "exceeded") return "critical";
  return Number(goal.progress_pct) >= 80 ? "warn" : "ok";
}

/** 상한 챌린지 한 줄 — "쓴 돈 24만원 / 상한 30만원 · 남은 여유 6만원", 넘었으면 "… · 2만원 넘음". */
export function capSpendSummary(
  goal: Pick<FinancialGoalOut, "current_amount" | "required_amount" | "remaining_amount" | "effective_status">,
): string {
  const spent = Number(goal.current_amount);
  const cap = Number(goal.required_amount);
  const head = `쓴 돈 ${formatKrwCompact(spent)} / 상한 ${formatKrwCompact(cap)}`;
  if (goal.effective_status === "exceeded") return `${head} · ${formatKrwCompact(spent - cap)} 넘음`;
  return `${head} · 남은 여유 ${formatKrwCompact(Number(goal.remaining_amount ?? Math.max(cap - spent, 0)))}`;
}

/** 오늘부터 목표일까지 남은 일수 (음수면 이미 지난 목표일). */
export function daysUntil(targetDate: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = parseDateIso(targetDate);
  return Math.round((target.getTime() - today.getTime()) / 86_400_000);
}

/** 목표일 배지 — 남았으면 "D-12", 오늘이면 "D-day", 지났으면 "D+3"("D--3"으로 보이던 문제). */
export function formatDday(targetDate: string): string {
  const days = daysUntil(targetDate);
  if (days === 0) return "D-day";
  return days > 0 ? `D-${days}` : `D+${-days}`;
}

/** 목표 하나의 진행 상태를 판정한다. 백엔드가 이미 계산해 내려주는 progress_pct/target_date/
 * suggested_monthly_amount만으로 프론트에서 계산하며 별도 백엔드 필드를 추가하지 않는다.
 * planned_monthly_amount(연동 상품의 월 계획 합 또는 목표 월 저축액)가 suggested_monthly_amount의 90% 이상이면 정상으로 본다 — 반올림
 * 오차로 아주 살짝 못 미칠 때마다 "지연"으로 뒤집히는 것을 막기 위한 슬랙. */
export function computeGoalStatus(goal: FinancialGoalOut): ProgressStatus {
  if (Number(goal.progress_pct) >= 100) return "achieved";
  if (goal.target_date !== null && daysUntil(goal.target_date) < 0) return "behind";
  if (goal.suggested_monthly_amount === null) return "neutral";
  const requiredPace = Number(goal.suggested_monthly_amount) * 0.9;
  return Number(goal.planned_monthly_amount) >= requiredPace ? "on_track" : "behind";
}

/** 목표/챌린지를 함께 다루는 목록·카드에서 kind에 맞는 상태 판정으로 분기한다. */
export function computeCardStatus(goal: FinancialGoalOut): ProgressStatus {
  if (goal.kind === "challenge") return computeChallengeStatus(goal);
  return computeGoalStatus(goal);
}

/** 활성 목록에서 걸러 "달성한 목표" 접이식으로 옮길지 판정. 챌린지는 status가 succeeded인지로
 * 판정한다(기간 종료만으로는 옮기지 않음 — 만료된 챌린지도 활성 목록에 남아 눈에 띄게 유지). */
export function isGoalAchieved(goal: FinancialGoalOut): boolean {
  if (goal.kind === "challenge") return goal.effective_status === "succeeded";
  return computeGoalStatus(goal) === "achieved";
}

/** "이룬 목표" — 목표 화면의 "달성한 목표" 묶음과 상세 축하 배너가 같은 기준을 쓴다. 저장된 달성일(achieved_on)은
 * 장기 목표·챌린지만 본다: 순자산·통합 목표는 금액이 다시 내려갈 수 있는 가구 기준 목표라 한 번 닿았던 기록보다
 * 지금 진행률(isGoalAchieved)로 판정한다. 달성일이 아직 없어도(20:00 안전망 전) 진행률이 닿았으면 이룬 것이다. */
export function isGoalDone(goal: FinancialGoalOut): boolean {
  return (goal.achieved_on != null && (goal.kind === "goal" || goal.kind === "challenge")) || isGoalAchieved(goal);
}
