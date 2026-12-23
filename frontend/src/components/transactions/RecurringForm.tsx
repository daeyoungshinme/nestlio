import { useId, useState } from "react";
import type { FormEvent } from "react";
import SegmentedControl from "@/components/common/SegmentedControl";
import type { SegmentedOption } from "@/components/common/SegmentedControl";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import CategoryPicker from "@/components/common/CategoryPicker";
import TagInput from "@/components/common/TagInput";
import {
  AccountSelect,
  LoanSelect,
  OwnerSegment,
  PaymentSelect,
  SavingsProductSelect,
} from "@/components/transactions/TransactionFormFields";
import {
  isStaleCard,
  paymentChangeFields,
  paymentMethodOptions,
  paymentSelectValue,
} from "@/components/transactions/transactionPayment";
import { useAccounts, useCards, useLoans, useSavingsProducts, useTags, useUsers } from "@/hooks/useReferenceData";
import { useAuthStore } from "@/stores/authStore";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { recurringSelectedChipClass } from "@/utils/colors";
import { formatDate, toAmountInputValue } from "@/utils/format";
import type {
  CategoryOut,
  HolidayRule,
  PaymentMethod,
  RecurringFrequency,
  RecurringOut,
  TransactionType,
} from "@/types";
import { HOLIDAY_RULE_LABEL, recurringScheduleLabel } from "@/utils/recurringSchedule";
import { pastOccurrences } from "@/utils/recurringOccurrences";
import { currentDateIso } from "@/utils/date";

const RECURRING_TYPE_OPTIONS: SegmentedOption<TransactionType>[] = [
  { value: "expense", label: "지출" },
  { value: "income", label: "수입" },
];

export interface RecurringFormValues {
  name: string;
  category_id: string;
  amount: string;
  /** 관리비·공과금처럼 금액이 매번 다름 — 예상 금액으로 기록하고 실제 금액을 확인받는다. */
  amount_varies: boolean;
  type: TransactionType;
  frequency: RecurringFrequency;
  days_of_month: number[];
  start_date: string;
  end_date: string;
  reminder_days_before: string;
  /** 저축 카테고리 지출일 때만 — 자동 생성 거래가 이 상품의 잔액을 올린다. */
  savings_product_id: string;
  /** 대출 상환 — 자동 생성 거래가 이 대출의 잔액을 원금만큼 줄인다. */
  loan_id: string;
  /** 자동 생성 거래에 넘기는 결제 칸 — 카드를 고르면 서버가 계좌·결제수단을 카드의 결제계좌·종류로 저장한다. */
  card_id: string;
  account_id: string;
  payment_method: PaymentMethod | "";
  /** 쓴 사람 — 비우면 공통. 부부별 집계가 이 값을 본다. */
  owner_user_id: string;
  /** 자동 생성 거래에 붙일 태그. `null`이면(태그가 없던 옛 캐시 응답으로 연 수정 폼) 칸을 숨기고 보내지 않는다 —
   * 서버가 기존 태그를 유지한다. */
  tags: string[] | null;
  /** 새 반복 내역의 시작일이 지났을 때 지난 회차도 적을지 — 기본은 오늘 이후 첫 회차부터(손으로 적은 내역과 겹치지 않게) */
  backfill: boolean;
  /** 회차가 주말·공휴일이면 — `null`이면(이 칸이 없던 옛 캐시 응답으로 연 수정 폼) 칸을 숨기고 보내지 않는다(서버가 유지). */
  holiday_rule: HolidayRule | null;
}

function isSavingsCategory(categories: CategoryOut[], categoryId: string): boolean {
  return categories.some((c) => String(c.id) === categoryId && c.is_savings);
}

/** RecurringFormValues -> API 생성/수정 페이로드. 폼을 쓰는 모든 곳(반복 내역 관리 시트,
 * 현금흐름계획의 "반복내역으로 등록" 흐름)이 이 변환을 공유해 로직이 갈라지지 않게 한다. */
export function buildRecurringPayload(values: RecurringFormValues, categories: CategoryOut[]) {
  const forSavings = values.type === "expense" && isSavingsCategory(categories, values.category_id);
  return {
    name: values.name,
    category_id: Number(values.category_id),
    amount: values.amount,
    amount_varies: values.amount_varies,
    type: values.type,
    frequency: values.frequency,
    days_of_month: values.frequency === "monthly" && values.days_of_month.length > 0 ? values.days_of_month : null,
    start_date: values.start_date,
    end_date: values.end_date || null,
    reminder_days_before: Number(values.reminder_days_before),
    savings_product_id: forSavings && values.savings_product_id ? Number(values.savings_product_id) : null,
    loan_id: values.type === "expense" && !forSavings && values.loan_id ? Number(values.loan_id) : null,
    // 결제(카드·결제수단)는 지출만 — 수입은 들어올 계좌만 고른다.
    card_id: values.type === "expense" && values.card_id ? Number(values.card_id) : null,
    payment_method: values.type === "expense" && values.payment_method ? values.payment_method : null,
    account_id: values.account_id ? Number(values.account_id) : null,
    owner_user_id: values.owner_user_id || null,
    ...(values.tags !== null && { tags: values.tags }),
    ...(values.holiday_rule !== null && { holiday_rule: values.holiday_rule }),
    // 등록할 때만 쓰는 칸 — 수정 폼은 켜지 않는다(일정을 바꿔도 지난 회차는 적지 않는다)
    ...(values.backfill && { backfill: true }),
  };
}

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

const FREQUENCY_LABEL: Record<RecurringFrequency, string> = {
  weekly: "매주",
  monthly: "매월",
  yearly: "매년",
};

const DAYS_IN_MONTH = Array.from({ length: 31 }, (_, i) => i + 1);

/** 수정 모드(RecurringOut 전체)와 프리필 전용 등록(값 일부만, 예: 현금흐름 계획 항목 연결) 양쪽에서 쓰인다 —
 * 이 컴포넌트는 아래 필드들만 읽으므로 `id`/`category`/`is_active`/`next_due_date` 등은 없어도 된다. */
type RecurringPrefill = Partial<
  Pick<
    RecurringOut,
    "name" | "category_id" | "amount" | "amount_varies" | "type" | "frequency" | "days_of_month" | "start_date" | "end_date" | "reminder_days_before" | "savings_product_id" | "loan_id"
    | "card_id" | "account_id" | "payment_method" | "owner_user_id" | "tags" | "holiday_rule"
  >
>;

interface Props {
  categories: CategoryOut[];
  initial?: RecurringPrefill;
  submitLabel: string;
  submitting?: boolean;
  onSubmit: (values: RecurringFormValues) => void;
  /** 이미 있는 반복 내역을 고치는 중 — 고친 내용이 앞으로의 회차에만 적용된다고 알린다. */
  editing?: boolean;
}

export default function RecurringForm({ categories, initial, submitLabel, submitting, onSubmit, editing }: Props) {
  const fieldId = useId();
  const [values, setValues] = useState<RecurringFormValues>({
    name: initial?.name ?? "",
    category_id: initial?.category_id != null ? String(initial.category_id) : "",
    amount: toAmountInputValue(initial?.amount),
    amount_varies: initial?.amount_varies ?? false,
    type: initial?.type ?? "expense",
    frequency: initial?.frequency ?? "monthly",
    days_of_month: initial?.days_of_month ?? [],
    start_date: initial?.start_date ?? "",
    end_date: initial?.end_date ?? "",
    reminder_days_before: String(initial?.reminder_days_before ?? 3),
    savings_product_id: initial?.savings_product_id != null ? String(initial.savings_product_id) : "",
    loan_id: initial?.loan_id != null ? String(initial.loan_id) : "",
    card_id: initial?.card_id != null ? String(initial.card_id) : "",
    account_id: initial?.account_id != null ? String(initial.account_id) : "",
    payment_method: initial?.payment_method ?? "",
    owner_user_id: initial?.owner_user_id ?? "",
    tags: initial?.tags ? initial.tags.map((t) => t.name) : editing ? null : [],
    backfill: false,
    holiday_rule: initial?.holiday_rule ?? (editing ? null : "none"),
  });
  // 새 반복 내역의 시작일이 지났으면 지난 회차를 어떻게 할지 고르게 한다
  const past = editing
    ? null
    : pastOccurrences(values.frequency, values.start_date, values.days_of_month, currentDateIso());
  const [initialPayment] = useState(() => ({ card_id: values.card_id, account_id: values.account_id }));
  const { data: cardRows, isError: cardsError } = useCards();
  const cardOptions = (cardRows ?? []).map((row) => row.card);
  const { data: accounts } = useAccounts();
  const { data: loans } = useLoans();
  const { data: users } = useUsers();
  const { data: tagRows } = useTags();
  // '나'는 로그인 정보로 바로 안다(거래 폼과 같음 — /me를 기다리지 않는다).
  const currentUserId = useAuthStore((s) => s.userId) ?? undefined;
  const selectedCard = values.card_id ? cardOptions.find((c) => String(c.id) === values.card_id) : undefined;
  const forSavings = values.type === "expense" && isSavingsCategory(categories, values.category_id);
  // 저축 카테고리를 골랐을 때만 상품 목록이 필요하다.
  const savingsProductsQuery = useSavingsProducts({ enabled: forSavings });
  const activeProducts = (savingsProductsQuery.data ?? []).filter((p) => p.is_active);

  const toggleDay = (day: number) => {
    setValues((v) => ({
      ...v,
      days_of_month: v.days_of_month.includes(day)
        ? v.days_of_month.filter((d) => d !== day)
        : [...v.days_of_month, day].sort((a, b) => a - b),
    }));
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!values.name.trim() || !values.category_id || !values.start_date) return;
    // 그 사이 비활성화·삭제된 카드는 빼고 저장한다 — 자동 생성도 그 카드 없이 만든다(카드 목록을 못 받았으면 서버에 맡긴다).
    onSubmit(isStaleCard(values.card_id, cardRows && cardOptions) ? { ...values, card_id: "" } : values);
  };

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3">
      <SegmentedControl
        ariaLabel="구분"
        options={RECURRING_TYPE_OPTIONS}
        value={values.type}
        onChange={(t) => setValues((v) => ({ ...v, type: t, category_id: "" }))}
      />
      <FormInput
        label="항목명"
        value={values.name}
        maxLength={150}
        onChange={(e) => setValues((v) => ({ ...v, name: e.target.value }))}
        required
      />
      <CategoryPicker
        categories={categories}
        kind={values.type}
        value={values.category_id}
        onChange={(categoryId) => setValues((v) => ({ ...v, category_id: categoryId }))}
        placeholder="카테고리 선택"
        className="w-full"
        required
      />
      {forSavings && (
        <SavingsProductSelect
          id={`${fieldId}-product`}
          selectClassName="w-full"
          value={values.savings_product_id}
          savingsProducts={activeProducts}
          onChange={(productId) => setValues((v) => ({ ...v, savings_product_id: productId }))}
        />
      )}
      {values.type === "expense" && !forSavings && (
        <LoanSelect
          id={`${fieldId}-loan`}
          value={values.loan_id}
          initialValue={initial?.loan_id != null ? String(initial.loan_id) : undefined}
          loans={loans}
          onChange={(loanId) => setValues((v) => ({ ...v, loan_id: loanId }))}
        />
      )}
      <AmountInput
        label={values.amount_varies ? "예상 금액" : "금액"}
        value={values.amount}
        onChange={(amount) => setValues((v) => ({ ...v, amount }))}
        required
      />
      <label className={`flex items-start gap-2 ${LABEL_SM}`}>
        <input
          type="checkbox"
          className="mt-0.5"
          checked={values.amount_varies}
          onChange={(e) => setValues((v) => ({ ...v, amount_varies: e.target.checked }))}
        />
        <span>
          금액이 매번 달라요 (관리비·공과금 등)
          <span className="block text-xs text-gray-500 dark:text-gray-400">
            예상 금액으로 먼저 기록하고, 실제 금액을 적도록 홈과 가계부에서 알려 드려요
          </span>
        </span>
      </label>
      {users && users.length > 1 && (
        <OwnerSegment
          users={users}
          currentUserId={currentUserId}
          value={values.owner_user_id}
          onChange={(ownerUserId) => setValues((v) => ({ ...v, owner_user_id: ownerUserId }))}
        />
      )}
      {values.type === "expense" && (
        <PaymentSelect
          id={`${fieldId}-payment`}
          selectClassName="w-full"
          value={paymentSelectValue(values)}
          cardOptions={cardOptions}
          methodOptions={paymentMethodOptions(values)}
          cardsError={cardsError}
          onChange={(raw) => setValues((v) => ({ ...v, ...paymentChangeFields(raw, cardOptions, initialPayment) }))}
        />
      )}
      <AccountSelect
        id={`${fieldId}-account`}
        selectClassName="w-full"
        value={values.account_id}
        accounts={accounts ?? []}
        lockedByCard={values.type === "expense" && Boolean(selectedCard)}
        onChange={(accountId) => setValues((v) => ({ ...v, account_id: accountId }))}
      />
      {values.tags !== null && (
        <TagInput
          value={values.tags}
          onChange={(names) => setValues((v) => ({ ...v, tags: names }))}
          suggestions={tagRows?.map((t) => t.name)}
        />
      )}
      <div>
        <label htmlFor={`${fieldId}-0`} className={`block mb-1 font-medium ${LABEL_SM}`}>주기</label>
        <select
          id={`${fieldId}-0`}
          className={`${INPUT_SM} w-full`}
          value={values.frequency}
          onChange={(e) => setValues((v) => ({ ...v, frequency: e.target.value as RecurringFrequency }))}
        >
          {(Object.keys(FREQUENCY_LABEL) as RecurringFrequency[]).map((f) => (
            <option key={f} value={f}>
              {FREQUENCY_LABEL[f]}
            </option>
          ))}
        </select>
      </div>
      {values.frequency === "monthly" && (
        <div>
          {/* 날짜 칩 여러 개를 묶는 제목이라 <label>(단일 컨트롤용) 대신 group 레이블로 연결한다. */}
          <p id={`${fieldId}-days`} className={`block mb-1 font-medium ${LABEL_SM}`}>
            반복 일자 {values.days_of_month.length === 0 && "(선택 안 하면 시작일 기준)"}
          </p>
          <div role="group" aria-labelledby={`${fieldId}-days`} className="grid grid-cols-7 gap-1">
            {DAYS_IN_MONTH.map((day) => (
              <button
                key={day}
                type="button"
                onClick={() => toggleDay(day)}
                className={`rounded-md text-xs font-medium transition-colors ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} ${
                  values.days_of_month.includes(day)
                    ? recurringSelectedChipClass()
                    : "bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-700"
                }`}
              >
                {day}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3">
        <FormInput
          label="시작일"
          type="date"
          value={values.start_date}
          onChange={(e) => setValues((v) => ({ ...v, start_date: e.target.value }))}
          // 매주는 시작일의 요일, 매년은 시작일의 달·날에 적힌다 — 고른 대로 미리 보여 준다
          hint={
            ISO_DATE_RE.test(values.start_date)
              ? `${recurringScheduleLabel({
                  frequency: values.frequency,
                  day_of_month: null,
                  days_of_month: values.frequency === "monthly" && values.days_of_month.length > 0 ? values.days_of_month : null,
                  next_due_date: values.start_date,
                })}에 적혀요`
              : undefined
          }
          required
        />
        <FormInput
          label="종료일 (선택)"
          type="date"
          value={values.end_date}
          onChange={(e) => setValues((v) => ({ ...v, end_date: e.target.value }))}
        />
      </div>
      {values.holiday_rule !== null && (
        <div>
          <label htmlFor={`${fieldId}-holiday`} className={`block mb-1 font-medium ${LABEL_SM}`}>
            그 날이 주말·공휴일이면
          </label>
          <select
            id={`${fieldId}-holiday`}
            className={`${INPUT_SM} w-full`}
            value={values.holiday_rule}
            onChange={(e) => setValues((v) => ({ ...v, holiday_rule: e.target.value as HolidayRule }))}
          >
            {(Object.keys(HOLIDAY_RULE_LABEL) as HolidayRule[]).map((rule) => (
              <option key={rule} value={rule}>
                {HOLIDAY_RULE_LABEL[rule]} 적기
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
            자동이체·카드값은 보통 다음 평일, 월급은 전 평일에 오가요. 통장 잔액 예고도 옮긴 날로 계산해요.
          </p>
        </div>
      )}
      {past && (
        <div className="rounded-lg bg-gray-50 dark:bg-gray-800/60 px-3 py-2.5 space-y-1">
          <label className="flex items-center gap-2 text-sm text-gray-900 dark:text-gray-50">
            <input
              type="checkbox"
              checked={values.backfill}
              onChange={(e) => setValues((v) => ({ ...v, backfill: e.target.checked }))}
            />
            지난 {past.count.toLocaleString()}회도 지금 적기
          </label>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {values.backfill
              ? `시작일부터 오늘 전까지의 ${past.count}회가 가계부에 한꺼번에 적혀요. 이미 손으로 적어 둔 달이 있으면 두 번 적혀요.`
              : `지난 회차는 적지 않고 ${formatDate(past.firstFromToday)}부터 적혀요.`}
          </p>
        </div>
      )}
      <FormInput
        label="며칠 전에 알릴까요"
        type="number"
        inputMode="numeric"
        min={0}
        max={31}
        hint="적히기 전에 알림함으로 알려요. 0이면 알리지 않아요(31일까지)."
        value={values.reminder_days_before}
        onChange={(e) => setValues((v) => ({ ...v, reminder_days_before: e.target.value }))}
      />
      {editing && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          고친 내용은 다음 회차부터 적용돼요. 이미 가계부에 기록된 내역은 바뀌지 않아요.
        </p>
      )}
      <Button type="submit" loading={submitting} className="w-full justify-center">
        {submitLabel}
      </Button>
    </form>
  );
}
