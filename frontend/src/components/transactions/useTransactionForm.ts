import { useRef, useState } from "react";
import { useRecentQuickItems } from "@/components/transactions/TransactionQuickPicks";
import type { UiType } from "@/components/transactions/TransactionQuickPicks";
import { NON_CARD_PAYMENT_METHODS } from "@/constants/transactions";
import { useCards } from "@/hooks/useReferenceData";
import { currentDateIso } from "@/utils/date";
import { loadLastPayment, saveLastPayment } from "@/utils/lastPayment";
import { toAmountInputValue } from "@/utils/format";
import type {
  AccountWithBalanceOut,
  CardOut,
  CashflowPlanItemOut,
  CategoryOut,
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
}

export const CARD_PREFIX = "card:";
const FAILED = Symbol("failed");
export const METHOD_PREFIX = "method:";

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
    owner_user_id: v.owner_user_id || null,
  };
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
    // 기억해 둔 카드가 그 사이 비활성화·삭제됐으면 빼고 저장한다(새 거래엔 활성 카드만 지정할 수 있다 — 400).
    // 카드 목록을 아직 못 받았으면 판단하지 않는다(서버가 마지막으로 검증한다).
    const staleCard = Boolean(values.card_id) && cardRows !== undefined && !cardOptions.some((c) => String(c.id) === values.card_id);
    // 계좌도 같다 — 새 거래엔 활성 계좌만(400). 기억한 계좌는 접힌 '상세 입력' 안이라 오류가 나도 원인이 안 보인다.
    const staleAccount = isNew && isStaleAccount(values.account_id);
    const submitted = { ...values, card_id: staleCard ? "" : values.card_id, account_id: staleAccount ? "" : values.account_id };
    const saved = onSubmit(buildPayload(submitted, uiType === "savings"));
    // 실패는 전역 뮤테이션 토스트가 알린다 — 여기서 받지 않으면 mutateAsync의 거부가 "Uncaught (in promise)"로 샌다.
    const settled = Promise.resolve(saved).catch(() => FAILED);
    if (isNew && uiType === "expense") {
      // 쓴 사람 기준으로 기억한다 — 배우자 카드로 배우자 지출을 대신 적었다고 내 다음 지출 기본값이 배우자 카드가 되지 않게
      // (공통 지출은 기록한 사람 몫). 저장이 실패하면 기억하지 않는다.
      const spender = submitted.owner_user_id || currentUserId;
      const remember = () =>
        saveLastPayment(spender, {
          card_id: submitted.card_id,
          payment_method: submitted.payment_method,
          account_id: submitted.account_id,
        });
      void settled.then((result) => {
        if (result !== FAILED) remember();
      });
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
          // 그 사이 비활성화된 카드면 빼고 넣는다(새 거래엔 활성 카드만 지정할 수 있다). 카드 목록을 아직 못 받았으면
          // 판단하지 않는다 — 빈 목록으로 보면 카드 없이 저장된다(handleSubmit과 같은 기준, 서버가 마지막으로 검증).
          card_id: tx.card_id && (cardRows === undefined || activeCards.some((c) => c.id === tx.card_id)) ? String(tx.card_id) : "",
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

  /** "결제" 선택 = 카드(card:id) 또는 카드가 아닌 결제수단(method:값). 카드를 고르면 계좌를 결제계좌로 맞춘다. */
  const paymentValue = values.card_id
    ? `${CARD_PREFIX}${values.card_id}`
    : values.payment_method
      ? `${METHOD_PREFIX}${values.payment_method}`
      : "";
  // 카드 없이 신용/체크로 기록된 예전 거래는 그 값을 선택지에 남긴다
  const methodOptions =
    values.payment_method && !values.card_id && !NON_CARD_PAYMENT_METHODS.includes(values.payment_method)
      ? [...NON_CARD_PAYMENT_METHODS, values.payment_method]
      : NON_CARD_PAYMENT_METHODS;
  const selectedCard = values.card_id ? cardOptions.find((c) => String(c.id) === values.card_id) : undefined;

  const changePayment = (raw: string) => {
    paymentTouched.current = true;
    if (raw.startsWith(CARD_PREFIX)) {
      const cardId = raw.slice(CARD_PREFIX.length);
      const card = cardOptions.find((c) => String(c.id) === cardId);
      // 원래 카드로 되돌리면 저장된 계좌로(서버도 카드가 그대로면 저장된 계좌를 유지한다)
      const accountId =
        cardId === (initialValues?.card_id ?? "")
          ? (initialValues?.account_id ?? "")
          : card?.payment_account_id
            ? String(card.payment_account_id)
            : "";
      setValues((v) => ({ ...v, card_id: cardId, account_id: accountId }));
      return;
    }
    const method = raw.startsWith(METHOD_PREFIX) ? (raw.slice(METHOD_PREFIX.length) as PaymentMethod) : "";
    setValues((v) => ({ ...v, card_id: "", payment_method: method }));
  };

  return {
    values,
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
    payment: { value: paymentValue, cardOptions, methodOptions, selectedCard, cardsError, change: changePayment },
  };
}
