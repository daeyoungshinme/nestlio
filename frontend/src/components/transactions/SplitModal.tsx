import { useId, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { splitTransaction } from "@/api/transactions";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import type { CategoryOut, TransactionOut } from "@/types";
import { diffAmounts, sumAmounts } from "@/utils/amount";
import { formatKrw } from "@/utils/format";
import { hasRefunds } from "@/utils/refund";

/** 백엔드 `schemas/transaction.SplitIn.parts`의 상한. */
const MAX_PARTS = 10;

interface PartDraft {
  key: number;
  category: string;
  amount: string;
  description: string;
}

interface Props {
  original: TransactionOut;
  categories: CategoryOut[];
  onClose: () => void;
  onSplit: (rows: TransactionOut[]) => void;
}

/** 한 번에 낸 돈을 카테고리별로 나눈다 — 떼어 낼 금액만 적으면 나머지는 원래 내역에 남는다. 날짜·결제·쓴 사람·태그는 서버가
 * 원래 내역에서 가져온다. */
export default function SplitModal({ original, categories, onClose, onSplit }: Props) {
  const fieldId = useId();
  const nextKey = useRef(1);
  const [parts, setParts] = useState<PartDraft[]>([{ key: 0, category: "", amount: "", description: "" }]);
  const choices = categories.filter((c) => c.kind === "expense" && c.is_active && !c.is_savings);

  const remaining = diffAmounts(original.amount, sumAmounts(parts, (p) => p.amount));
  const overRefund = hasRefunds(original) && remaining < Number(original.refunded_amount);
  const tooMuch = remaining <= 0 || overRefund;
  const incomplete = parts.some((p) => p.category === "" || !(Number(p.amount) > 0));

  const mutation = useMutation({
    mutationFn: () =>
      splitTransaction(original.id, {
        original_amount: original.amount,
        parts: parts.map((p) => ({
          category_id: Number(p.category),
          amount: p.amount,
          description: p.description.trim() || null,
        })),
      }),
    onSuccess: onSplit,
  });

  const change = (key: number, patch: Partial<PartDraft>) =>
    setParts((prev) => prev.map((p) => (p.key === key ? { ...p, ...patch } : p)));

  return (
    <Modal onClose={onClose} title="내역 나누기">
      <form
        className="space-y-4 overflow-y-auto p-6"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <p className="text-sm text-gray-600 dark:text-gray-300">
          {original.description || original.category.name} {formatKrw(original.amount)}에서 다른 카테고리로 옮길 금액을 적어
          주세요. 날짜와 결제는 그대로예요.
        </p>
        {parts.map((part, index) => (
          <fieldset key={part.key} className="space-y-2 rounded-xl border border-gray-200 p-3 dark:border-gray-700">
            <legend className="px-1 text-xs text-gray-500 dark:text-gray-400">나눌 내역 {index + 1}</legend>
            <div>
              <label htmlFor={`${fieldId}-category-${part.key}`} className={`block mb-1 font-medium ${LABEL_SM}`}>
                카테고리
              </label>
              <select
                id={`${fieldId}-category-${part.key}`}
                className={`${INPUT_SM} w-full`}
                value={part.category}
                onChange={(e) => change(part.key, { category: e.target.value })}
                required
              >
                <option value="">골라 주세요</option>
                {choices.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            {/* id를 직접 준다 — 기본 id는 라벨에서 만들어 다른 줄·뒤에 열린 수정 폼의 같은 칸과 겹친다. */}
            <AmountInput
              id={`${fieldId}-amount-${part.key}`}
              label="금액"
              value={part.amount}
              onChange={(amount) => change(part.key, { amount })}
              required
              className="w-full"
            />
            <FormInput
              id={`${fieldId}-memo-${part.key}`}
              label="메모"
              value={part.description}
              maxLength={255}
              placeholder={original.description ?? undefined}
              onChange={(e) => change(part.key, { description: e.target.value })}
              className="w-full"
            />
            {parts.length > 1 && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                aria-label={`나눌 내역 ${index + 1} 빼기`}
                onClick={() => setParts((prev) => prev.filter((p) => p.key !== part.key))}
              >
                빼기
              </Button>
            )}
          </fieldset>
        ))}
        {parts.length < MAX_PARTS && (
          <Button
            type="button"
            variant="secondary"
            className="w-full justify-center"
            onClick={() => {
              const key = nextKey.current++;
              setParts((prev) => [...prev, { key, category: "", amount: "", description: "" }]);
            }}
          >
            줄 추가
          </Button>
        )}
        <p role="status" className="text-sm font-medium text-gray-900 dark:text-gray-50">
          {overRefund
            ? `환불 ${formatKrw(original.refunded_amount)}을 기록해서 그만큼은 원래 내역에 남겨야 해요.`
            : tooMuch
              ? `나눌 금액의 합은 ${formatKrw(original.amount)}보다 작아야 해요.`
              : `원래 내역(${original.category.name})에 ${formatKrw(remaining)}이 남아요.`}
        </p>
        <Button
          type="submit"
          loading={mutation.isPending}
          disabled={tooMuch || incomplete}
          className="w-full justify-center"
        >
          나누기
        </Button>
      </form>
    </Modal>
  );
}
