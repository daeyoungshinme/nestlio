import type { PensionCreditEstimateOut } from "@/types";
import { formatKrw } from "@/utils/format";

/** 올해 안에 더 넣을 수 있는 금액 안내 — 연금저축 한도를 넘는 몫은 IRP에 넣어야 공제된다. */
export function pensionCreditAdvice(estimate: PensionCreditEstimateOut): string {
  const room = Number(estimate.room);
  if (room <= 0) return "올해 한도를 다 채웠어요.";
  const gain =
    estimate.extra_refund === null ? "한도를 다 채워요" : `약 ${formatKrw(estimate.extra_refund)}을 더 돌려받아요`;
  const pensionRoom = Number(estimate.pension_room);
  let where = "";
  if (pensionRoom <= 0) where = " 연금저축 한도는 찼으니 IRP에 넣어야 해요.";
  else if (pensionRoom < room) where = ` 연금저축에는 ${formatKrw(estimate.pension_room)}까지, 나머지는 IRP에 넣어야 해요.`;
  return `12월 31일까지 ${formatKrw(estimate.room)} 더 넣으면 ${gain}.${where}`;
}
