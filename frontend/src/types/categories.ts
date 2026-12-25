/** 카테고리 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export type CategoryType = "fixed" | "variable" | "irregular";

// app/constants/benchmark_groups.py의 BENCHMARK_GROUPS 키를 손으로 미러링.
export type BenchmarkGroup =
  | "food"
  | "housing"
  | "communication"
  | "transport"
  | "leisure"
  | "healthcare"
  | "education"
  | "insurance"
  | "other";

export interface CategoryOut {
  id: number;
  name: string;
  kind: "income" | "expense";
  type: CategoryType;
  color: string;
  is_active: boolean;
  is_discretionary: boolean;
  is_debt: boolean;
  is_savings: boolean;
  sort_order: number;
  benchmark_group: BenchmarkGroup | null;
  /** 지난달 남은 예산(넘쳤으면 모자란 만큼)을 이번 달 상한에 더한다 — 지출 카테고리만. */
  budget_rollover: boolean;
}

export interface CategoryCreateIn {
  name: string;
  kind: "income" | "expense";
  type: CategoryType;
  color: string;
  benchmark_group?: BenchmarkGroup | null;
  /** 생략하면 서버가 지금 값을 유지한다. */
  budget_rollover?: boolean | null;
}

export type CategoryUpdateIn = CategoryCreateIn;
