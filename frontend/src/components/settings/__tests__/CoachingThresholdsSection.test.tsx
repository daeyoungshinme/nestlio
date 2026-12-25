import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { COACHING_THRESHOLD_PRESETS } from "@/constants/coachingPresets";
import { coachingThresholdErrors } from "@/components/settings/coachingThresholdErrors";

const setCoachingThresholds = vi.fn();
vi.mock("@/api/settings", () => ({ setCoachingThresholds: (p: unknown) => setCoachingThresholds(p) }));

const { default: CoachingThresholdsSection } = await import("@/components/settings/CoachingThresholdsSection");
const thresholds = {
  ...COACHING_THRESHOLD_PRESETS[0].values,
  variable_trend_flag_pct: 20,
  goal_pace_info_pct: 100,
  goal_pace_critical_pct: 70,
  savings_execution_warn_pct: 80,
  savings_execution_critical_pct: 50,
  emergency_fund_min_months: 3,
  emergency_fund_target_months: 6,
  big_expense_multiplier: 3,
  big_expense_min_amount: 100000,
  big_expense_no_history_amount: 500000,
};

describe("coachingThresholdErrors", () => {
  it("checks big-expense multiplier and won amounts outside the % range", () => {
    expect(coachingThresholdErrors({ ...thresholds, big_expense_min_amount: 300000 })).toEqual([]);
    expect(coachingThresholdErrors({ ...thresholds, big_expense_multiplier: 1 })).toEqual([
      "큰 지출 배수는 1.5~20배로 입력해 주세요.",
    ]);
    expect(coachingThresholdErrors({ ...thresholds, big_expense_no_history_amount: 100000001 })).toEqual([
      "큰 지출 금액은 0원~1억 원 사이 원 단위로 입력해 주세요.",
    ]);
  });

  it("accepts a preset as is", () => {
    for (const preset of COACHING_THRESHOLD_PRESETS)
      expect(coachingThresholdErrors({ ...thresholds, ...preset.values })).toEqual([]);
  });

  it("rejects empty fields and reversed warn/critical pairs", () => {
    expect(coachingThresholdErrors({ ...thresholds, budget_warn_pct: "" })).toEqual(["비어 있는 칸을 채워 주세요."]);
    expect(coachingThresholdErrors({ ...thresholds, savings_rate_warn: 5, savings_rate_critical: 10 })).toEqual([
      "저축률은(는) 경고 값이 위험 값보다 커야 합니다.",
    ]);
    expect(coachingThresholdErrors({ ...thresholds, budget_warn_pct: 100, budget_critical_pct: 100 })).toEqual([
      "예산은(는) 경고 값이 위험 값보다 작아야 합니다.",
    ]);
    expect(coachingThresholdErrors({ ...thresholds, goal_pace_info_pct: 60 })).toEqual([
      "목표 페이스은(는) 경고 값이 위험 값보다 커야 합니다.",
    ]);
  });

  it("checks emergency-fund months as whole months in 1~24 with min below target", () => {
    expect(coachingThresholdErrors({ ...thresholds, emergency_fund_target_months: 36 })).toEqual([
      "비상금 개월 수는 1~24 사이 정수로 입력해 주세요.",
    ]);
    expect(coachingThresholdErrors({ ...thresholds, emergency_fund_min_months: 6 })).toEqual([
      "비상금 개월은(는) 최소 값이 목표 값보다 작아야 합니다.",
    ]);
  });
});

// 칸을 비우면 Number("")=0으로 저장돼 기준이 0%가 되던 문제 — 빈 칸이면 저장을 막는다.
describe("CoachingThresholdsSection", () => {
  it("blocks saving while a field is empty", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <CoachingThresholdsSection thresholds={thresholds} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: /코칭 민감도/ }));
    fireEvent.change(screen.getByLabelText("예산 경고"), { target: { value: "" } });

    expect(screen.getByRole("alert")).toHaveTextContent("비어 있는 칸을 채워 주세요.");
    const save = screen.getByRole("button", { name: "저장" });
    expect(save).toBeDisabled();
    fireEvent.click(save);
    expect(setCoachingThresholds).not.toHaveBeenCalled();
  });

  it("keeps the edited non-preset fields when a preset is picked", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <CoachingThresholdsSection thresholds={thresholds} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: /코칭 민감도/ }));
    fireEvent.change(screen.getByLabelText("비상금 목표(개월)"), { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: COACHING_THRESHOLD_PRESETS[1].label }));

    expect(screen.getByLabelText("비상금 목표(개월)")).toHaveValue(4);
    expect(screen.getByLabelText("예산 경고")).toHaveValue(COACHING_THRESHOLD_PRESETS[1].values.budget_warn_pct);
  });
});
