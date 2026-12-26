import { useHasOpenQuestion } from "@/components/transactions/transactionQuestionsContext";
import { PAYMENT_METHOD_LABEL } from "@/constants/transactions";
import { neutralBadgeClass, transactionAmountTextColor } from "@/utils/colors";
import { formatDate, formatKrw, resolveOwnerLabel } from "@/utils/format";
import { formatForeign } from "@/utils/foreignCurrency";
import { absAmount, amountSign, hasRefunds, isRefund } from "@/utils/refund";
import type { TransactionOut, UserOut } from "@/types";

interface Props {
  tx: TransactionOut;
  onEdit: (tx: TransactionOut) => void;
  showDate?: boolean;
  showUser?: boolean;
  users?: UserOut[];
  hideCategoryBadge?: boolean;
  /** 지출 묶음 상세처럼 이미 그 항목 아래에 있을 때. */
  hideProjectBadge?: boolean;
}

/** 거래 한 줄 — 행 전체가 수정 버튼이다(삭제는 수정 폼 안). 왼쪽은 메모/부가정보 2줄, 오른쪽은 금액이라
 * 금액만 세로로 훑어볼 수 있다. 수입/지출은 금액 부호·색으로 이미 구분돼 따로 배지를 두지 않고, 환불(음수 지출)만 배지와 "+"로 표시한다. */
export default function TransactionListItem({ tx, onEdit, showDate, showUser, users, hideCategoryBadge, hideProjectBadge }: Props) {
  const ownerLabel = resolveOwnerLabel(tx.owner_user_id, users);
  const refund = isRefund(tx);
  const title = tx.description || tx.category.name;
  const meta = [
    // 영속 캐시의 옛 응답엔 tags가 없을 수 있다
    tx.tags?.length ? tx.tags.map((t) => `#${t.name}`).join(" ") : null,
    // 외화로 낸 지출은 낸 금액 그대로(원화 금액은 오른쪽)
    tx.foreign_currency && tx.foreign_amount ? formatForeign(tx.foreign_currency, tx.foreign_amount) : null,
    hasRefunds(tx) ? `환불 ${formatKrw(tx.refunded_amount)}` : null,
    !hideCategoryBadge && tx.description ? tx.category.name : null,
    tx.savings_product ? `→ ${tx.savings_product.name}` : null,
    // 카드로 결제했으면 결제수단 라벨 대신 카드 이름 (영속 캐시의 예전 응답엔 card가 없을 수 있다)
    tx.card ? tx.card.name : tx.payment_method ? PAYMENT_METHOD_LABEL[tx.payment_method] : null,
    showUser ? ownerLabel : null,
    showDate ? formatDate(tx.transaction_date) : null,
  ].filter(Boolean);

  const asked = useHasOpenQuestion(tx.id);
  return (
    <button
      type="button"
      onClick={() => onEdit(tx)}
      className="card w-full flex items-center justify-between gap-3 text-left min-h-[56px] hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
    >
      <span className="min-w-0">
        <span className="flex items-center gap-1.5">
          <span className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{title}</span>
          {refund && (
            <span className={`shrink-0 px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${neutralBadgeClass()}`}>환불</span>
          )}
          {asked && (
            <span className={`shrink-0 px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${neutralBadgeClass()}`}>물어봄</span>
          )}
          {tx.amount_estimated && (
            <span className={`shrink-0 px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${neutralBadgeClass()}`}>예상 금액</span>
          )}
          {tx.expense_project_item && !hideProjectBadge && (
            <span
              title={`${tx.expense_project_item.project_name} › ${tx.expense_project_item.name}`}
              className={`shrink-0 max-w-24 truncate px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${neutralBadgeClass()}`}
            >
              {tx.expense_project_item.name}
            </span>
          )}
        </span>
        {meta.length > 0 && (
          <span className="block mt-0.5 text-xs text-gray-500 dark:text-gray-400 truncate">{meta.join(" · ")}</span>
        )}
      </span>
      <span
        className={`shrink-0 text-base font-semibold tabular-nums whitespace-nowrap ${transactionAmountTextColor(refund ? "income" : tx.type)}`}
      >
        {amountSign(tx)}
        {formatKrw(absAmount(tx.amount))}
      </span>
    </button>
  );
}
