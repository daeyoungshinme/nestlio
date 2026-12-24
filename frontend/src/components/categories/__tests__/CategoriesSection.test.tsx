import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CategoryOut } from "@/types";

const createCategory = vi.fn();
const updateCategory = vi.fn();
vi.mock("@/api/categories", () => ({
  createCategory: (...args: unknown[]) => createCategory(...args),
  updateCategory: (...args: unknown[]) => updateCategory(...args),
  deactivateCategory: vi.fn(),
}));

const FOOD: CategoryOut = {
  id: 3,
  name: "식비",
  kind: "expense",
  type: "variable",
  color: "#ff0000",
  benchmark_group: "food",
  is_active: true,
  is_savings: false,
  budget_rollover: false,
} as CategoryOut;

let categoriesResult: Record<string, unknown> = { data: [FOOD], isLoading: false };
vi.mock("@/hooks/useReferenceData", () => ({
  useCategories: () => categoriesResult,
}));

const { default: CategoriesSection } = await import("@/components/categories/CategoriesSection");

function renderSection() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <CategoriesSection />
    </QueryClientProvider>,
  );
}

describe("CategoriesSection", () => {
  beforeEach(() => {
    categoriesResult = { data: [FOOD], isLoading: false };
    createCategory.mockReset().mockResolvedValue({ ...FOOD, id: 9 });
    updateCategory.mockReset().mockResolvedValue(FOOD);
  });

  // 카테고리마다 카드였을 때 모바일에서 기본 15개가 한 화면 반을 넘었다 — 묶음마다 목록 하나, 카테고리는 그 안의 줄.
  it("묶음마다 목록 하나에 카테고리를 줄로 담는다", () => {
    const TRANSIT = { ...FOOD, id: 4, name: "교통", benchmark_group: null } as CategoryOut;
    const RENT = { ...FOOD, id: 5, name: "주거비", type: "fixed", benchmark_group: null } as CategoryOut;
    categoriesResult = { data: [FOOD, TRANSIT, RENT], isLoading: false };
    renderSection();
    const lists = screen.getAllByRole("list");
    expect(lists).toHaveLength(2);
    const variable = screen.getByRole("list", { name: "변동지출" });
    expect(within(variable).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      expect.stringContaining("식비"),
      expect.stringContaining("교통"),
    ]);
    expect(within(screen.getByRole("list", { name: "고정지출" })).getByText("주거비")).toBeInTheDocument();
  });

  it("추가 폼은 비어서 열리고, 표준 카테고리를 안 고르면 null로 보낸다", async () => {
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: /카테고리 추가/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/^이름/), { target: { value: "간식" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "추가" }));

    await waitFor(() => expect(createCategory).toHaveBeenCalled());
    expect(createCategory.mock.calls[0][0]).toEqual({
      name: "간식",
      kind: "expense",
      type: "variable",
      color: expect.any(String),
      benchmark_group: null,
      budget_rollover: false,
    });
  });

  it("수정 폼은 기존 값으로 채워지고 바꾼 값과 함께 저장한다", async () => {
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: /수정/ }));
    const dialog = screen.getByRole("dialog");
    const name = within(dialog).getByLabelText(/^이름/) as HTMLInputElement;
    expect(name.value).toBe("식비");
    fireEvent.change(name, { target: { value: "외식" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(updateCategory.mock.calls[0]).toEqual([
      3,
      { name: "외식", kind: "expense", type: "variable", color: "#ff0000", benchmark_group: "food", budget_rollover: false },
    ]);
  });

  it("예산 이월은 지출일 때만 보이고, 수입으로 바꾸면 꺼서 보낸다", async () => {
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: /수정/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByLabelText(/남은 예산을 다음 달로 넘기기/));
    fireEvent.change(within(dialog).getByLabelText("종류"), { target: { value: "income" } });
    expect(within(dialog).queryByLabelText(/남은 예산을 다음 달로 넘기기/)).not.toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(updateCategory.mock.calls[0][1]).toMatchObject({ kind: "income", budget_rollover: false });
  });

  it("예산 이월을 켜서 저장한다", async () => {
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: /수정/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByLabelText(/남은 예산을 다음 달로 넘기기/));
    fireEvent.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(updateCategory).toHaveBeenCalled());
    expect(updateCategory.mock.calls[0][1]).toMatchObject({ budget_rollover: true });
  });

  it("목록 조회가 실패하면 스켈레톤에 머물지 않고 다시 시도를 보여주며, 추가 버튼은 남는다", () => {
    const refetch = vi.fn();
    categoriesResult = { data: undefined, isLoading: false, isError: true, error: new Error("boom"), refetch };
    renderSection();

    fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(refetch).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /카테고리 추가/ })).toBeInTheDocument();
  });
});
