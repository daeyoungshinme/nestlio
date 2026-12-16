import { useId, useState } from "react";
import type { FormEvent } from "react";
import Button from "@/components/common/Button";
import AmountInput from "@/components/common/AmountInput";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import OwnerSelect from "@/components/common/OwnerSelect";
import { ACCOUNT_ROLE_LABELS, ACCOUNT_ROLES, OWNER_REQUIRED_ROLES } from "@/constants/accounts";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { todayBalance } from "@/utils/balanceCheck";
import { errorMessageTextClass } from "@/utils/colors";
import { toAmountInputValue } from "@/utils/format";
import type { AccountOut, AccountRole, AccountWithBalanceOut, UserOut } from "@/types";

export const ACCOUNT_TYPE_LABEL: Record<AccountOut["account_type"], string> = {
  bank: "은행",
  cash: "현금",
};

export const ACCOUNT_TYPES: AccountOut["account_type"][] = ["bank", "cash"];

export interface AccountDraft {
  name: string;
  account_type: AccountOut["account_type"];
  /** 신규 등록 모드에서는 "초기 잔액", 수정 모드에서는 오늘 잔액을 의미한다. */
  amount: string;
  owner_user_id: string;
  /** "" = 미지정 */
  role: AccountRole | "";
}

export const EMPTY_ACCOUNT_DRAFT: AccountDraft = {
  name: "",
  account_type: "bank",
  amount: "0",
  owner_user_id: "",
  role: "",
};

export function draftFromAccount(row: AccountWithBalanceOut): AccountDraft {
  return {
    name: row.account.name,
    account_type: row.account.account_type,
    amount: toAmountInputValue(todayBalance(row)),
    owner_user_id: row.account.owner_user_id ?? "",
    // 영속 캐시에 남은 용도 칸 이전 응답은 role이 없다
    role: row.account.role ?? "",
  };
}

interface Props {
  initial: AccountDraft;
  title: string;
  amountLabel: string;
  amountHint?: string;
  submitLabel: string;
  submitting: boolean;
  users: UserOut[] | undefined;
  onClose: () => void;
  onSubmit: (draft: AccountDraft) => void;
}

export default function AccountFormModal({ initial, title, amountLabel, amountHint, submitLabel, submitting, users, onClose, onSubmit }: Props) {
  const typeId = useId();
  const roleId = useId();
  const [draft, setDraft] = useState<AccountDraft>(initial);
  // 월급·용돈 통장은 한 사람의 돈이라 소유자가 있어야 한다(서버도 400으로 막는다).
  const ownerMissing = draft.role !== "" && OWNER_REQUIRED_ROLES.has(draft.role) && !draft.owner_user_id;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft.name.trim() || ownerMissing) return;
    onSubmit(draft);
  };

  return (
    <Modal onClose={onClose} title={title}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto flex flex-col gap-3">
        <FormInput
          label="이름"
          value={draft.name}
          maxLength={100}
          onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
          className="w-full"
          required
        />
        <div>
          <label htmlFor={typeId} className={`block mb-1 font-medium ${LABEL_SM}`}>
            종류
          </label>
          <select
            id={typeId}
            className={`${INPUT_SM} w-full`}
            value={draft.account_type}
            onChange={(e) => setDraft((d) => ({ ...d, account_type: e.target.value as AccountOut["account_type"] }))}
          >
            {ACCOUNT_TYPES.map((type) => (
              <option key={type} value={type}>
                {ACCOUNT_TYPE_LABEL[type]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={roleId} className={`block mb-1 font-medium ${LABEL_SM}`}>
            용도
          </label>
          <select
            id={roleId}
            className={`${INPUT_SM} w-full`}
            value={draft.role}
            onChange={(e) => setDraft((d) => ({ ...d, role: e.target.value as AccountRole | "" }))}
          >
            <option value="">미지정</option>
            {ACCOUNT_ROLES.map((role) => (
              <option key={role} value={role}>
                {ACCOUNT_ROLE_LABELS[role]}
              </option>
            ))}
          </select>
        </div>
        <OwnerSelect
          value={draft.owner_user_id}
          onChange={(owner_user_id) => setDraft((d) => ({ ...d, owner_user_id }))}
          users={users}
        />
        {ownerMissing && draft.role !== "" && (
          <p role="alert" className={`text-xs ${errorMessageTextClass()}`}>
            {ACCOUNT_ROLE_LABELS[draft.role]}은 소유자를 지정해야 해요.
          </p>
        )}
        <AmountInput
          label={amountLabel}
          value={draft.amount}
          onChange={(value) => setDraft((d) => ({ ...d, amount: value }))}
          className="w-full"
          allowNegative
        />
        {amountHint && <p className="text-xs text-gray-500 dark:text-gray-400">{amountHint}</p>}
        <Button type="submit" loading={submitting} disabled={ownerMissing} className="mt-2">
          {submitLabel}
        </Button>
      </form>
    </Modal>
  );
}
