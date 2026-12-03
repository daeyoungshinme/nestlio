import { useId, useState } from "react";
import type { FormEvent } from "react";
import { Plus, Trash2 } from "lucide-react";
import { amountInputProps } from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { TOUCH_TARGET_MIN } from "@/constants/uiSizes";
import { sumAmounts } from "@/utils/amount";
import { dangerActionClass, errorMessageTextClass } from "@/utils/colors";
import { formatKrw, toAmountInputValue } from "@/utils/format";
import type { ExpenseProjectIn, ExpenseProjectOut } from "@/types";

/** 백엔드 `schemas/expense_project.MAX_PROJECT_ITEMS`와 같은 값. */
const MAX_ITEMS = 50;
const WEDDING_PRESET = {
  name: "결혼 준비",
  items: ["예식장", "스드메", "신혼여행", "혼수·가전", "예물·예단", "기타"],
};

interface ItemDraft {
  /** 화면 key — 새 행은 id가 없어서 따로 둔다. */
  key: string;
  id: number | null;
  name: string;
  budget_amount: string;
  /** 묶인 거래 수 — 거래가 있는 항목은 서버가 삭제를 거절한다(409). */
  transactionCount: number;
}

let nextKey = 0;
const newItem = (name = ""): ItemDraft => ({
  key: `project-item-${++nextKey}`,
  id: null,
  name,
  budget_amount: "",
  transactionCount: 0,
});

interface Props {
  /** 없으면 새 묶음. */
  project?: ExpenseProjectOut;
  submitting: boolean;
  onSubmit: (payload: ExpenseProjectIn) => void;
  onClose: () => void;
}

/** 지출 묶음 추가·수정 — 이름과 세부 항목(이름·예산). 총예산은 항목 예산의 합이다. */
export default function ProjectFormModal({ project, submitting, onSubmit, onClose }: Props) {
  const fieldId = useId();
  const [name, setName] = useState(project?.name ?? "");
  const [items, setItems] = useState<ItemDraft[]>(() =>
    project
      ? project.items.map((item) => ({
          ...newItem(item.name),
          id: item.id,
          budget_amount: toAmountInputValue(item.budget_amount),
          transactionCount: item.transaction_count,
        }))
      : [newItem()],
  );
  const [error, setError] = useState("");

  const update = (key: string, patch: Partial<ItemDraft>) =>
    setItems((prev) => prev.map((item) => (item.key === key ? { ...item, ...patch } : item)));
  const fillPreset = () => {
    setName(WEDDING_PRESET.name);
    setItems(WEDDING_PRESET.items.map((itemName) => newItem(itemName)));
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const names = items.map((item) => item.name.trim());
    if (!name.trim() || names.some((itemName) => !itemName)) {
      setError("묶음과 항목의 이름을 모두 입력해 주세요.");
      return;
    }
    if (new Set(names).size !== names.length) {
      setError("같은 이름의 항목이 있어요. 이름을 다르게 적어 주세요.");
      return;
    }
    setError("");
    onSubmit({
      name: name.trim(),
      items: items.map((item, index) => ({
        id: item.id,
        name: names[index],
        budget_amount: item.budget_amount || "0",
      })),
    });
  };

  return (
    <Modal onClose={onClose} title={project ? "지출 묶음 수정" : "새 지출 묶음"}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto space-y-4">
        {!project && (
          <Button variant="outline" size="sm" onClick={fillPreset}>
            결혼 준비 항목으로 채우기
          </Button>
        )}
        <FormInput
          id={`${fieldId}-name`}
          label="묶음 이름"
          value={name}
          maxLength={100}
          placeholder="예: 결혼 준비"
          required
          onChange={(e) => setName(e.target.value)}
        />
        <div className="space-y-2">
          <p className={`font-medium ${LABEL_SM}`}>항목과 예산 (예산은 비워도 돼요)</p>
          {items.map((item, index) => (
            <div key={item.key} className="flex items-center gap-2">
              <input
                aria-label={`항목 ${index + 1} 이름`}
                className={`${INPUT_SM} flex-1 min-w-0`}
                value={item.name}
                maxLength={100}
                placeholder="항목 이름"
                required
                onChange={(e) => update(item.key, { name: e.target.value })}
              />
              <input
                aria-label={`항목 ${index + 1} 예산`}
                className={`${INPUT_SM} w-32 text-right`}
                placeholder="예산"
                {...amountInputProps(item.budget_amount, (budget_amount) => update(item.key, { budget_amount }))}
              />
              <button
                type="button"
                aria-label={`항목 ${index + 1} 삭제`}
                title={item.transactionCount > 0 ? "거래가 묶여 있어 지울 수 없어요" : undefined}
                disabled={items.length === 1 || item.transactionCount > 0}
                onClick={() => setItems((prev) => prev.filter((other) => other.key !== item.key))}
                className={`${TOUCH_TARGET_MIN} shrink-0 rounded-md text-gray-500 dark:text-gray-400 disabled:opacity-30 ${dangerActionClass("hover")}`}
              >
                <Trash2 size={16} aria-hidden="true" />
              </button>
            </div>
          ))}
          <div className="flex items-center justify-between gap-2">
            <Button
              variant="secondary"
              size="sm"
              icon={<Plus size={14} />}
              disabled={items.length >= MAX_ITEMS}
              onClick={() => setItems((prev) => [...prev, newItem()])}
            >
              항목 추가
            </Button>
            <span className="text-sm text-gray-700 dark:text-gray-300">
              총예산 {formatKrw(sumAmounts(items, (item) => item.budget_amount))}
            </span>
          </div>
          {items.some((item) => item.transactionCount > 0) && (
            <p className="text-xs text-gray-500 dark:text-gray-400">
              거래가 묶인 항목은 지울 수 없어요. 먼저 "거래 묶기"에서 다른 항목으로 옮기거나 풀어 주세요.
            </p>
          )}
        </div>
        {error && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            {error}
          </p>
        )}
        <Button type="submit" loading={submitting} className="w-full justify-center">
          저장
        </Button>
      </form>
    </Modal>
  );
}
