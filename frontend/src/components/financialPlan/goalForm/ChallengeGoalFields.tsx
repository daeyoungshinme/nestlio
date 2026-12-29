import { useId } from "react";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import { CategoryMultiChipPicker } from "@/components/common/CategoryChipPicker";
import FormInput from "@/components/common/FormInput";
import SegmentedControl from "@/components/common/SegmentedControl";
import { challengePeriodDays } from "@/components/financialPlan/goalDraft";
import CapSuggestionChips from "@/components/financialPlan/goalForm/CapSuggestionChips";
import type { GoalFieldsProps } from "@/components/financialPlan/goalForm/goalFormShared";
import { FORM_LABEL, TEXTAREA_SM } from "@/constants/inputStyles";
import { useCategories } from "@/hooks/useReferenceData";
import type { ChallengeMetric } from "@/types";

const METRIC_OPTIONS = [
  { value: "amount", label: "금액" },
  { value: "no_spend_days", label: "무지출 날" },
  { value: "category_cap", label: "지출 상한" },
] as const satisfies readonly { value: ChallengeMetric; label: string }[];

/** 챌린지 — 기간과 목표(금액·무지출 날 수·지출 상한)만 있는 짧은 도전. 금액 챌린지의 진행 금액은 수정할 때만 입력하고,
 * 무지출 챌린지는 가계부에서 생활비를 안 쓴 날을, 지출 상한 챌린지는 묶은 카테고리의 지출을 저절로 센다.
 * 종류는 만들 때만 고른다(백엔드가 바꾸지 않음). */
export default function ChallengeGoalFields({
  draft,
  setDraft,
  submitLabel,
  submitting,
  isEditing,
  showCategoryError = false,
}: GoalFieldsProps & { isEditing: boolean; showCategoryError?: boolean }) {
  const descriptionId = useId();
  const isNoSpend = draft.challenge_metric === "no_spend_days";
  const isCap = draft.challenge_metric === "category_cap";
  // 상한은 지출에만 — 저축 카테고리는 지출로 세지 않는다(백엔드도 400). 목록은 쓰는 카테고리만 온다.
  const { data: expenseCategories = [] } = useCategories("expense", { enabled: isCap });
  const capCategories = expenseCategories.filter((c) => !c.is_savings);
  // 묶은 뒤 쓰지 않게 된 카테고리는 칩에 없지만 그대로 센다(수정 때 그대로 보낸다).
  const inactiveLinked = isCap
    ? draft.category_ids.filter((id) => !capCategories.some((c) => String(c.id) === id)).length
    : 0;
  const periodDays = challengePeriodDays(draft.start_date, draft.target_date);
  return (
    <>
      <FormInput
        label="챌린지 제목"
        value={draft.name}
        maxLength={100}
        onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
        className="w-full"
        required
      />
      <div>
        <label htmlFor={descriptionId} className={FORM_LABEL}>설명 (선택)</label>
        <textarea
          id={descriptionId}
          value={draft.description}
          maxLength={500}
          onChange={(e) => setDraft((d) => ({ ...d, description: e.target.value }))}
          className={`w-full ${TEXTAREA_SM}`}
          rows={2}
        />
      </div>
      {!isEditing && (
        <div>
          <p className={FORM_LABEL}>무엇으로 셀까요?</p>
          <SegmentedControl
            ariaLabel="챌린지 종류"
            options={METRIC_OPTIONS}
            value={draft.challenge_metric}
            onChange={(value) => setDraft((d) => ({ ...d, challenge_metric: value }))}
            layout="fill"
          />
        </div>
      )}
      {isCap && (
        <div>
          <CategoryMultiChipPicker
            label="묶을 카테고리"
            categories={capCategories}
            values={draft.category_ids}
            onChange={(category_ids) => setDraft((d) => ({ ...d, category_ids }))}
            showRequiredError={showCategoryError}
          />
          {inactiveLinked > 0 && expenseCategories.length > 0 && (
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              쓰지 않는 카테고리 {inactiveLinked}개도 묶여 있어요 — 그 지출도 계속 세요.
            </p>
          )}
        </div>
      )}
      {!isNoSpend && (
        <AmountInput
          label={isCap ? "상한 금액" : "목표 금액"}
          value={draft.required_amount}
          onChange={(value) => setDraft((d) => ({ ...d, required_amount: value }))}
          className="w-full"
        />
      )}
      {isCap && !isEditing && (
        <CapSuggestionChips
          categoryIds={draft.category_ids}
          startDate={draft.start_date}
          endDate={draft.target_date}
          value={draft.required_amount}
          onPick={(required_amount) => setDraft((d) => ({ ...d, required_amount }))}
        />
      )}
      <div className="grid grid-cols-2 gap-3">
        <FormInput
          label="시작일"
          type="date"
          value={draft.start_date}
          onChange={(e) => setDraft((d) => ({ ...d, start_date: e.target.value }))}
          className="w-full"
          max={draft.target_date || undefined}
        />
        <FormInput
          label="종료일"
          type="date"
          value={draft.target_date}
          onChange={(e) => setDraft((d) => ({ ...d, target_date: e.target.value }))}
          className="w-full"
          min={draft.start_date}
        />
      </div>
      {isNoSpend && (
        <div>
          <FormInput
            label="목표 무지출 날"
            type="number"
            inputMode="numeric"
            min={1}
            max={periodDays ?? undefined}
            value={draft.target_days}
            onChange={(e) => setDraft((d) => ({ ...d, target_days: e.target.value }))}
            className="w-full"
            required
          />
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
            {periodDays !== null ? `기간 ${periodDays}일 중 ` : ""}생활비(변동·비정기)를 안 쓴 날을 가계부에서 저절로 세요. 고정비·저축은
            세지 않고, 오늘은 하루가 끝난 다음 날부터 세요.
          </p>
        </div>
      )}
      {isCap && (
        <p className="-mt-1 text-xs text-gray-500 dark:text-gray-400">
          기간 동안 고른 카테고리의 지출(부부 합쳐, 환불은 빼고)을 가계부에서 저절로 세요. 상한을 넘으면 바로 끝나고,
          넘지 않고 종료일을 지나면 성공이에요.
        </p>
      )}
      {isEditing && !isNoSpend && !isCap && (
        <AmountInput
          label="진행 금액"
          value={draft.current_amount}
          onChange={(value) => setDraft((d) => ({ ...d, current_amount: value }))}
          className="w-full"
        />
      )}
      <Button type="submit" loading={submitting} className="mt-2">
        {submitLabel}
      </Button>
    </>
  );
}
