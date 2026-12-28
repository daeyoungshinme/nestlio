import { useId, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { buyWishItem } from "@/api/wishItems";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { AccountSelect, OwnerSegment, PaymentSelect } from "@/components/transactions/TransactionFormFields";
import { paymentChangeFields, paymentMethodOptions, paymentSelectValue } from "@/components/transactions/transactionPayment";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS, TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { useAccounts, useCards, useCategories, useUsers } from "@/hooks/useReferenceData";
import { useAuthStore } from "@/stores/authStore";
import { errorMessageTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { toAmountInputValue } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { PaymentMethod, WishBuyIn, WishItemOut } from "@/types";

interface Props {
  item: WishItemOut;
  onClose: () => void;
}

/** "샀어요" — 산 금액·날짜를 남기고, 기본으로 가계부에도 지출로 적는다(카테고리 필수, 메모는 물건 이름). */
export default function WishBuyModal({ item, onClose }: Props) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const meId = useAuthStore((s) => s.userId) ?? undefined;
  const { data: users = [] } = useUsers();
  const { data: expenseCategories = [] } = useCategories("expense");
  const { data: cardRows, isError: cardsError } = useCards();
  const { data: accounts = [] } = useAccounts();
  const [amount, setAmount] = useState(toAmountInputValue(item.price));
  const [boughtAt, setBoughtAt] = useState(currentDateIso());
  const [recordTransaction, setRecordTransaction] = useState(true);
  const [categoryId, setCategoryId] = useState("");
  const [owner, setOwner] = useState(meId ?? "");
  const [payment, setPayment] = useState<{ card_id: string; payment_method: PaymentMethod | ""; account_id: string }>({
    card_id: "",
    payment_method: "",
    account_id: "",
  });
  const [error, setError] = useState("");

  const categories = expenseCategories.filter((c) => c.is_active && !c.is_savings);
  const cardOptions = (cardRows ?? []).map((row) => row.card);
  const activeAccounts = accounts.filter(({ account }) => account.is_active);

  const buyMutation = useMutation({
    mutationFn: (payload: WishBuyIn) => buyWishItem(item.id, payload),
    onSuccess: (_, payload) => {
      invalidateKeys(
        queryClient,
        payload.record_transaction ? [QUERY_KEYS.wishItems, ...TRANSACTION_RELATED_KEYS] : [QUERY_KEYS.wishItems],
      );
      toast(payload.record_transaction ? "샀어요! 가계부에도 적었어요." : "샀어요!", "success");
      onClose();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!amount || Number(amount) <= 0) return setError("산 금액을 적어 주세요.");
    if (recordTransaction && !categoryId) return setError("가계부에 적을 카테고리를 골라 주세요.");
    setError("");
    buyMutation.mutate(
      recordTransaction
        ? {
            record_transaction: true,
            amount,
            bought_at: boughtAt,
            category_id: Number(categoryId),
            card_id: payment.card_id ? Number(payment.card_id) : null,
            account_id: payment.account_id ? Number(payment.account_id) : null,
            payment_method: payment.card_id ? null : payment.payment_method || null,
            owner_user_id: owner || null,
          }
        : { record_transaction: false, amount, bought_at: boughtAt },
    );
  };

  return (
    <Modal title={`${item.name} 샀어요`} onClose={onClose}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <AmountInput id={`${fieldId}-amount`} label="산 금액" value={amount} required onChange={setAmount} />
          <FormInput
            id={`${fieldId}-date`}
            label="산 날"
            type="date"
            value={boughtAt}
            max={currentDateIso()}
            required
            onChange={(e) => setBoughtAt(e.target.value)}
          />
        </div>
        <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
          <input type="checkbox" checked={recordTransaction} onChange={(e) => setRecordTransaction(e.target.checked)} />
          가계부에도 지출로 적기
        </label>
        {recordTransaction && (
          <div className="space-y-3">
            <div>
              <label htmlFor={`${fieldId}-category`} className={`block mb-1 font-medium ${LABEL_SM}`}>
                카테고리
              </label>
              <select
                id={`${fieldId}-category`}
                className={INPUT_SM}
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
              >
                <option value="">카테고리를 골라 주세요</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <OwnerSegment users={users} currentUserId={meId} value={owner} onChange={setOwner} />
            <div className="grid grid-cols-2 gap-3">
              <PaymentSelect
                id={`${fieldId}-payment`}
                selectClassName="w-full"
                value={paymentSelectValue(payment)}
                cardOptions={cardOptions}
                methodOptions={paymentMethodOptions(payment)}
                cardsError={cardsError}
                onChange={(raw) => setPayment((prev) => ({ ...prev, ...paymentChangeFields(raw, cardOptions, undefined) }))}
              />
              <AccountSelect
                id={`${fieldId}-account`}
                selectClassName="w-full"
                value={payment.account_id}
                accounts={activeAccounts}
                lockedByCard={Boolean(payment.card_id)}
                onChange={(accountId) => setPayment((prev) => ({ ...prev, account_id: accountId }))}
              />
            </div>
            <p className="text-xs text-gray-500 dark:text-gray-400">가계부 메모는 '{item.name}'으로 적혀요.</p>
          </div>
        )}
        {error && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            {error}
          </p>
        )}
        <Button type="submit" loading={buyMutation.isPending} className="w-full justify-center">
          샀어요
        </Button>
      </form>
    </Modal>
  );
}
