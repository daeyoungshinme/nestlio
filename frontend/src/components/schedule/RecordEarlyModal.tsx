import { useState } from "react";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import type { RecurringOut } from "@/types";
import { currentDateIso } from "@/utils/date";
import { formatDate, toAmountInputValue } from "@/utils/format";
import { nextPostDate } from "@/utils/recurringSchedule";

/** 예정일 전에 이미 낸(들어온) 반복 내역을 실제 날짜·금액으로 적는다. 카테고리·통장·카드 등은 반복 내역 그대로다. */
export default function RecordEarlyModal({ recurring, onClose }: { recurring: RecurringOut; onClose: () => void }) {
  const today = currentDateIso();
  const [amount, setAmount] = useState(toAmountInputValue(recurring.amount));
  const [date, setDate] = useState(today);
  const { recordMutation } = useRecurringMutations({ onRecordSuccess: onClose });
  const invalid = !(Number(amount) > 0) || date === "" || date > today;
  return (
    <Modal onClose={onClose} title={`${recurring.name} 미리 적기`}>
      <form
        className="space-y-3 overflow-y-auto p-6"
        onSubmit={(e) => {
          e.preventDefault();
          recordMutation.mutate({
            id: recurring.id,
            payload: { due_date: recurring.next_due_date, amount, transaction_date: date },
            postDate: nextPostDate(recurring),
          });
        }}
      >
        <p className="text-sm text-gray-600 dark:text-gray-300">
          지금 가계부에 적고, 예정일({formatDate(nextPostDate(recurring))})에는 또 적지 않아요. 다음 회차부터는 그대로
          자동으로 적혀요.
        </p>
        <AmountInput
          label="실제 금액"
          value={amount}
          onChange={setAmount}
          hint={
            recurring.amount_varies
              ? `매번 금액이 다른 내역이라 예상 금액이 채워져 있어요. 실제로 ${recurring.type === "income" ? "받은" : "낸"} 금액으로 고쳐 주세요.`
              : undefined
          }
          required
          className="w-full"
          inputSize="md"
        />
        <FormInput
          label={recurring.type === "income" ? "들어온 날짜" : "낸 날짜"}
          type="date"
          value={date}
          max={today}
          onChange={(e) => setDate(e.target.value)}
          error={date > today ? "오늘까지만 고를 수 있어요." : undefined}
          required
          className="w-full"
        />
        <Button type="submit" loading={recordMutation.isPending} disabled={invalid} className="w-full justify-center">
          적기
        </Button>
      </form>
    </Modal>
  );
}
