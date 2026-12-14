import type { TransactionFormValues } from "@/components/transactions/useTransactionForm";
import type { CategoryOut, ExpenseProjectOut, LoanOut, SavingsProductOut } from "@/types";
import { isLoanLinkable } from "@/utils/loanLink";

interface References {
  categories: readonly CategoryOut[] | undefined;
  savingsProducts: readonly SavingsProductOut[] | undefined;
  expenseProjects: readonly ExpenseProjectOut[] | undefined;
  loans: readonly LoanOut[] | undefined;
}

/** 지난 내역을 새 내역으로 다시 적을 때의 폼 초기값 — 날짜만 `date`로 바꾸고 나머지는 그대로 채운다. 그 사이 비활성이 돼 새
 * 거래에 쓸 수 없는 카테고리·저축상품·지출 묶음·대출은 비운다(카드·계좌는 폼이 저장할 때 뺀다). 목록을 아직 못 받았으면
 * 판단하지 않는다(서버가 마지막으로 검증한다). */
export function repeatFormValues(
  values: Partial<TransactionFormValues>,
  date: string,
  { categories, savingsProducts, expenseProjects, loans }: References,
): Partial<TransactionFormValues> {
  const keep = (id: string | undefined, usable: boolean | undefined) => (id && usable !== false ? id : "");
  return {
    ...values,
    transaction_date: date,
    category_id: keep(
      values.category_id,
      categories?.some((c) => String(c.id) === values.category_id && c.is_active),
    ),
    savings_product_id: keep(
      values.savings_product_id,
      savingsProducts?.some((p) => String(p.id) === values.savings_product_id),
    ),
    expense_project_item_id: keep(
      values.expense_project_item_id,
      expenseProjects?.some((p) => p.is_active && p.items.some((i) => String(i.id) === values.expense_project_item_id)),
    ),
    loan_id: keep(
      values.loan_id,
      loans?.some((l) => String(l.id) === values.loan_id && isLoanLinkable(l)),
    ),
    tags: values.tags ?? [],
  };
}
