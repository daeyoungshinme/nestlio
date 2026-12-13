import { useId, useState } from "react";
import type { FormEvent } from "react";
import SegmentedControl from "@/components/common/SegmentedControl";
import Button from "@/components/common/Button";
import AmountInput from "@/components/common/AmountInput";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import OwnerSelect from "@/components/common/OwnerSelect";
import GrowlioLinkSection from "@/components/accounts/GrowlioLinkSection";
import { fetchGrowlioAccounts } from "@/api/savingsProducts";
import { ASSET_RELATED_KEYS, QUERY_KEYS } from "@/constants/queryKeys";
import { toAmountInputValue } from "@/utils/format";
import { savingsProductTypeLabel } from "@/utils/colors";
import { shiftDateIso } from "@/utils/date";
import type { DepositKind, PensionType, SavingsProductOut, SavingsProductType, UserOut } from "@/types";

/** 저축·투자 상품 추가/수정 폼 — 자산 탭(SavingsProductsSection)과 계획 탭 저축·투자 섹션(SavingsInvestmentPlanPanel)이
 * 공유한다. 계획을 세우다가 상품이 없어 자산 탭으로 왕복하지 않도록 계획 탭에서도 바로 추가할 수 있게 분리했다. */

export interface Draft {
  name: string;
  current_balance: string;
  monthly_saving_amount: string;
  product_type: SavingsProductType;
  principal_amount: string;
  owner_user_id: string;
  deposit_kind: DepositKind;
  opened_on: string;
  maturity_date: string;
  interest_rate: string;
  deduction_kind: PensionType | "housing" | "none";
}

export const EMPTY_PRODUCT_DRAFT: Draft = {
  name: "",
  current_balance: "0",
  monthly_saving_amount: "0",
  product_type: "savings",
  principal_amount: "",
  owner_user_id: "",
  deposit_kind: "installment",
  opened_on: "",
  maturity_date: "",
  interest_rate: "",
  deduction_kind: "none",
};
const DEPOSIT_KINDS: { value: DepositKind; label: string }[] = [
  { value: "installment", label: "적금 (매달 넣기)" },
  { value: "lump", label: "예금 (한 번에 맡기기)" },
];
const DEDUCTION_KINDS: { value: Draft["deduction_kind"]; label: string }[] = [
  { value: "none", label: "아니요" },
  { value: "pension", label: "연금저축" },
  { value: "irp", label: "IRP" },
  { value: "housing", label: "주택청약" },
];
/** 연금저축·IRP로 표시할 수 있는 유형 — 백엔드 `PENSION_PRODUCT_TYPES`와 같다. */
const canBePension = (type: SavingsProductType) => type === "savings" || type === "investment";
/** 유형에 맞는 공제 표시만 남긴다 — 주택청약은 저축 유형뿐이다. */
function deductionKindFor(type: SavingsProductType, kind: Draft["deduction_kind"]): Draft["deduction_kind"] {
  if (!canBePension(type) || (kind === "housing" && type !== "savings")) return "none";
  return kind;
}
export const PRODUCT_TYPES: SavingsProductType[] = ["savings", "investment", "emergency_fund"];

export function draftFromProduct(product: SavingsProductOut): Draft {
  return {
    name: product.name,
    current_balance: toAmountInputValue(product.current_balance),
    monthly_saving_amount: toAmountInputValue(product.monthly_saving_amount),
    product_type: product.product_type,
    principal_amount: product.principal_amount !== null ? toAmountInputValue(product.principal_amount) : "",
    owner_user_id: product.owner_user_id ?? "",
    deposit_kind: product.deposit_kind ?? "installment",
    opened_on: product.opened_on ?? "",
    maturity_date: product.maturity_date ?? "",
    interest_rate: product.interest_rate ?? "",
    deduction_kind: product.is_housing_subscription ? "housing" : (product.pension_type ?? "none"),
  };
}

export function toSavingsProductPayload(draft: Draft) {
  const isSavings = draft.product_type === "savings";
  const deductionKind = deductionKindFor(draft.product_type, draft.deduction_kind);
  return {
    name: draft.name,
    current_balance: draft.current_balance,
    monthly_saving_amount: draft.monthly_saving_amount,
    product_type: draft.product_type,
    principal_amount:
      draft.product_type !== "savings" && draft.principal_amount !== "" ? draft.principal_amount : null,
    owner_user_id: draft.owner_user_id || null,
    opened_on: (isSavings && draft.opened_on) || null,
    maturity_date: (isSavings && draft.maturity_date) || null,
    interest_rate: (isSavings && draft.interest_rate) || null,
    deposit_kind: isSavings && draft.maturity_date ? draft.deposit_kind : null,
    pension_type: deductionKind === "pension" || deductionKind === "irp" ? deductionKind : null,
    is_housing_subscription: deductionKind === "housing",
  };
}

export default function SavingsProductFormModal({
  initial,
  product,
  title,
  submitLabel,
  submitting,
  users,
  onClose,
  onSubmit,
}: {
  initial: Draft;
  product: SavingsProductOut | null;
  title: string;
  submitLabel: string;
  submitting: boolean;
  users: UserOut[] | undefined;
  onClose: () => void;
  onSubmit: (draft: Draft) => void;
}) {
  const [draft, setDraft] = useState<Draft>(initial);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.name.trim()) return;
    onSubmit(draft);
  };

  const typeLabelId = useId();
  const deductionLabelId = useId();
  const deductionKind = deductionKindFor(draft.product_type, draft.deduction_kind);

  return (
    <Modal onClose={onClose} title={title}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto flex flex-col gap-3">
        <div>
          <p id={typeLabelId} className="block mb-1 font-medium text-sm text-gray-700 dark:text-gray-300">유형</p>
          <SegmentedControl
            ariaLabelledBy={typeLabelId}
            options={PRODUCT_TYPES.map((type) => ({ value: type, label: savingsProductTypeLabel(type) }))}
            value={draft.product_type}
            onChange={(type) => setDraft((d) => ({ ...d, product_type: type }))}
          />
        </div>
        <FormInput
          label="상품명"
          value={draft.name}
          maxLength={100}
          onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
          className="w-full"
          required
        />
        <AmountInput
          label="현재 적립된 금액"
          value={draft.current_balance}
          onChange={(value) => setDraft((d) => ({ ...d, current_balance: value }))}
          className="w-full"
        />
        {!product && (
          <AmountInput
            label="월 저축액"
            value={draft.monthly_saving_amount}
            onChange={(value) => setDraft((d) => ({ ...d, monthly_saving_amount: value }))}
            className="w-full"
          />
        )}
        {draft.product_type === "investment" && (
          <AmountInput
            label="투자 원금 (선택)"
            value={draft.principal_amount}
            onChange={(value) => setDraft((d) => ({ ...d, principal_amount: value }))}
            className="w-full"
          />
        )}
        {draft.product_type === "savings" && (
          <fieldset className="flex flex-col gap-3">
            <legend className="mb-1 text-sm font-medium text-gray-700 dark:text-gray-300">만기 (선택)</legend>
            <SegmentedControl
              ariaLabel="예금·적금"
              options={DEPOSIT_KINDS}
              value={draft.deposit_kind}
              onChange={(deposit_kind) => setDraft((d) => ({ ...d, deposit_kind }))}
            />
            <div className="grid grid-cols-2 gap-3">
              <FormInput
                label="가입일"
                type="date"
                value={draft.opened_on}
                onChange={(e) => setDraft((d) => ({ ...d, opened_on: e.target.value }))}
                className="w-full"
              />
              <FormInput
                label="만기일"
                type="date"
                value={draft.maturity_date}
                min={draft.opened_on ? shiftDateIso(draft.opened_on, 1) : undefined}
                onChange={(e) => setDraft((d) => ({ ...d, maturity_date: e.target.value }))}
                className="w-full"
              />
            </div>
            <FormInput
              label="연이율(%, 세전)"
              type="number"
              inputMode="decimal"
              min="0"
              max="99.99"
              step="0.01"
              value={draft.interest_rate}
              onChange={(e) => setDraft((d) => ({ ...d, interest_rate: e.target.value }))}
              className="w-full"
            />
            <p className="text-xs text-gray-500 dark:text-gray-400">
              만기일을 넣으면 30일 전과 만기일에 알려드리고, 만기 달부터는 월 계획에 잡히지 않아요. 가입일과 이율까지 넣으면 받을 돈도
              계산해요.
            </p>
          </fieldset>
        )}
        {canBePension(draft.product_type) && (
          <div>
            <p id={deductionLabelId} className="block mb-1 font-medium text-sm text-gray-700 dark:text-gray-300">
              연말정산에서 공제받는 상품인가요?
            </p>
            <SegmentedControl
              ariaLabelledBy={deductionLabelId}
              layout="scroll"
              options={DEDUCTION_KINDS.filter((o) => o.value !== "housing" || draft.product_type === "savings")}
              value={deductionKind}
              onChange={(deduction_kind) => setDraft((d) => ({ ...d, deduction_kind }))}
            />
            {deductionKind !== "none" && (
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                이 상품에 넣은 돈을 절감 점검 › 연말정산에서 소유자 몫으로 세요. 소유자를 꼭 정해 주세요.
              </p>
            )}
          </div>
        )}
        <OwnerSelect
          value={draft.owner_user_id}
          onChange={(owner_user_id) => setDraft((d) => ({ ...d, owner_user_id }))}
          users={users}
        />
        {product && (
          <GrowlioLinkSection
            productId={product.id}
            growlioAccountId={product.growlio_account_id}
            autoSyncEnabled={product.auto_sync_enabled}
            queryKey={QUERY_KEYS.growlioInvestmentAccounts}
            fetchRows={fetchGrowlioAccounts}
            getRowId={(account) => account.id}
            getRowLabel={(account) => account.name}
            getRowAmount={(account) => account.current_value_krw}
            invalidateKeys={ASSET_RELATED_KEYS}
            onLinked={onClose}
          />
        )}
        <Button type="submit" loading={submitting} className="mt-2">
          {submitLabel}
        </Button>
      </form>
    </Modal>
  );
}
