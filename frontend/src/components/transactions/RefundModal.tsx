import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { createRefund } from "@/api/transactions";
import { currentDateIso } from "@/utils/date";
import { formatKrw, toAmountInputValue } from "@/utils/format";
import { refundableAmount } from "@/utils/refund";
import type { TransactionOut } from "@/types";

interface Props {
  original: TransactionOut;
  onClose: () => void;
  onCreated: (refund: TransactionOut) => void;
}

/** 지출 하나의 환불·취소 기록 — 카테고리·계좌·카드·쓴 사람은 서버가 원래 지출에서 가져온다. 금액은 양수로 보낸다. */
export default function RefundModal({ original, onClose, onCreated }: Props) {
  const remaining = refundableAmount(original);
  const [amount, setAmount] = useState(toAmountInputValue(remaining));
  const [date, setDate] = useState(currentDateIso);
  const [description, setDescription] = useState(original.description ?? "");
  const mutation = useMutation({
    mutationFn: () => createRefund(original.id, { amount, transaction_date: date, description: description || null }),
    onSuccess: onCreated,
  });
  const invalid = Number(amount) <= 0 || Number(amount) > remaining;

  return (
    <Modal onClose={onClose} title="환불 기록">
      <form
        className="space-y-3 overflow-y-auto p-6"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <p className="text-sm text-gray-600 dark:text-gray-300">
          {original.description || original.category.name} {formatKrw(original.amount)}
          {Number(original.refunded_amount) > 0 && ` · 이미 환불 ${formatKrw(original.refunded_amount)}`}
        </p>
        <AmountInput
          label="환불 금액"
          value={amount}
          onChange={setAmount}
          error={amount !== "" && invalid ? `1원부터 ${formatKrw(remaining)}까지 적을 수 있어요.` : undefined}
          required
          className="w-full"
          inputSize="md"
        />
        <FormInput
          label="돌려받은 날짜"
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          hint="이 날짜가 있는 달의 지출에서 빠져요."
          required
          className="w-full"
        />
        <FormInput
          label="환불 메모"
          value={description}
          maxLength={255}
          onChange={(e) => setDescription(e.target.value)}
          className="w-full"
        />
        <Button type="submit" loading={mutation.isPending} disabled={invalid} className="w-full justify-center">
          환불 기록
        </Button>
      </form>
    </Modal>
  );
}
