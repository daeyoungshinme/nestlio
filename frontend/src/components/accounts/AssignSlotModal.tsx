import { useId, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { createAccount, updateAccount } from "@/api/accounts";
import { ACCOUNT_ROLE_LABELS } from "@/constants/accounts";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { ASSET_RELATED_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { AccountStructureSlotOut, AccountWithBalanceOut } from "@/types";

const NEW_ACCOUNT = "new";

interface Props {
  slot: AccountStructureSlotOut;
  accounts: AccountWithBalanceOut[];
  onClose: () => void;
}

/** 통장 구성의 빈 칸에 통장을 지정한다 — 기존 계좌의 용도를 바꾸거나(월급·용돈 칸이면 소유자도 그 사람으로) 새 계좌를 만든다. */
export default function AssignSlotModal({ slot, accounts, onClose }: Props) {
  const selectId = useId();
  const queryClient = useQueryClient();
  const defaultName = slot.owner_name ? `${slot.owner_name} ${slot.label}` : `공동 ${slot.label}`;
  const [choice, setChoice] = useState<string>(accounts.length > 0 ? String(accounts[0].account.id) : NEW_ACCOUNT);
  const [name, setName] = useState(defaultName);

  const mutation = useMutation({
    mutationFn: async () => {
      if (choice === NEW_ACCOUNT) {
        return createAccount({
          name: name.trim(),
          account_type: "bank",
          initial_balance: "0",
          owner_user_id: slot.owner_user_id,
          role: slot.role,
        });
      }
      const row = accounts.find((r) => String(r.account.id) === choice);
      if (!row) throw new Error("계좌를 찾을 수 없어요.");
      const { account } = row;
      return updateAccount(account.id, {
        name: account.name,
        account_type: account.account_type,
        current_balance: row.balance,
        // 공동 칸(고정비·생활비)은 명의를 그대로 두고, 사람 칸(월급·용돈)은 그 사람 통장으로 바꾼다.
        owner_user_id: slot.owner_user_id ?? account.owner_user_id,
        role: slot.role,
      });
    },
    onSuccess: () => {
      invalidateKeys(queryClient, ASSET_RELATED_KEYS);
      toast(`${ACCOUNT_ROLE_LABELS[slot.role]}을 지정했어요.`, "success");
      onClose();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (choice === NEW_ACCOUNT && !name.trim()) return;
    mutation.mutate();
  };

  return (
    <Modal onClose={onClose} title={`${defaultName} 지정`}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto flex flex-col gap-3">
        <div>
          <label htmlFor={selectId} className={`block mb-1 font-medium ${LABEL_SM}`}>
            통장
          </label>
          <select id={selectId} className={`${INPUT_SM} w-full`} value={choice} onChange={(e) => setChoice(e.target.value)}>
            {accounts.map(({ account }) => (
              <option key={account.id} value={account.id}>
                {account.name}
                {account.role ? ` (지금: ${ACCOUNT_ROLE_LABELS[account.role]})` : ""}
              </option>
            ))}
            <option value={NEW_ACCOUNT}>새 통장 만들기</option>
          </select>
        </div>
        {choice === NEW_ACCOUNT && (
          <FormInput
            label="새 통장 이름"
            value={name}
            maxLength={100}
            onChange={(e) => setName(e.target.value)}
            className="w-full"
            required
          />
        )}
        <Button type="submit" loading={mutation.isPending} className="mt-2">
          지정
        </Button>
      </form>
    </Modal>
  );
}
