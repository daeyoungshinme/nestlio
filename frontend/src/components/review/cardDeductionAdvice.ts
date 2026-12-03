import type { CardDeductionEstimateOut } from "@/types";
import { formatKrw } from "@/utils/format";

/** 다음에 쓸 결제수단 안내 — 문턱(총급여 25%)은 신용카드 사용분부터 채워지므로, 신용카드 누계가 문턱보다 작은 동안은
 * 신용카드로 써도 공제액이 줄지 않는다(백엔드 `card_deduction_service.estimate`). */
export function cardDeductionAdvice(estimate: CardDeductionEstimateOut): string {
  if (estimate.next_method === "any") return "기본 한도를 다 채웠어요. 이제 혜택이 큰 카드를 쓰면 돼요.";
  if (estimate.next_method === "debit") return "신용카드로 문턱을 채웠어요. 이제 체크카드가 공제에 유리해요.";
  return `신용카드로 ${formatKrw(estimate.credit_room)}까지는 더 써도 체크카드와 공제액이 같아요.`;
}

/** 처음 보여줄 귀속연도 — 1~2월은 지난해분을 정산하는 때다. */
export function defaultDeductionYear(yearMonth: string): number {
  const [year, month] = yearMonth.split("-").map(Number);
  return month <= 2 ? year - 1 : year;
}

/** 연말정산을 준비하거나(11~12월) 하는(1~2월) 때 — 홈 안내 줄을 이때만 보여준다. */
export function isDeductionSeason(yearMonth: string): boolean {
  return ["11", "12", "01", "02"].includes(yearMonth.slice(5, 7));
}
