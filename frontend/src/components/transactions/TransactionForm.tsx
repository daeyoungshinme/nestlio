import { useId, useState } from "react";
import type { FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Gift, MessageCircleQuestion } from "lucide-react";
import { fetchCategorySuggestion, fetchMemoSuggestions } from "@/api/transactions";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import CategoryChipPicker from "@/components/common/CategoryChipPicker";
import FormInput from "@/components/common/FormInput";
import SegmentedControl from "@/components/common/SegmentedControl";
import TagInput from "@/components/common/TagInput";
import AllowanceLeftLine from "@/components/transactions/AllowanceLeftLine";
import AmountCalculator from "@/components/transactions/AmountCalculator";
import CategoryBudgetLine from "@/components/transactions/CategoryBudgetLine";
import ForeignAmountFields from "@/components/transactions/ForeignAmountFields";
import TransactionQuickPicks from "@/components/transactions/TransactionQuickPicks";
import {
  AccountSelect,
  CategorySuggestionChip,
  LoanSelect,
  MemoSuggestionChips,
  OwnerSegment,
  PaymentSelect,
  ProjectItemSelect,
  SavingsProductSelect,
  TransactionTypeToggle,
} from "@/components/transactions/TransactionFormFields";
import { useTransactionForm, type TransactionFormValues } from "@/components/transactions/useTransactionForm";
import { LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { PAYMENT_METHOD_LABEL } from "@/constants/transactions";
import { countsAsAllowance } from "@/utils/categoryBudget";
import { currentDateIso, shiftDateIso } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import { formatForeign } from "@/utils/foreignCurrency";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { useExpenseProjects, useTags } from "@/hooks/useReferenceData";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import type {
  AccountWithBalanceOut,
  CardOut,
  CategoryOut,
  SavingsProductOut,
  TransactionCreateIn,
  TransactionProjectItemOut,
  UserOut,
} from "@/types";

export type { TransactionFormValues } from "@/components/transactions/useTransactionForm";

function quickDateOptions() {
  const today = currentDateIso();
  return [
    { value: today, label: "오늘" },
    { value: shiftDateIso(today, -1), label: "어제" },
    { value: shiftDateIso(today, -2), label: "그제" },
  ];
}

interface Props {
  categories: CategoryOut[];
  accounts: AccountWithBalanceOut[];
  savingsProducts: SavingsProductOut[];
  users: UserOut[];
  /** 신규 등록 시 "소유자" 기본값으로 프리필할 로그인 사용자 id. */
  currentUserId?: string;
  initialValues?: Partial<TransactionFormValues>;
  submitLabel: string;
  submitting?: boolean;
  /** Promise를 돌려주면(mutateAsync) 저장 성공 뒤에만 새 지출의 마지막 결제를 기억한다. */
  onSubmit: (payload: TransactionCreateIn) => unknown;
  /** 새 거래인지 — 메모 카테고리 제안·마지막 결제 기억·비활성 계좌 검사·"자주 쓰는 항목"이 새 거래에서만 동작한다. */
  isNew: boolean;
  /** "자주 쓰는 항목" 칩을 보일지(기본 isNew) — 계획 항목에서 연 폼처럼 이미 채워 둔 새 거래는 끈다. */
  showQuickPicks?: boolean;
  /** 수정 폼에서만 — 목록 행에 삭제 버튼을 두지 않고 여기로 모았다(확인 모달은 부모가 띄운다). */
  onDelete?: () => void;
  /** 수정 중인 거래에 환불을 더 기록할 수 있을 때만 — "환불 기록" 버튼. */
  onRefund?: () => void;
  /** 수정 중인 지출을 카테고리별로 나눌 수 있을 때만 — "나누기" 버튼. */
  onSplit?: () => void;
  /** 수정 중인 내역과 같은 내용으로 새 내역 폼을 연다 — "다시 적기" 버튼(환불이 아닐 때만). */
  onRepeat?: () => void;
  /** 두 사람인 가구의 수정 폼에서만 — 이 내역을 배우자에게 묻거나 물어본 내용을 보는 버튼. */
  onAsk?: { label: string; onClick: () => void };
  /** 경조사비 지출이면 "경조사 장부에 적기" — 수정 폼은 남긴다. */
  onGift?: () => void;
  /** 환불 거래 수정 — 유형은 바꿀 수 없고 금액은 양수로 적는다(서버가 부호를 유지). `linked`(원 거래가 남아 있음)면
   * 카테고리·쓴 사람·결제수단·지출 묶음이 원 거래를 따라가므로 그 칸을 숨긴다(지금 값을 그대로 보낸다). */
  editingRefund?: "linked" | "unlinked";
  /** 수정 중인 지출에 기록된 환불 합 — 그보다 작게 줄이거나 수입·저축으로 바꿀 수 없다고 미리 알린다. */
  refundedAmount?: string;
  /** 수정 중인 거래로 줄어든 대출 원금 — 연결이 그대로일 때 알려 준다. null이면 잔액은 두고 연결만 한 상환. */
  loanPrincipal?: string | null;
  /** 수정 중인 거래의 카드 — 비활성화된 카드여도 선택지에 남겨 그대로 저장할 수 있게. */
  editingCard?: CardOut | null;
  /** 수정 중인 거래의 지출 묶음 항목 — 보관한 묶음이어도 선택지에 남긴다. */
  editingProjectItem?: TransactionProjectItemOut | null;
}

/** 거래 입력 폼(모달·시트의 세로 배치). 상태·동작은 `useTransactionForm`, 선택 칸은 `TransactionFormFields`. */
export default function TransactionForm({
  categories,
  accounts,
  savingsProducts,
  users,
  currentUserId,
  initialValues,
  submitLabel,
  submitting,
  onSubmit,
  isNew,
  showQuickPicks = isNew,
  onDelete,
  onRefund,
  onSplit,
  onRepeat,
  onAsk,
  onGift,
  editingRefund,
  refundedAmount,
  loanPrincipal,
  editingCard,
  editingProjectItem,
}: Props) {
  const fieldId = useId();
  const followsOriginal = editingRefund === "linked";
  const form = useTransactionForm({ categories, initialValues, isNew, currentUserId, editingCard, onSubmit, accounts });
  const { values, setField, uiType, payment } = form;
  const { data: expenseProjects } = useExpenseProjects();
  const { data: tags } = useTags();

  /** 결제·계좌 접기/펼치기. 프리필로 값이 들어온 상태(수정 모드 포함)로 시작하면 숨겨져 놀라지 않도록 펼친 채로 시작한다.
   * 마지막 결제를 기억해 채운 값은 접힌 채로 두고 버튼에 요약을 보여준다. */
  const [showDetails, setShowDetails] = useState(
    () => !isNew || Boolean(initialValues?.account_id || initialValues?.card_id || initialValues?.foreign_currency),
  );
  // 외화는 지출에만 — 환불은 원 거래의 외화를 따라가지 않고, 모르는 값(옛 응답)이면 칸을 숨겨 보내지 않는다
  const showForeign = uiType === "expense" && !editingRefund && values.foreign_currency !== null;
  const foreignSummary =
    showForeign && values.foreign_currency && Number(values.foreign_amount) > 0
      ? formatForeign(values.foreign_currency, values.foreign_amount)
      : null;
  const paymentSummary =
    [
      uiType === "expense"
        ? (payment.selectedCard?.name ?? (values.payment_method ? PAYMENT_METHOD_LABEL[values.payment_method] : null))
        : null,
      foreignSummary,
    ]
      .filter(Boolean)
      .join(" · ") || null;

  // 메모를 먼저 썼는데 카테고리가 비었으면 메모로 카테고리를 제안한다(새 거래만, 저축은 카테고리가 정해져 있다).
  const memo = useDebouncedValue(values.description.trim(), 400);
  const suggestionType = values.type;
  const suggestionQuery = useQuery({
    queryKey: QUERY_KEYS.categorySuggestion(suggestionType, memo),
    queryFn: () => fetchCategorySuggestion({ type: suggestionType, memo }),
    enabled: isNew && uiType !== "savings" && !values.category_id && memo.length >= 2,
    staleTime: 60_000,
  });

  // 메모를 적는 중이면 예전 메모를 칩으로 권한다(새 거래만 — 고르거나 프리필한 메모에는 띄우지 않는다).
  const [memoTyped, setMemoTyped] = useState(false);
  const memoPrefix = useDebouncedValue(values.description.trim(), 250);
  const memoSuggestionsQuery = useQuery({
    queryKey: QUERY_KEYS.memoSuggestions(suggestionType, memoPrefix),
    queryFn: () => fetchMemoSuggestions({ type: suggestionType, q: memoPrefix }),
    enabled: isNew && uiType !== "savings" && memoTyped && memoPrefix.length >= 1,
    staleTime: 60_000,
    placeholderData: (previous) => previous,
  });
  const showMemoSuggestions = isNew && uiType !== "savings" && memoTyped && values.description.trim().length >= 1;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    form.handleSubmit();
  };

  const paymentSelect = (id: string, selectClassName: string) => (
    <PaymentSelect
      id={id}
      selectClassName={selectClassName}
      value={payment.value}
      cardOptions={payment.cardOptions}
      methodOptions={payment.methodOptions}
      cardsError={payment.cardsError}
      onChange={payment.change}
    />
  );
  const accountSelect = (id: string, selectClassName: string) => (
    <AccountSelect
      id={id}
      selectClassName={selectClassName}
      value={values.account_id}
      accounts={accounts}
      lockedByCard={Boolean(payment.selectedCard)}
      onChange={(accountId) => setField("account_id", accountId)}
    />
  );

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3 max-w-sm">
      {editingRefund ? (
        <p className="text-sm text-gray-600 dark:text-gray-300">
          돌려받은 돈이에요. 이 날짜가 있는 달의 지출에서 빠져요.
          {followsOriginal && " 카테고리·쓴 사람·결제수단·지출 묶음·태그는 원래 지출을 따라가요."}
        </p>
      ) : (
        <TransactionTypeToggle
          value={uiType}
          onChange={form.switchType}
          showSavings={Boolean(form.savingsCategory)}
          className="w-full"
        />
      )}

      {isNew && showQuickPicks && (
        <TransactionQuickPicks
          uiType={uiType}
          transactionDate={values.transaction_date}
          users={users}
          submitting={submitting}
          onQuickAdd={form.quickAdd}
          onApplyPlanItem={form.applyPlanItem}
        />
      )}

      <AmountInput
        label={editingRefund ? "환불 금액" : "금액"}
        value={values.amount}
        onChange={(amount) => setField("amount", amount)}
        required
        className="w-full"
        inputSize="md"
      />
      <AmountCalculator amount={values.amount} onChange={(amount) => setField("amount", amount)} />
      {refundedAmount && (
        <p className="-mt-2 text-xs text-gray-500 dark:text-gray-400">
          환불 {formatKrw(refundedAmount)}이 기록돼 있어 그보다 작게 줄이거나 수입·저축으로 바꿀 수 없어요.
        </p>
      )}

      {uiType !== "savings" && !followsOriginal && (
        <CategoryChipPicker
          categories={form.kindCategories}
          value={values.category_id}
          onChange={(category_id) => setField("category_id", category_id)}
          recentCategoryIds={form.recentCategoryIds}
          showRequiredError={form.showCategoryError}
        />
      )}
      {isNew && uiType === "expense" && values.category_id && (
        <CategoryBudgetLine
          categoryId={values.category_id}
          category={categories.find((c) => String(c.id) === values.category_id)}
          transactionDate={values.transaction_date}
          amount={values.amount}
        />
      )}
      <FormInput
        label="날짜"
        type="date"
        value={values.transaction_date}
        onChange={(e) => setField("transaction_date", e.target.value)}
        required
        className="w-full"
      />
      {/* 휴대폰 날짜 입력기는 하루 늦게 적을 때 손이 많이 간다 — 다른 날이면 아무 칩도 눌리지 않은 채로 둔다 */}
      <SegmentedControl
        ariaLabel="빠른 날짜"
        options={quickDateOptions()}
        value={values.transaction_date}
        onChange={(date) => setField("transaction_date", date)}
        size="sm"
        className="-mt-1 self-start"
      />

      <FormInput
        label="메모"
        type="text"
        value={values.description}
        maxLength={255}
        onChange={(e) => {
          setField("description", e.target.value);
          setMemoTyped(true);
        }}
        className="w-full"
      />
      {showMemoSuggestions && (
        <MemoSuggestionChips
          suggestions={memoSuggestionsQuery.data}
          categories={form.kindCategories}
          onPick={(s) => {
            setField("description", s.description);
            if (!values.category_id && form.kindCategories.some((c) => c.id === s.category_id)) {
              setField("category_id", String(s.category_id));
            }
            setMemoTyped(false);
          }}
        />
      )}
      {uiType !== "savings" && !values.category_id && (
        <CategorySuggestionChip
          suggestion={suggestionQuery.data}
          categories={form.kindCategories}
          onPick={(categoryId) => setField("category_id", categoryId)}
        />
      )}

      {users.length > 1 && !followsOriginal && (
        <OwnerSegment
          users={users}
          currentUserId={currentUserId}
          value={values.owner_user_id}
          onChange={form.changeOwner}
        />
      )}
      {isNew &&
        uiType === "expense" &&
        values.owner_user_id &&
        countsAsAllowance(categories.find((c) => String(c.id) === values.category_id)) && (
          <AllowanceLeftLine
            ownerId={values.owner_user_id}
            currentUserId={currentUserId}
            transactionDate={values.transaction_date}
            amount={values.amount}
          />
        )}

      {uiType === "expense" && !followsOriginal && (
        <ProjectItemSelect
          id={`${fieldId}-5`}
          value={values.expense_project_item_id}
          projects={expenseProjects}
          editingItem={editingProjectItem}
          onChange={(itemId) => setField("expense_project_item_id", itemId)}
        />
      )}

      {uiType === "expense" && !editingRefund && (
        <LoanSelect
          id={`${fieldId}-6`}
          value={values.loan_id}
          initialValue={initialValues?.loan_id}
          loans={form.loans}
          linkOnly={loanPrincipal === null}
          onChange={(loanId) => setField("loan_id", loanId)}
        />
      )}
      {loanPrincipal && values.loan_id === initialValues?.loan_id && (
        <p className="-mt-2 text-xs text-gray-500 dark:text-gray-400">
          이 거래로 대출 원금 {formatKrw(loanPrincipal)}이 줄었어요.
        </p>
      )}

      {/* 연결된 환불은 원 거래의 태그를 따라간다(서버가 다른 값이면 409) — 숨기고 지금 값을 그대로 보낸다. 모르는 값(null)이면 숨긴다. */}
      {!followsOriginal && values.tags !== null && (
        <TagInput
          value={values.tags}
          onChange={(names) => setField("tags", names)}
          suggestions={tags?.map((t) => t.name)}
        />
      )}

      <div className="w-full" hidden={followsOriginal}>
        <button
          type="button"
          onClick={() => setShowDetails((s) => !s)}
          aria-expanded={showDetails}
          className={`flex items-center gap-1 ${LABEL_SM} font-medium ${TOUCH_TARGET_MIN_HEIGHT}`}
        >
          {uiType === "expense" ? "상세 입력 (결제 · 계좌 · 외화)" : "상세 입력 (계좌)"}
          {!showDetails && paymentSummary && (
            <span className="font-normal text-gray-500 dark:text-gray-400">— {paymentSummary}</span>
          )}
          {showDetails ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
        </button>
        {showDetails && (
          <div className="grid gap-3 mt-1 grid-cols-2">
            {uiType === "expense" && paymentSelect(`${fieldId}-1`, "w-full")}
            {accountSelect(`${fieldId}-0`, "w-full")}
            {showForeign && (
              <ForeignAmountFields
                currency={values.foreign_currency ?? ""}
                amount={values.foreign_amount}
                rate={values.foreign_rate}
                wonAmount={values.amount}
                onToggle={form.foreign.toggle}
                onChange={form.foreign.change}
              />
            )}
          </div>
        )}
      </div>

      {uiType === "savings" && (
        <SavingsProductSelect
          id={`${fieldId}-4`}
          selectClassName="w-full"
          value={values.savings_product_id}
          savingsProducts={savingsProducts}
          onChange={(productId) => setField("savings_product_id", productId)}
        />
      )}

      {(onRefund || onSplit || onRepeat) && (
        <div className="flex gap-2">
          {onRefund && (
            <Button
              type="button"
              variant="secondary"
              onClick={onRefund}
              disabled={submitting}
              className="flex-1 justify-center"
            >
              환불 기록
            </Button>
          )}
          {onSplit && (
            <Button
              type="button"
              variant="secondary"
              onClick={onSplit}
              disabled={submitting}
              className="flex-1 justify-center"
            >
              나누기
            </Button>
          )}
          {onRepeat && (
            <Button
              type="button"
              variant="secondary"
              onClick={onRepeat}
              disabled={submitting}
              className="flex-1 justify-center"
            >
              다시 적기
            </Button>
          )}
        </div>
      )}

      {onAsk && (
        <Button
          type="button"
          variant="secondary"
          onClick={onAsk.onClick}
          disabled={submitting}
          icon={<MessageCircleQuestion size={16} aria-hidden="true" />}
          className="w-full justify-center"
        >
          {onAsk.label}
        </Button>
      )}

      {onGift && (
        <Button
          type="button"
          variant="secondary"
          onClick={onGift}
          disabled={submitting}
          icon={<Gift size={16} aria-hidden="true" />}
          className="w-full justify-center"
        >
          경조사 장부에 적기
        </Button>
      )}

      {/* 모바일 키보드가 열리면 폼이 시트 높이를 넘겨 맨 아래 버튼이 화면 밖으로 밀린다. */}
      {/* 시트의 스크롤 영역 바닥에 붙여 두어 키보드를 닫거나 스크롤하지 않고도 바로 누를 수 있게 한다. */}
      <div className="sticky bottom-0 w-full -mb-3 pt-3 pb-3 bg-white dark:bg-gray-900 flex gap-2">
        {onDelete && (
          <Button type="button" variant="danger" onClick={onDelete} disabled={submitting}>
            삭제
          </Button>
        )}
        <Button type="submit" loading={submitting} className="flex-1 justify-center">
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
