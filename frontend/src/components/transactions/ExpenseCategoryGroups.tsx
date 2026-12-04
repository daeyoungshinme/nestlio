import GroupedTransactionList from "@/components/transactions/GroupedTransactionList";
import { netExpenseLabel } from "@/utils/refund";
import type { CategoryAmountOut, TransactionOut, UserOut } from "@/types";

interface Props {
  groups: CategoryAmountOut[];
  transactionsByCategory: Map<number, TransactionOut[]>;
  totalExpense: string;
  onEdit: (tx: TransactionOut) => void;
  showUser?: boolean;
  users?: UserOut[];
}

export default function ExpenseCategoryGroups({
  groups,
  transactionsByCategory,
  totalExpense,
  onEdit,
  showUser,
  users,
}: Props) {
  const total = Number(totalExpense);
  // 지난달 구매분 환불만 있는 카테고리는 순액이 음수 — "환불 N원", 비중은 0%로 둔다.
  const rows = groups.map((group) => ({
    key: group.category_id,
    name: group.name,
    amountLabel: netExpenseLabel(group.amount),
    dotColor: group.color,
    pctLabel: `${total > 0 ? Math.max(Math.round((Number(group.amount) / total) * 100), 0) : 0}%`,
    transactions: transactionsByCategory.get(group.category_id) ?? [],
  }));

  return (
    <GroupedTransactionList
      groups={rows}
      onEdit={onEdit}
      emptyTitle="해당 조건의 내역이 없어요"
      showUser={showUser}
      users={users}
    />
  );
}
