import type { TransactionQuestionOut, TransactionQuestionTxOut } from "@/types";
import { formatKrw } from "@/utils/format";
import { absAmount, isRefund } from "@/utils/refund";

/** 질문 하나의 최대 글자 수 — 서버 `QUESTION_MAX_LENGTH`(질문·답 모두). */
export const QUESTION_MAX_LENGTH = 200;

/** 물을 때 고를 수 있는 예시 — 누르면 입력칸을 채운다(고쳐서 보낼 수 있다). */
export const QUESTION_EXAMPLES = ["이거 뭐야?", "공통으로 할까?", "누가 쓴 거야?"] as const;

/** "7/3 마트 52,000원" — 메일·알림함 문구(`email_messages.transaction_line`)와 같은 모양. 화면에선 환불에 "환불"을 붙인다. */
export function questionTxLine(tx: TransactionQuestionTxOut): string {
  const [, m, d] = tx.transaction_date.split("-");
  const name = tx.description || tx.category_name;
  const amount = isRefund({ type: tx.type, amount: tx.amount }) ? `환불 ${formatKrw(absAmount(tx.amount))}` : formatKrw(tx.amount);
  return `${Number(m)}/${Number(d)} ${name} ${amount}`;
}

/** 해결 안 된 질문이 달린 거래 id — 가계부 목록 행의 "물어봄" 배지. */
export function openQuestionTxIds(questions: TransactionQuestionOut[] | undefined): Set<number> {
  return new Set((questions ?? []).filter((q) => q.resolved_at === null).map((q) => q.transaction_id));
}

/** 홈 "확인할 것" 줄이 셀 것 — 내가 답할 질문(배우자가 물었고 아직 답이 없음)과 답이 온 내 질문. */
export function questionCounts(
  questions: TransactionQuestionOut[] | undefined,
  meId: string | undefined,
): { toAnswer: number; answered: number } {
  let toAnswer = 0;
  let answered = 0;
  if (!meId) return { toAnswer, answered };
  for (const q of questions ?? []) {
    if (q.resolved_at !== null) continue;
    if (q.asked_by_id !== meId && q.answer === null) toAnswer += 1;
    else if (q.asked_by_id === meId && q.answer !== null) answered += 1;
  }
  return { toAnswer, answered };
}
