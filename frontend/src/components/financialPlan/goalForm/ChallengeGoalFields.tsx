import { useId } from "react";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import SegmentedControl from "@/components/common/SegmentedControl";
import { challengePeriodDays } from "@/components/financialPlan/goalDraft";
import type { GoalFieldsProps } from "@/components/financialPlan/goalForm/goalFormShared";
import { FORM_LABEL, TEXTAREA_SM } from "@/constants/inputStyles";
import type { ChallengeMetric } from "@/types";

const METRIC_OPTIONS = [
  { value: "amount", label: "금액" },
  { value: "no_spend_days", label: "무지출 날" },
] as const satisfies readonly { value: ChallengeMetric; label: string }[];

/** 챌린지 — 기간과 목표(금액 또는 무지출 날 수)만 있는 짧은 도전. 금액 챌린지의 진행 금액은 수정할 때만 입력하고,
 * 무지출 챌린지는 가계부에서 생활비를 안 쓴 날을 저절로 센다. 종류는 만들 때만 고른다(백엔드가 바꾸지 않음). */
export default function ChallengeGoalFields({
  draft,
  setDraft,
  submitLabel,
  submitting,
  isEditing,
}: GoalFieldsProps & { isEditing: boolean }) {
  const descriptionId = useId();
  const isNoSpend = draft.challenge_metric === "no_spend_days";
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
      {!isNoSpend && (
        <AmountInput
          label="목표 금액"
          value={draft.required_amount}
          onChange={(value) => setDraft((d) => ({ ...d, required_amount: value }))}
          className="w-full"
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
      {isEditing && !isNoSpend && (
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
