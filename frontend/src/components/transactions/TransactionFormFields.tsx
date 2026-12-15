import { useId } from "react";
import SegmentedControl from "@/components/common/SegmentedControl";
import type { UiType } from "@/components/transactions/TransactionQuickPicks";
import { CARD_PREFIX, METHOD_PREFIX } from "@/components/transactions/transactionPayment";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { CARD_TYPE_LABEL, PAYMENT_METHOD_LABEL } from "@/constants/transactions";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { accentOutlineClass, errorMessageTextClass } from "@/utils/colors";
import type {
  AccountWithBalanceOut,
  CardOut,
  CategoryOut,
  CategorySuggestionOut,
  ExpenseProjectOut,
  LoanOut,
  MemoSuggestionOut,
  PaymentMethod,
  SavingsProductOut,
  TransactionProjectItemOut,
  UserOut,
} from "@/types";
import { isLoanLinkable } from "@/utils/loanLink";
import { meFirst, personLabel } from "@/utils/ownerSpending";

const TYPE_TOGGLE_LABEL: Record<UiType, string> = { expense: "지출", income: "수입", savings: "저축/투자" };

/** 지출/수입(/저축·투자) 토글 — 폼의 첫 결정이라 모바일에서 폭 전체·44px 높이로 누르기 쉽게 한다. */
export function TransactionTypeToggle({
  value,
  onChange,
  showSavings,
  className,
}: {
  value: UiType;
  onChange: (next: UiType) => void;
  /** 저축 카테고리가 있을 때만 저축/투자를 고를 수 있다. */
  showSavings: boolean;
  className: string;
}) {
  const options = (showSavings ? (["expense", "income", "savings"] as const) : (["expense", "income"] as const)).map(
    (t) => ({ value: t, label: TYPE_TOGGLE_LABEL[t] }),
  );
  return (
    <SegmentedControl ariaLabel="구분" options={options} value={value} onChange={onChange} size="lg" layout="fill" className={className} />
  );
}

/** 결제 선택 — 카드(카드 종류 표시)와 카드가 아닌 결제수단을 한 목록에서 고른다. */
export function PaymentSelect({
  id,
  selectClassName,
  value,
  cardOptions,
  methodOptions,
  cardsError,
  onChange,
}: {
  id: string;
  selectClassName: string;
  value: string;
  cardOptions: CardOut[];
  methodOptions: readonly PaymentMethod[];
  cardsError: boolean;
  onChange: (raw: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>결제</label>
      <select id={id} className={`${INPUT_SM} ${selectClassName}`} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">(선택 안 함)</option>
        {cardOptions.length > 0 && (
          <optgroup label="카드">
            {cardOptions.map((card) => (
              <option key={card.id} value={`${CARD_PREFIX}${card.id}`}>
                {card.name} ({CARD_TYPE_LABEL[card.card_type]})
              </option>
            ))}
          </optgroup>
        )}
        {methodOptions.map((method) => (
          <option key={method} value={`${METHOD_PREFIX}${method}`}>
            {PAYMENT_METHOD_LABEL[method]}
          </option>
        ))}
      </select>
      {cardsError && (
        <p className={`mt-1 text-xs ${errorMessageTextClass()}`}>결제카드 목록을 불러오지 못했어요. 카드는 나중에 다시 골라 주세요.</p>
      )}
    </div>
  );
}

/** 계좌 선택 — 카드를 골랐으면 카드의 결제계좌로 잠긴다. */
export function AccountSelect({
  id,
  selectClassName,
  value,
  accounts,
  lockedByCard,
  onChange,
}: {
  id: string;
  selectClassName: string;
  value: string;
  accounts: AccountWithBalanceOut[];
  lockedByCard: boolean;
  onChange: (accountId: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>계좌</label>
      <select
        id={id}
        className={`${INPUT_SM} ${selectClassName}`}
        value={value}
        disabled={lockedByCard}
        title={lockedByCard ? "카드의 결제계좌로 연결돼요" : undefined}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{lockedByCard ? "(결제계좌 미지정)" : "(선택 안 함)"}</option>
        {accounts.map(({ account }) => (
          <option key={account.id} value={account.id}>
            {account.name}
          </option>
        ))}
      </select>
    </div>
  );
}

/** 저축/투자 거래의 저축상품(필수). */
export function SavingsProductSelect({
  id,
  selectClassName,
  value,
  savingsProducts,
  onChange,
}: {
  id: string;
  selectClassName: string;
  value: string;
  savingsProducts: SavingsProductOut[];
  onChange: (productId: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>저축상품</label>
      <select
        id={id}
        className={`${INPUT_SM} ${selectClassName}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required
      >
        <option value="">선택</option>
        {savingsProducts.map((product) => (
          <option key={product.id} value={product.id}>
            {product.name}
          </option>
        ))}
      </select>
    </div>
  );
}

/** 대출 상환 선택 — 고르면 이자를 뺀 원금만큼 그 대출 잔액이 준다. 직접 등록한 대출이 없고 이미 연결된 거래도 아니면
 * 그리지 않는다. 이자율이 없는 대출은 왜 못 고르는지 보이게 비활성 선택지로 남긴다. */
export function LoanSelect({
  id,
  value,
  initialValue,
  loans,
  linkOnly = false,
  onChange,
}: {
  id: string;
  value: string;
  /** 수정 폼을 열 때의 대출 — 그 사이 비활성이 됐거나 이자율을 지웠어도 그대로 저장할 수 있게 남긴다. */
  initialValue?: string;
  loans: LoanOut[] | undefined;
  /** 잔액은 두고 연결만 한 지난 상환인지(수정 폼) — 저장해도 잔액이 바뀌지 않는다. */
  linkOnly?: boolean;
  onChange: (loanId: string) => void;
}) {
  const options = (loans ?? []).filter((l) => l.growlio_account_id === null);
  const missingInitial = Boolean(initialValue) && !options.some((l) => String(l.id) === initialValue);
  if (options.length === 0 && !missingInitial) return null;
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>대출 상환</label>
      <select id={id} className={`${INPUT_SM} w-full`} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">해당 없음</option>
        {options.map((loan) => (
          <option key={loan.id} value={loan.id} disabled={!isLoanLinkable(loan) && String(loan.id) !== initialValue}>
            {loan.name}
            {loan.interest_rate === null && " (이자율을 먼저 입력)"}
          </option>
        ))}
        {missingInitial && <option value={initialValue}>지금 연결된 대출</option>}
      </select>
      {value && (
        <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
          {linkOnly && value === initialValue
            ? "대출 잔액은 그대로 두고 연결만 한 상환이에요."
            : "그달 이자를 뺀 원금만큼 대출 잔액이 줄어요. 잔액에 이미 반영한 상환이면 자산 › 대출의 \"지난 상환 연결\"을 쓰세요."}
        </p>
      )}
    </div>
  );
}

/** 지출 묶음(결혼 준비 등) 항목 선택 — 진행 중인 묶음이 없고 이미 묶인 거래도 아니면 그리지 않는다. 보관한 묶음에 묶인
 * 거래를 고칠 때는 지금 항목을 선택지에 남긴다(없으면 저장하면서 풀린다). */
export function ProjectItemSelect({
  id,
  label = "지출 묶음",
  value,
  projects,
  editingItem,
  onChange,
}: {
  id: string;
  label?: string;
  value: string;
  projects: ExpenseProjectOut[] | undefined;
  editingItem?: TransactionProjectItemOut | null;
  onChange: (itemId: string) => void;
}) {
  const active = (projects ?? []).filter((project) => project.is_active);
  const missing =
    editingItem && !active.some((project) => project.items.some((item) => item.id === editingItem.id)) ? editingItem : null;
  if (active.length === 0 && !missing) return null;
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>{label}</label>
      <select id={id} className={`${INPUT_SM} w-full`} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">(묶지 않음)</option>
        {missing && (
          <option value={missing.id}>
            {missing.project_name} › {missing.name}
          </option>
        )}
        {active.map((project) => (
          <optgroup key={project.id} label={project.name}>
            {project.items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
}

/** "누가 썼나" — [나 | 배우자 | 공통]. 부부별·공통 지출 집계가 이 값(owner_user_id)을 보므로 '상세 입력' 안에 숨기지
 * 않고 금액·카테고리 옆에 둔다(숨겨 두면 공통 지출도 입력한 사람 몫으로 쌓였다). 기본은 나. */
export function OwnerSegment({
  users,
  currentUserId,
  value,
  onChange,
}: {
  users: UserOut[];
  currentUserId?: string;
  value: string;
  onChange: (ownerUserId: string) => void;
}) {
  const labelId = useId();
  // 나를 맨 앞에, 그다음 배우자, 마지막에 공통("")
  const options = [
    ...meFirst(users, currentUserId).map((u) => ({ value: u.id, label: personLabel(u, currentUserId) })),
    { value: "", label: "공통" },
  ];
  return (
    <div>
      <p id={labelId} className={`block mb-1 font-medium ${LABEL_SM}`}>누가 썼나요</p>
      <SegmentedControl ariaLabelledBy={labelId} options={options} value={value} onChange={onChange} layout="fill" />
    </div>
  );
}

/** 메모로 찾은 카테고리 제안 — 누르면 고른다(자동으로 고르지 않는다: 틀린 제안을 그대로 저장하게 된다). */
/** 메모 칸 아래 예전 메모 칩 — 고르면 메모를 채우고(카테고리가 비었으면 그 카테고리도) 칩은 사라진다. */
export function MemoSuggestionChips({
  suggestions,
  categories,
  onPick,
}: {
  suggestions: MemoSuggestionOut[] | undefined;
  categories: CategoryOut[];
  onPick: (suggestion: MemoSuggestionOut) => void;
}) {
  const labelId = useId();
  if (!suggestions || suggestions.length === 0) return null;
  return (
    <div role="group" aria-labelledby={labelId} className="flex flex-wrap items-center gap-1.5 -mt-1">
      <span id={labelId} className="text-xs text-gray-500 dark:text-gray-400">
        예전 메모
      </span>
      {suggestions.map((s) => {
        const category = categories.find((c) => c.id === s.category_id);
        return (
          <button
            key={s.description}
            type="button"
            onClick={() => onPick(s)}
            className={`max-w-full inline-flex items-center gap-1 px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full text-sm ${accentOutlineClass()}`}
          >
            <span className="truncate">{s.description}</span>
            {category && <span className="shrink-0 text-xs text-gray-500 dark:text-gray-400">{category.name}</span>}
          </button>
        );
      })}
    </div>
  );
}

export function CategorySuggestionChip({
  suggestion,
  categories,
  onPick,
}: {
  suggestion: CategorySuggestionOut | null | undefined;
  categories: CategoryOut[];
  onPick: (categoryId: string) => void;
}) {
  const category = suggestion ? categories.find((c) => c.id === suggestion.category_id) : undefined;
  if (!suggestion || !category) return null;
  return (
    <button
      type="button"
      onClick={() => onPick(String(category.id))}
      className={`self-start inline-flex items-center gap-1 px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full text-sm ${accentOutlineClass()}`}
    >
      카테고리 추천: <span className="font-semibold">{category.name}</span>
      <span className="text-xs text-gray-500 dark:text-gray-400">
        ({suggestion.source === "history" ? "예전 기록" : "가맹점"})
      </span>
    </button>
  );
}
