import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { createRefund } from "@/api/transactions";
import { currentDateIso } from "@/utils/date";
import { formatKrw, toAmountInputValue } from "@/utils/format";
import { hasRefunds, refundableAmount } from "@/utils/refund";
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
  // 원래 지출보다 앞선 날짜는 서버가 거부한다 — 미래 날짜로 적어 둔 지출이면 그날을 기본값으로.
  const [date, setDate] = useState(() => {
    const today = currentDateIso();
    return today < original.transaction_date ? original.transaction_date : today;
  });
  const [description, setDescription] = useState(original.description ?? "");
  const mutation = useMutation({
    mutationFn: () => createRefund(original.id, { amount, transaction_date: date, description: description || null }),
    onSuccess: onCreated,
  });
  const dateTooEarly = date !== "" && date < original.transaction_date;
  const invalid = Number(amount) <= 0 || Number(amount) > remaining || dateTooEarly;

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
          {hasRefunds(original) && ` · 이미 환불 ${formatKrw(original.refunded_amount)}`}
        </p>
        <AmountInput
          label="환불 금액"
          value={amount}
          onChange={setAmount}
          error={amount !== "" && (Number(amount) <= 0 || Number(amount) > remaining) ? `1원부터 ${formatKrw(remaining)}까지 적을 수 있어요.` : undefined}
          required
          className="w-full"
          inputSize="md"
        />
        <FormInput
          label="돌려받은 날짜"
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          min={original.transaction_date}
          hint="이 날짜가 있는 달의 지출에서 빠져요."
          error={dateTooEarly ? `원래 지출 날짜(${original.transaction_date})부터 고를 수 있어요.` : undefined}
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
