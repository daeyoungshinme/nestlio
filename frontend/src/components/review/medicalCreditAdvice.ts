import type { MedicalCreditPersonOut } from "@/types";
import { formatKrw } from "@/utils/format";

/** 남은 병원비를 누구 카드로 낼지 — 문턱(총급여 3%)을 넘은 사람이 내야 낸 돈의 일부를 돌려받는다. 총급여를 아는 사람만
 * 견주고, 아무도 모르면 null. */
export function medicalCreditAdvice(people: MedicalCreditPersonOut[]): string | null {
  const known = people.flatMap((p) => (p.estimate ? [{ name: p.display_name, left: Number(p.estimate.remaining_to_threshold) }] : []));
  if (known.length === 0) return null;
  const over = known.filter((p) => p.left <= 0);
  if (over.length > 0) {
    return `남은 병원비는 ${over.map((p) => p.name).join("이나 ")} 명의 카드로 내면 일부를 돌려받아요. 이미 문턱을 넘었어요.`;
  }
  const nearest = known.reduce((a, b) => (b.left < a.left ? b : a));
  return `문턱까지 ${nearest.name} 쪽이 가장 가까워요(${formatKrw(nearest.left)} 남음). 병원비는 한 사람 명의 카드로 모아 내야 문턱을 넘기 쉬워요.`;
}
