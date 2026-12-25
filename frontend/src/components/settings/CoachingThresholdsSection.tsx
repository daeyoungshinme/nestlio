import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import FormInput from "@/components/common/FormInput";
import { SettingsLinkRow, SettingsSectionCard } from "@/components/settings/shared";
import { setCoachingThresholds } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { ROUTES } from "@/constants/routes";
import { COACHING_THRESHOLD_PRESETS } from "@/constants/coachingPresets";
import { toast } from "@/utils/toast";
import { errorMessageTextClass } from "@/utils/colors";
import {
  BIG_EXPENSE_AMOUNT_KEYS,
  BIG_EXPENSE_AMOUNT_MAX,
  BIG_EXPENSE_MULTIPLIER_RANGE,
  coachingThresholdErrors,
  MONTH_RANGE,
  MONTH_THRESHOLD_KEYS,
} from "@/components/settings/coachingThresholdErrors";
import type { ThresholdDraft } from "@/components/settings/coachingThresholdErrors";
import type { CoachingThresholdsOut } from "@/types";

const THRESHOLD_FIELDS: { key: keyof CoachingThresholdsOut; label: string }[] = [
  { key: "savings_rate_warn", label: "저축률 경고" },
  { key: "savings_rate_critical", label: "저축률 위험" },
  { key: "fixed_cost_ratio_warn", label: "고정비율 경고" },
  { key: "fixed_cost_ratio_critical", label: "고정비율 위험" },
  { key: "budget_warn_pct", label: "예산 경고" },
  { key: "budget_critical_pct", label: "예산 위험" },
  { key: "discretionary_ratio_warn", label: "재량지출 경고" },
  { key: "debt_ratio_warn", label: "부채비율 경고" },
  { key: "benchmark_food_warn_pct", label: "식비 가이드라인" },
  { key: "benchmark_housing_warn_pct", label: "주거/공과금 가이드라인" },
  { key: "benchmark_communication_warn_pct", label: "통신비 가이드라인" },
  { key: "benchmark_transport_warn_pct", label: "교통비 가이드라인" },
  { key: "benchmark_leisure_warn_pct", label: "여가/문화 가이드라인" },
  { key: "benchmark_healthcare_warn_pct", label: "의료/건강 가이드라인" },
  { key: "benchmark_education_warn_pct", label: "교육 가이드라인" },
  { key: "benchmark_insurance_warn_pct", label: "보험 가이드라인" },
  { key: "variable_trend_flag_pct", label: "변동지출 증가 알림(3개월 평균 대비 +%)" },
  { key: "goal_pace_info_pct", label: "목표 페이스 달성" },
  { key: "goal_pace_critical_pct", label: "목표 페이스 위험" },
  { key: "savings_execution_warn_pct", label: "남은 돈 저축 경고" },
  { key: "savings_execution_critical_pct", label: "남은 돈 저축 위험" },
  { key: "emergency_fund_min_months", label: "비상금 최소(개월)" },
  { key: "emergency_fund_target_months", label: "비상금 목표(개월)" },
];

/** 배우자에게 알리는 "평소보다 큰 지출" 기준 — %가 아니라 배수·원이라 칸을 따로 둔다. */
const BIG_EXPENSE_FIELDS: { key: keyof CoachingThresholdsOut; label: string }[] = [
  { key: "big_expense_multiplier", label: "평소(최근 6개월 중간값)의 몇 배" },
  { key: "big_expense_min_amount", label: "최소 금액(원)" },
  { key: "big_expense_no_history_amount", label: "기록이 적은 카테고리는 이 금액부터(원, 0이면 끔)" },
];

/** 임계값으로 상태(ok/warn/critical)를 계산하는 응답 — 대시보드·연간 리포트 벤치마크(routers/reports.py)와
 * 계획 화면의 예산 대비 실적(category_budgets)·저축·투자 상품 계획 대비 실적까지. */
const COACHING_THRESHOLD_KEYS = [
  QUERY_KEYS.settings,
  QUERY_KEYS.dashboardAll,
  QUERY_KEYS.dashboardBootstrap,
  QUERY_KEYS.yearlyReportAll,
  QUERY_KEYS.cashflowPlanAll,
  QUERY_KEYS.annualPlanAll,
  QUERY_KEYS.savingsProducts,
];

export default function CoachingThresholdsSection({ thresholds }: { thresholds: CoachingThresholdsOut }) {
  const queryClient = useQueryClient();
  const [thresholdEdits, setThresholdEdits] = useState<Partial<ThresholdDraft>>({});
  const [activePresetKey, setActivePresetKey] = useState<string | null>(null);
  const hasEdits = Object.keys(thresholdEdits).length > 0;
  const draft: ThresholdDraft = { ...thresholds, ...thresholdEdits };
  const errors = hasEdits ? coachingThresholdErrors(draft) : [];

  const thresholdsMutation = useMutation({
    mutationFn: setCoachingThresholds,
    onSuccess: () => {
      invalidateKeys(queryClient, COACHING_THRESHOLD_KEYS);
      setThresholdEdits({});
      setActivePresetKey(null);
      toast("코칭 임계값을 저장했습니다.", "success");
    },
  });

  return (
    // "고급"은 자주 안 쓰는 것만 — 메뉴에 없는 카테고리 관리·거래 데이터의 유일한 진입점도 여기다
    // (예전 "바로가기" 카드의 나머지 링크는 다른 화면과 중복이라 뺐다).
    <SettingsSectionCard title="고급">
      <div className="space-y-1">
        <SettingsLinkRow to={ROUTES.categories} label="카테고리 관리" hint="고정·변동·비정기지출 카테고리 추가/수정" />
        <SettingsLinkRow to={ROUTES.transactionImport} label="거래 데이터" hint="CSV 가져오기 / 내보내기" />
      </div>
      <CollapsibleGroup
        header={<span className="text-sm font-semibold text-gray-700 dark:text-gray-300">코칭 민감도</span>}
        defaultOpen={false}
      >
        <p className="text-xs text-gray-500 dark:text-gray-400">
          홈 코칭이 뜨는 기준이에요(비상금만 개월, 큰 지출 알림은 배수·원, 나머지는 %). 프리셋을 고르거나 항목별로 조정하세요.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {COACHING_THRESHOLD_PRESETS.map((preset) => (
            <Button
              key={preset.key}
              type="button"
              variant={activePresetKey === preset.key ? "primary" : "secondary"}
              size="sm"
              aria-pressed={activePresetKey === preset.key}
              onClick={() => {
                // 프리셋에 없는 칸(목표 페이스·비상금 개월 등)은 고친 값을 그대로 둔다.
                setThresholdEdits((prev) => ({ ...prev, ...preset.values }));
                setActivePresetKey(preset.key);
              }}
            >
              {preset.label}
            </Button>
          ))}
        </div>

        {/* 한 단계 더 접던 "직접 조정"을 펼쳐 둔다 — 프리셋을 눌러도 값이 바뀌는 게 보이도록. 모바일은 1열. */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {THRESHOLD_FIELDS.map(({ key, label }) => (
            <FormInput
              key={key}
              label={label}
              type="number"
              inputMode="numeric"
              min={MONTH_THRESHOLD_KEYS.includes(key) ? MONTH_RANGE.min : 0}
              max={MONTH_THRESHOLD_KEYS.includes(key) ? MONTH_RANGE.max : 100}
              step={1}
              value={draft[key]}
              onChange={(e) => {
                // 비운 칸은 ""로 둔다 — Number("")=0을 그대로 저장하면 기준이 0%가 된다.
                const raw = e.target.value;
                setThresholdEdits((prev) => ({ ...prev, [key]: raw === "" ? "" : Number(raw) }));
                setActivePresetKey(null);
              }}
            />
          ))}
        </div>
        <div className="space-y-2">
          <p className="text-sm font-medium text-gray-700 dark:text-gray-300">평소보다 큰 지출 알림</p>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            배우자가 직접 적은 지출이 그 카테고리에서 평소 한 번에 쓰던 돈의 몇 배 이상이고 최소 금액도 넘으면 알림함에
            알려요. 지난 기록이 5건이 안 되는 카테고리는 아래 금액 하나로만 봐요.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {BIG_EXPENSE_FIELDS.map(({ key, label }) => {
              const isAmount = BIG_EXPENSE_AMOUNT_KEYS.includes(key);
              return (
                <FormInput
                  key={key}
                  label={label}
                  type="number"
                  inputMode={isAmount ? "numeric" : "decimal"}
                  min={isAmount ? 0 : BIG_EXPENSE_MULTIPLIER_RANGE.min}
                  max={isAmount ? BIG_EXPENSE_AMOUNT_MAX : BIG_EXPENSE_MULTIPLIER_RANGE.max}
                  step={isAmount ? 10000 : 0.5}
                  value={draft[key]}
                  onChange={(e) => {
                    const raw = e.target.value;
                    setThresholdEdits((prev) => ({ ...prev, [key]: raw === "" ? "" : Number(raw) }));
                    setActivePresetKey(null);
                  }}
                />
              );
            })}
          </div>
        </div>
        {errors.length > 0 ? (
          <ul role="alert" className={`text-xs space-y-0.5 ${errorMessageTextClass()}`}>
            {errors.map((msg) => (
              <li key={msg}>{msg}</li>
            ))}
          </ul>
        ) : (
          hasEdits && <p className="text-xs text-gray-500 dark:text-gray-400">저장하면 적용돼요.</p>
        )}

        <Button
          size="sm"
          disabled={!hasEdits || errors.length > 0}
          loading={thresholdsMutation.isPending}
          onClick={() => thresholdsMutation.mutate(draft as CoachingThresholdsOut)}
        >
          저장
        </Button>
      </CollapsibleGroup>
    </SettingsSectionCard>
  );
}
