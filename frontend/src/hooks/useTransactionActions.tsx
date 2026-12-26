import { useState } from "react";
import type { ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Modal from "@/components/common/Modal";
import GiftFormModal from "@/components/gifts/GiftFormModal";
import RefundModal from "@/components/transactions/RefundModal";
import SplitModal from "@/components/transactions/SplitModal";
import TransactionForm from "@/components/transactions/TransactionForm";
import TransactionQuestionModal from "@/components/transactions/TransactionQuestionModal";
import type { TransactionFormValues } from "@/components/transactions/TransactionForm";
import { fetchRecurring } from "@/api/recurring";
import { deleteTransaction, updateTransaction } from "@/api/transactions";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { useConfirmDelete } from "@/hooks/useConfirmDelete";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import {
  useCreateTransaction,
  useInvalidateTransactionRelated,
  useRestoreDeletedTransaction,
} from "@/hooks/useInvalidateTransactionRelated";
import { diffAmounts } from "@/utils/amount";
import { currentDateIso } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import { canRecordGift, giftPrefillOf } from "@/utils/gifts";
import { absAmount, hasRefunds, isLinkedRefund, isRefund, refundableAmount } from "@/utils/refund";
import { impliedRate } from "@/utils/foreignCurrency";
import { recurringAmountOffer } from "@/utils/recurringAmountOffer";
import { repeatFormValues } from "@/utils/repeatTransaction";
import { canSplit } from "@/utils/split";
import { toast } from "@/utils/toast";
import type {
  AccountWithBalanceOut,
  CategoryOut,
  ExpenseProjectOut,
  LoanOut,
  SavingsProductOut,
  TransactionOut,
  TransactionQuestionOut,
  UserOut,
} from "@/types";

function formValuesOf(tx: TransactionOut): Partial<TransactionFormValues> {
  return {
    amount: absAmount(tx.amount), // 환불(음수)도 양수로 고친다
    type: tx.type,
    category_id: String(tx.category.id),
    transaction_date: tx.transaction_date,
    description: tx.description ?? "",
    payment_method: tx.payment_method ?? "",
    account_id: tx.account ? String(tx.account.id) : "",
    savings_product_id: tx.savings_product_id ? String(tx.savings_product_id) : "",
    owner_user_id: tx.owner_user_id ?? "",
    card_id: tx.card_id ? String(tx.card_id) : "",
    expense_project_item_id: tx.expense_project_item ? String(tx.expense_project_item.id) : "",
    loan_id: tx.loan_id ? String(tx.loan_id) : "",
    // 영속 캐시의 옛 응답엔 tags가 없다 — 빈 목록으로 보내면 기존 태그가 지워지므로 모름(null)으로 둔다
    tags: tx.tags ? tx.tags.map((t) => t.name) : null,
    // 옛 응답엔 외화 칸이 없다 — 모름(null)이면 폼이 보내지 않아 서버가 그대로 둔다
    foreign_currency: tx.foreign_currency === undefined ? null : (tx.foreign_currency ?? ""),
    foreign_amount: tx.foreign_amount ?? "",
    foreign_rate: tx.foreign_amount ? impliedRate(absAmount(tx.amount), tx.foreign_amount) : "",
  };
}

/** 가계부 거래의 추가/수정/삭제와 그 폼·확인 모달(`useEventActions`와 같은 모양). 폼과 삭제 확인은
 * 반환된 `modals`를 호출 화면이 그대로 렌더한다. 추가하면
 * "취소"(되돌리기) 토스트를 띄운다. */
export function useTransactionActions({
  categories,
  accounts,
  savingsProducts,
  users,
  currentUserId,
}: {
  categories: CategoryOut[] | undefined;
  accounts: AccountWithBalanceOut[] | undefined;
  savingsProducts: SavingsProductOut[] | undefined;
  users: UserOut[] | undefined;
  currentUserId: string | undefined;
}): {
  /** `projectItemId`를 주면 그 지출 묶음 항목이 골라진 폼으로 연다. */
  openCreate: (dateHint: string, projectItemId?: number) => void;
  openEdit: (tx: TransactionOut) => void;
  modals: ReactNode;
} {
  const [formTarget, setFormTarget] = useState<"new" | TransactionOut | null>(null);
  const [refundTarget, setRefundTarget] = useState<TransactionOut | null>(null);
  const [splitTarget, setSplitTarget] = useState<TransactionOut | null>(null);
  const [questionTarget, setQuestionTarget] = useState<TransactionOut | null>(null);
  const [giftTarget, setGiftTarget] = useState<TransactionOut | null>(null);
  const [createDate, setCreateDate] = useState("");
  const [createProjectItemId, setCreateProjectItemId] = useState<number | undefined>(undefined);
  /** "다시 적기"로 연 추가 폼의 초기값. */
  const [repeatValues, setRepeatValues] = useState<Partial<TransactionFormValues> | null>(null);
  const queryClient = useQueryClient();
  const invalidateAll = useInvalidateTransactionRelated();

  const { updateMutation: updateRecurringMutation } = useRecurringMutations({
    messages: { update: "다음 회차부터 바꾼 금액으로 적어요." },
  });
  /** 반복 내역이 적은 거래의 금액을 고쳤으면 다음 회차부터도 그 금액으로 적을지 묻는다 — 안 바꾸면 다음 달에 옛 금액으로
   * 또 적힌다. 보조 안내라 반복 내역을 못 받으면 그냥 넘어간다. */
  const offerRecurringAmount = async (before: TransactionOut, saved: TransactionOut) => {
    if (before.recurring_expense_id == null) return false;
    try {
      const { items } = await queryClient.fetchQuery({
        queryKey: QUERY_KEYS.recurring,
        queryFn: () => fetchRecurring({ include_inactive: true }),
      });
      const recurring = recurringAmountOffer(before, saved, items, currentDateIso());
      if (!recurring) return false;
      toast(`내역을 수정했어요. "${recurring.name}" 반복 내역은 아직 ${formatKrw(recurring.amount)}이에요.`, "info", {
        label: `다음부터 ${formatKrw(saved.amount)}`,
        onClick: () => updateRecurringMutation.mutate({ id: recurring.id, payload: { amount: absAmount(saved.amount) } }),
      });
      return true;
    } catch {
      return false;
    }
  };

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Parameters<typeof updateTransaction>[1]; before: TransactionOut }) =>
      updateTransaction(id, payload),
    onSuccess: async (saved, { before }) => {
      invalidateAll();
      setFormTarget(null);
      if (!(await offerRecurringAmount(before, saved))) toast("내역을 수정했습니다.", "success");
    },
  });

  const restore = useRestoreDeletedTransaction();
  const { openDelete, deleteNow, modal: deleteModal } = useConfirmDelete<TransactionOut>({
    remove: deleteTransaction,
    message: (tx) =>
      (hasRefunds(tx)
        ? `이 지출에 기록한 환불 ${formatKrw(tx.refunded_amount)}은 남아서 지출 합계에서 계속 빠져요(되돌리면 다시 이어져요). `
        : "") + "이 내역을 삭제할까요? 30일 안에는 설정 › 데이터 지키기에서 되돌릴 수 있어요.",
    onDeleted: (deletedId) => {
      invalidateAll();
      // 수정 폼에서 지운 거래면 그 폼을 닫는다. 추가 직후 "취소"(deleteNow)는 그 사이 새로 연 폼을 건드리지 않는다.
      setFormTarget((current) => (current !== null && current !== "new" && current.id === deletedId ? null : current));
      toast("내역을 삭제했습니다.", "success", { label: "되돌리기", onClick: () => restore.mutate(deletedId) });
    },
  });

  const createMutation = useCreateTransaction((created) => {
    setFormTarget(null);
    toast("내역을 추가했습니다.", "success", {
      label: "취소",
      onClick: () => deleteNow(created.id),
    });
  });

  const openRepeat = (tx: TransactionOut) => {
    setRepeatValues(
      repeatFormValues(formValuesOf(tx), currentDateIso(), {
        categories,
        savingsProducts,
        // 수정 폼이 이미 받아 둔 목록 — 여기서 따로 조회하지 않는다.
        expenseProjects: queryClient.getQueryData<ExpenseProjectOut[]>(QUERY_KEYS.expenseProjects),
        loans: queryClient.getQueryData<LoanOut[]>(QUERY_KEYS.loans),
      }),
    );
    setFormTarget("new");
  };

  // 물어보기는 두 사람일 때만. 열린 질문이 있는지는 가계부가 받아 둔 목록 캐시로만 본다(홈·계획에서 연 폼은 따로 묻지 않는다 —
  // 버튼을 누르면 창이 그 거래의 질문을 다시 받는다).
  const askAction = (target: TransactionOut) => {
    if ((users?.length ?? 0) < 2) return undefined;
    const open = queryClient
      .getQueryData<TransactionQuestionOut[]>(QUERY_KEYS.openTransactionQuestions)
      ?.some((q) => q.transaction_id === target.id && q.resolved_at === null);
    return { label: open ? "물어본 내용 보기" : "배우자에게 물어보기", onClick: () => setQuestionTarget(target) };
  };

  const renderForm = (target: "new" | TransactionOut, dateHint: string) => (
    <TransactionForm
      // 수정 폼에서 "다시 적기"로 넘어가면 새 폼으로 다시 만든다 — 같은 자리라 key가 없으면 수정하던 값·상태가 남는다.
      key={target === "new" ? "new" : target.id}
      categories={categories ?? []}
      accounts={accounts ?? []}
      savingsProducts={savingsProducts ?? []}
      users={users ?? []}
      currentUserId={currentUserId}
      isNew={target === "new"}
      onDelete={target === "new" ? undefined : () => openDelete(target)}
      onRefund={target !== "new" && refundableAmount(target) > 0 ? () => setRefundTarget(target) : undefined}
      onSplit={target !== "new" && canSplit(target) ? () => setSplitTarget(target) : undefined}
      onRepeat={target !== "new" && !isRefund(target) ? () => openRepeat(target) : undefined}
      onAsk={target === "new" ? undefined : askAction(target)}
      onGift={target !== "new" && canRecordGift(target) ? () => setGiftTarget(target) : undefined}
      editingRefund={target === "new" || !isRefund(target) ? undefined : isLinkedRefund(target) ? "linked" : "unlinked"}
      refundedAmount={target !== "new" && hasRefunds(target) ? target.refunded_amount : undefined}
      loanPrincipal={target === "new" || !target.loan_id ? undefined : target.loan_principal}
      submitLabel={target === "new" ? "추가" : "저장"}
      submitting={createMutation.isPending || updateMutation.isPending}
      // 묶음에서 연 폼 — "자주 쓰는 항목" 즉시 등록은 묶음을 싣지 않으므로 숨긴다. 다시 적는 폼은 이미 채워져 있다.
      showQuickPicks={target === "new" && createProjectItemId === undefined && repeatValues === null}
      initialValues={
        target === "new"
          ? (repeatValues ?? {
              transaction_date: dateHint,
              expense_project_item_id: createProjectItemId === undefined ? "" : String(createProjectItemId),
            })
          : formValuesOf(target)
      }
      editingProjectItem={target === "new" ? null : target.expense_project_item}
      editingCard={target === "new" ? null : target.card}
      onSubmit={(payload) =>
        target === "new" ? createMutation.mutateAsync(payload) : updateMutation.mutate({ id: target.id, payload, before: target })
      }
    />
  );

  const modals = (
    <>
      {formTarget && (
        <Modal
          onClose={() => setFormTarget(null)}
          title={formTarget === "new" ? (repeatValues ? "내역 다시 적기" : "내역 추가") : isRefund(formTarget) ? "환불 수정" : "내역 수정"}
        >
          <div className="p-6 overflow-y-auto">{renderForm(formTarget, createDate)}</div>
        </Modal>
      )}
      {refundTarget && (
        <RefundModal
          original={refundTarget}
          onClose={() => setRefundTarget(null)}
          onCreated={(refund) => {
            invalidateAll();
            setRefundTarget(null);
            // 수정 폼은 닫지 않는다 — 저장하지 않은 수정이 사라진다. 폼이 보는 환불 합만 늘려 안내·"환불 기록" 한도를 맞춘다.
            setFormTarget((current) =>
              current !== null && current !== "new" && current.id === refund.refund_of_id
                ? { ...current, refunded_amount: String(diffAmounts(current.refunded_amount, refund.amount)) }
                : current,
            );
            toast("환불을 기록했습니다.", "success", { label: "취소", onClick: () => deleteNow(refund.id) });
          }}
        />
      )}
      {splitTarget && (
        <SplitModal
          original={splitTarget}
          categories={categories ?? []}
          onClose={() => setSplitTarget(null)}
          onSplit={(rows) => {
            invalidateAll();
            setSplitTarget(null);
            // 원래 내역의 금액이 줄었다 — 열려 있던 수정 폼을 그대로 저장하면 옛 금액으로 되돌아간다.
            setFormTarget(null);
            toast(`내역을 ${rows.length}건으로 나눴습니다.`, "success");
          }}
        />
      )}
      {questionTarget && (
        // 수정 폼은 닫지 않는다 — 저장하지 않은 수정이 남는다(환불 기록과 같다).
        <TransactionQuestionModal
          target={{ transaction: questionTarget }}
          meId={currentUserId}
          onClose={() => setQuestionTarget(null)}
        />
      )}
      {giftTarget && (
        // 수정 폼은 닫지 않는다(묻기와 같다). 이미 다른 기록과 이은 지출이면 서버가 409로 알린다.
        <GiftFormModal prefill={giftPrefillOf(giftTarget)} onClose={() => setGiftTarget(null)} />
      )}
      {deleteModal}
    </>
  );

  return {
    openCreate: (dateHint, projectItemId) => {
      setCreateDate(dateHint);
      setCreateProjectItemId(projectItemId);
      setRepeatValues(null);
      setFormTarget("new");
    },
    openEdit: setFormTarget,
    modals,
  };
}
