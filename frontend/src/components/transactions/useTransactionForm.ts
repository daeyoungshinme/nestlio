import { useRef, useState } from "react";
import { useRecentQuickItems } from "@/components/transactions/TransactionQuickPicks";
import type { UiType } from "@/components/transactions/TransactionQuickPicks";
import { useCards, useLoans } from "@/hooks/useReferenceData";
import { currentDateIso } from "@/utils/date";
import { loadLastPayment } from "@/utils/lastPayment";
import { isLoanLinkable } from "@/utils/loanLink";
import {
  isStaleCard,
  paymentChangeFields,
  paymentMethodOptions,
  paymentSelectValue,
  rememberPaymentWhenSaved,
} from "@/components/transactions/transactionPayment";
import { toAmountInputValue } from "@/utils/format";
import { loadLastCurrency, loadLastRate, saveLastCurrency, saveLastRate, wonFromForeign } from "@/utils/foreignCurrency";
import type {
  AccountWithBalanceOut,
  CardOut,
  CashflowPlanItemOut,
  CategoryOut,
  ForeignCurrency,
  PaymentMethod,
  TransactionCreateIn,
  TransactionOut,
  TransactionType,
} from "@/types";

export interface TransactionFormValues {
  amount: string;
  type: TransactionType;
  category_id: string;
  transaction_date: string;
  description: string;
  payment_method: PaymentMethod | "";
  account_id: string;
  savings_product_id: string;
  owner_user_id: string;
  /** 결제카드 — 고르면 계좌는 카드의 결제계좌로 잠긴다(서버도 카드 기준으로 덮어쓴다). */
  card_id: string;
  /** 지출 묶음 항목 — 지출(저축 제외)에만 보낸다. */
  expense_project_item_id: string;
  /** 상환한 대출 — 지출(저축 제외)에만 보낸다. */
  loan_id: string;
  /** 태그 이름. null이면 모른다(태그가 없던 옛 응답으로 연 수정 폼) — 보내지 않아 서버가 기존 태그를 유지한다. */
  tags: string[] | null;
  /** 외화로 낸 지출의 통화 — ""면 외화가 아니고, null이면 모른다(외화 칸이 없던 옛 응답으로 연 수정 폼) — 보내지 않아
   * 서버가 그대로 둔다. 원화 `amount`가 정본이라 외화는 기록으로만 남는다. */
  foreign_currency: ForeignCurrency | "" | null;
  foreign_amount: string;
  /** 환율(1단위당 원) — 원화 금액을 채우는 데만 쓰고 보내지 않는다. 통화마다 마지막 값을 이 기기에 기억한다. */
  foreign_rate: string;
}

export { CARD_PREFIX, METHOD_PREFIX } from "@/components/transactions/transactionPayment";

function buildPayload(v: TransactionFormValues, forSavings: boolean): TransactionCreateIn {
  return {
    amount: v.amount,
    type: v.type,
    category_id: Number(v.category_id),
    transaction_date: v.transaction_date,
    description: v.description || null,
    payment_method: v.payment_method || null,
    account_id: v.account_id ? Number(v.account_id) : null,
    savings_product_id: forSavings && v.savings_product_id ? Number(v.savings_product_id) : null,
    card_id: v.card_id ? Number(v.card_id) : null,
    expense_project_item_id:
      v.type === "expense" && !forSavings && v.expense_project_item_id ? Number(v.expense_project_item_id) : null,
    loan_id: v.type === "expense" && !forSavings && v.loan_id ? Number(v.loan_id) : null,
    owner_user_id: v.owner_user_id || null,
    ...(v.tags !== null && { tags: v.tags }),
    ...(v.foreign_currency !== null && foreignPayload(v, forSavings)),
  };
}

/** 외화 두 칸은 함께 보내거나 함께 비운다(서버가 짝을 검사한다) — 지출(저축 제외)에 외화 금액까지 적었을 때만. */
function foreignPayload(v: TransactionFormValues, forSavings: boolean) {
  const filled = v.type === "expense" && !forSavings && v.foreign_currency && Number(v.foreign_amount) > 0;
  return filled
    ? { foreign_currency: v.foreign_currency as ForeignCurrency, foreign_amount: v.foreign_amount }
    : { foreign_currency: null, foreign_amount: null };
}

/** 거래 입력 폼의 상태와 동작 — 유형(지출/수입/저축·투자) 전환, 결제(카드 또는 결제수단) ↔ 계좌 연동, 자주 쓰는 항목
 * 즉시 등록, 계획 항목 프리필, 제출 검증. 화면 배치는 TransactionForm이 한다. */
export function useTransactionForm({
  categories,
  initialValues,
  isNew,
  currentUserId,
  editingCard,
  onSubmit,
  accounts,
}: {
  categories: CategoryOut[];
  initialValues?: Partial<TransactionFormValues>;
  isNew: boolean;
  currentUserId?: string;
  editingCard?: CardOut | null;
  /** 저장 요청 — Promise를 돌려주면(mutateAsync) 성공한 뒤에만 마지막 결제를 기억한다. */
  onSubmit: (payload: TransactionCreateIn) => unknown;
  /** 활성 계좌 — 기억해 둔 계좌가 그 사이 비활성화됐으면 새 거래에서 뺀다. */
  accounts?: readonly AccountWithBalanceOut[];
}) {
  const { data: cardRows, isError: cardsError } = useCards();
  const { data: loans } = useLoans();
  const activeCards = (cardRows ?? []).map((row) => row.card);
  const cardOptions =
    editingCard && !activeCards.some((c) => c.id === editingCard.id) ? [...activeCards, editingCard] : activeCards;
  const savingsCategory = categories.find((c) => c.is_savings);
  const nonSavingsCategories = categories.filter((c) => !c.is_savings);

  const initialCategory = categories.find((c) => String(c.id) === (initialValues?.category_id ?? ""));
  // 저축상품이 프리필되면(홈 "저축 기록" 등) 카테고리 없이 들어와도 저축/투자다 — 아니면 지출 + 상품 누락으로 저장된다.
  const initialIsSavings = Boolean(
    initialCategory?.is_savings || (initialValues?.savings_product_id && savingsCategory),
  );
  const [uiType, setUiType] = useState<UiType>(initialIsSavings ? "savings" : (initialValues?.type ?? "expense"));
  // 새 지출은 이 사람이 마지막에 쓴 결제·계좌로 시작한다 — 매번 '상세 입력'을 펼쳐 같은 카드를 고르지 않게.
  // 프리필로 결제·계좌가 들어온 경우(계획 항목·딥링크 등)는 그 값을 쓴다.
  const prefilledPayment = Boolean(initialValues?.card_id || initialValues?.payment_method || initialValues?.account_id);
  const [lastPayment] = useState(() => {
    const startsAsExpense = !initialIsSavings && (initialValues?.type ?? "expense") === "expense";
    // '누가 썼나'가 프리필됐으면(계획 항목 등) 그 사람 기준
    const spender = initialValues?.owner_user_id || currentUserId;
    return isNew && startsAsExpense && !prefilledPayment ? loadLastPayment(spender) : null;
  });

  const [values, setValues] = useState<TransactionFormValues>({
    amount: initialValues?.amount ? toAmountInputValue(initialValues.amount) : "",
    type: initialIsSavings ? "expense" : (initialValues?.type ?? "expense"),
    // 신규 입력은 일부러 비워 둔다 — 첫 카테고리를 미리 골라 두면 바꾸지 않고 저장해 오분류된다.
    category_id:
      initialValues?.category_id || (initialIsSavings && savingsCategory ? String(savingsCategory.id) : ""),
    transaction_date: initialValues?.transaction_date ?? currentDateIso(),
    description: initialValues?.description ?? "",
    payment_method: initialValues?.payment_method ?? lastPayment?.payment_method ?? "",
    account_id: initialValues?.account_id ?? lastPayment?.account_id ?? "",
    savings_product_id: initialValues?.savings_product_id ?? "",
    owner_user_id: initialValues?.owner_user_id ?? (isNew ? (currentUserId ?? "") : ""),
    card_id: initialValues?.card_id ?? lastPayment?.card_id ?? "",
    expense_project_item_id: initialValues?.expense_project_item_id ?? "",
    loan_id: initialValues?.loan_id ?? "",
    tags: initialValues?.tags === undefined ? [] : initialValues.tags,
    foreign_currency: initialValues?.foreign_currency === undefined ? "" : initialValues.foreign_currency,
    foreign_amount: initialValues?.foreign_amount ?? "",
    foreign_rate: initialValues?.foreign_rate ?? "",
  });
  // 결제·계좌를 사람이 직접 골랐는지 — 고른 뒤엔 '누가 썼나'를 바꿔도 덮어쓰지 않는다.
  const paymentTouched = useRef(false);
  const setField = <K extends keyof TransactionFormValues>(key: K, value: TransactionFormValues[K]) => {
    if (key === "account_id") paymentTouched.current = true;
    setValues((v) => ({ ...v, [key]: value }));
  };

  /** '누가 썼나' 변경 — 새 지출이면 결제·계좌 기본값도 그 사람이 마지막에 쓴 것으로 바꾼다(배우자 지출을 대신 적을 때
   * 내 카드가 남지 않게). 프리필이 있었거나 결제·계좌를 직접 골랐으면 그대로 둔다. 공통이면 기록한 사람(나) 기준. */
  const changeOwner = (owner: string) => {
    const followsLastPayment = isNew && uiType === "expense" && !prefilledPayment && !paymentTouched.current;
    if (!followsLastPayment) {
      setField("owner_user_id", owner);
      return;
    }
    const remembered = loadLastPayment(owner || currentUserId);
    setValues((v) => ({
      ...v,
      owner_user_id: owner,
      card_id: remembered?.card_id ?? "",
      payment_method: remembered?.payment_method ?? "",
      account_id: remembered?.account_id ?? "",
    }));
  };

  const [showCategoryError, setShowCategoryError] = useState(false);
  const { data: recentItems } = useRecentQuickItems(uiType, isNew && uiType !== "savings");
  const recentCategoryIds = (recentItems ?? []).map((tx) => tx.category.id);
  const kindCategories = nonSavingsCategories.filter((c) => c.kind === values.type);

  /** 유형 전환 — 카테고리·저축상품·결제는 유형마다 다르므로 비운다. 저축/투자는 지출 + 저축 카테고리. */
  const switchType = (next: UiType) => {
    setUiType(next);
    setValues((v) => ({
      ...v,
      type: next === "savings" ? "expense" : next,
      category_id: next === "savings" && savingsCategory ? String(savingsCategory.id) : "",
      savings_product_id: "",
      card_id: "",
      payment_method: "",
      expense_project_item_id: "",
      loan_id: "",
      // 외화는 지출에만 — 모르는 값(null)은 그대로 둬 보내지 않는다
      ...(v.foreign_currency !== null && { foreign_currency: "", foreign_amount: "", foreign_rate: "" }),
    }));
  };

  /** 계좌 목록에 없는(그 사이 비활성화·삭제된) 계좌 id — 새 거래엔 활성 계좌만 지정할 수 있다(400). 목록을 아직 못
   * 받았으면 판단하지 않는다(서버가 마지막으로 검증한다). */
  const isStaleAccount = (accountId: string) =>
    Boolean(accountId) && accounts !== undefined && !accounts.some((a) => String(a.account.id) === accountId);

  const handleSubmit = () => {
    if (uiType !== "savings" && !values.category_id) {
      setShowCategoryError(true);
      return;
    }
    // 기억해 둔 카드가 그 사이 비활성화·삭제됐으면 빼고 저장한다(카드 목록을 아직 못 받았으면 판단하지 않는다).
    const staleCard = isStaleCard(values.card_id, cardRows && cardOptions);
    // 계좌도 같다 — 새 거래엔 활성 계좌만(400). 기억한 계좌는 접힌 '상세 입력' 안이라 오류가 나도 원인이 안 보인다.
    const staleAccount = isNew && isStaleAccount(values.account_id);
    const submitted = { ...values, card_id: staleCard ? "" : values.card_id, account_id: staleAccount ? "" : values.account_id };
    const saved = onSubmit(buildPayload(submitted, uiType === "savings"));
    const currency = submitted.foreign_currency;
    if (uiType === "expense" && currency && Number(submitted.foreign_amount) > 0) {
      // 다음에 같은 통화로 적을 때의 환율 — 저장이 성공했을 때만
      const rate = submitted.foreign_rate;
      void Promise.resolve(saved).then(
        () => {
          saveLastCurrency(currency);
          if (rate) saveLastRate(currency, rate);
        },
        () => {},
      );
    }
    if (isNew && uiType === "expense") {
      // 쓴 사람 기준으로 기억한다 — 배우자 카드로 배우자 지출을 대신 적었다고 내 다음 지출 기본값이 배우자 카드가 되지 않게
      // (공통 지출은 기록한 사람 몫). 저장이 실패하면 기억하지 않는다.
      rememberPaymentWhenSaved(saved, submitted.owner_user_id || currentUserId, submitted);
    } else {
      void Promise.resolve(saved).catch(() => {}); // 실패 토스트는 전역 — 거부만 삼킨다
    }
  };

  /** "자주 쓰는 항목" 칩 탭 = 현재 선택된 날짜로 즉시 등록 (탭 1회 = 등록 완료). */
  const quickAdd = (tx: TransactionOut) => {
    const accountId = tx.account ? String(tx.account.id) : "";
    const saved = onSubmit(
      buildPayload(
        {
          ...values,
          amount: toAmountInputValue(tx.amount),
          type: tx.type,
          category_id: String(tx.category.id),
          description: tx.description ?? "",
          payment_method: tx.payment_method ?? "",
          // 그 사이 비활성화된 계좌도 빼고 넣는다 — 안 그러면 칩을 누를 때마다 400
          account_id: isStaleAccount(accountId) ? "" : accountId,
          savings_product_id: tx.savings_product_id ? String(tx.savings_product_id) : "",
          // 그 사이 비활성화된 카드면 빼고 넣는다(handleSubmit과 같은 기준 — 목록을 아직 못 받았으면 그대로)
          card_id: tx.card_id && !isStaleCard(tx.card_id, cardRows && activeCards) ? String(tx.card_id) : "",
          expense_project_item_id: "",
          // 매달 상환을 칩으로 적어도 잔액이 줄게 — 더는 연결할 수 없는 대출이면 뺀다
          loan_id: loans?.some((l) => l.id === tx.loan_id && isLoanLinkable(l)) ? String(tx.loan_id) : "",
          // 자주 쓰는 항목은 내용만 다시 적는다 — 여행 같은 태그·외화는 그때그때 다르다
          tags: [],
          foreign_currency: "",
          foreign_amount: "",
          foreign_rate: "",
        },
        Boolean(tx.savings_product_id),
      ),
    );
    void Promise.resolve(saved).catch(() => {}); // 실패 토스트는 전역 — 거부만 삼킨다
  };

  /** "이번 달 계획" 칩 탭 = 폼만 프리필(금액/카테고리/메모/소유자), 즉시 등록하지 않는다.
   * 계획 금액과 실제 지출액이 다를 수 있고, 카테고리 미지정(자유 텍스트) 계획 항목도 있어 자동 등록은 위험하다. */
  const applyPlanItem = (item: CashflowPlanItemOut) => {
    setValues((v) => ({
      ...v,
      amount: toAmountInputValue(item.amount),
      category_id: item.category_id ? String(item.category_id) : v.category_id,
      description: item.name,
      owner_user_id: uiType === "income" ? (item.owner_user_id ?? "") : v.owner_user_id,
    }));
  };

  /** "외화로 냈어요" — 켜면 마지막에 쓴 통화와 그 환율로 시작한다. 끄면 외화 칸만 비운다(원화 금액은 그대로). */
  const toggleForeign = (on: boolean) => {
    if (!on) {
      setValues((v) => ({ ...v, foreign_currency: "", foreign_amount: "", foreign_rate: "" }));
      return;
    }
    const currency = loadLastCurrency();
    setValues((v) => ({ ...v, foreign_currency: currency, foreign_amount: "", foreign_rate: loadLastRate(currency) }));
  };
  /** 외화 칸 변경 — 외화 금액·환율이 모두 있으면 원화 금액을 다시 채운다(원화 금액을 직접 고치면 외화는 그대로 둔다). */
  const changeForeign = (patch: Partial<Pick<TransactionFormValues, "foreign_amount" | "foreign_rate">> & {
    foreign_currency?: ForeignCurrency;
  }) => {
    setValues((v) => {
      const next = { ...v, ...patch };
      if (patch.foreign_currency && patch.foreign_rate === undefined) next.foreign_rate = loadLastRate(patch.foreign_currency);
      const won = wonFromForeign(next.foreign_amount, next.foreign_rate);
      return won ? { ...next, amount: won } : next;
    });
  };

  /** "결제" 선택 = 카드(card:id) 또는 카드가 아닌 결제수단(method:값) — 규칙은 transactionPayment.ts. */
  const selectedCard = values.card_id ? cardOptions.find((c) => String(c.id) === values.card_id) : undefined;
  const changePayment = (raw: string) => {
    paymentTouched.current = true;
    const changed = paymentChangeFields(raw, cardOptions, initialValues);
    setValues((v) => ({ ...v, ...changed }));
  };

  return {
    values,
    loans,
    setField,
    changeOwner,
    uiType,
    switchType,
    savingsCategory,
    kindCategories,
    recentCategoryIds,
    showCategoryError,
    handleSubmit,
    quickAdd,
    applyPlanItem,
    foreign: { toggle: toggleForeign, change: changeForeign },
    payment: {
      value: paymentSelectValue(values),
      cardOptions,
      methodOptions: paymentMethodOptions(values),
      selectedCard,
      cardsError,
      change: changePayment,
    },
  };
}
