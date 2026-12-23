import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ImportResultOut, RecurringOut } from "@/types";

const importTransactionsCsv = vi.fn();
const bulkDeleteTransactions = vi.fn();
vi.mock("@/api/transactions", () => ({
  importTransactionsCsv: (...args: unknown[]) => importTransactionsCsv(...args),
  bulkDeleteTransactions: (...args: unknown[]) => bulkDeleteTransactions(...args),
  fetchTransactionsCsv: vi.fn(),
}));
const skipNextRecurring = vi.fn();
vi.mock("@/api/recurring", () => ({
  skipNextRecurring: (...args: unknown[]) => skipNextRecurring(...args),
  unskipRecurring: vi.fn(),
  createRecurring: vi.fn(),
  updateRecurring: vi.fn(),
  deactivateRecurring: vi.fn(),
  reactivateRecurring: vi.fn(),
}));
let recurringItems: Partial<RecurringOut>[] = [];
vi.mock("@/hooks/useReferenceData", () => ({
  useRecurringAll: () => ({ data: { items: recurringItems, upcoming: [] } }),
  useCategories: () => ({ data: [{ id: 1, name: "식비", is_active: true }] }),
  useExpenseProjects: () => ({ data: [{ id: 1, name: "결혼 준비", is_active: true, items: [{ id: 10, name: "예식장" }] }] }),
}));

const { default: TransactionImportPage } = await import("@/pages/TransactionImportPage");

const RESULT: ImportResultOut = {
  created: 2,
  skipped: [],
  created_ids: [11, 12],
  auto_categorized: [],
  merged: [],
  unmatched_accounts: [],
  unmatched_owners: [],
  unmatched_cards: [],
  unmatched_project_items: [],
  updated: 0,
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <TransactionImportPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return container;
}

function upload(container: HTMLElement, name = "tx.csv") {
  const input = container.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(["날짜,구분\n"], name, { type: "text/csv" })] } });
  fireEvent.click(screen.getByRole("button", { name: "업로드" }));
}

beforeEach(() => {
  vi.clearAllMocks();
});

// 분할(PR K·M) 전 안전망 — CSV 업로드·결과·되돌리기 흐름을 고정한다.
describe("TransactionImportPage", () => {
  it("uploads the chosen file with the fallback category and shows the result", async () => {
    importTransactionsCsv.mockResolvedValue(RESULT);
    const container = renderPage();

    fireEvent.change(screen.getByLabelText("메모로도 못 찾은 지출은"), { target: { value: "1" } });
    upload(container);

    expect(await screen.findByText(/2건 생성됨/)).toBeInTheDocument();
    expect(importTransactionsCsv.mock.calls[0][0]).toBeInstanceOf(File);
    expect(importTransactionsCsv.mock.calls[0][1]).toBe(1);
  });

  it("offers to skip the recurring occurrence an imported row already covers", async () => {
    const covered = { name: "월세", due_date: "2026-08-15", transaction_date: "2026-08-13", description: "김임대", amount: "800000.00" };
    recurringItems = [
      { id: 7, is_active: true, next_due_date: "2026-08-15", skipped_due_date: null },
      { id: 8, is_active: true, next_due_date: "2026-09-15", skipped_due_date: "2026-08-15" },
    ];
    importTransactionsCsv.mockResolvedValue({
      ...RESULT,
      upcoming_recurring: [
        { ...covered, recurring_id: 7 },
        // 주말·공휴일로 옮겨 적히는 회차는 옮긴 날로 보인다
        { ...covered, recurring_id: 8, name: "관리비", post_date: "2026-08-18" },
      ],
    });
    skipNextRecurring.mockResolvedValue({ id: 7, is_active: true, next_due_date: "2026-09-15" });
    upload(renderPage());

    expect(await screen.findByText("월세 · 2026.08.15 예정")).toBeInTheDocument();
    expect(screen.getByText("관리비 · 2026.08.18 예정")).toBeInTheDocument();
    expect(screen.getByText("건너뛰었어요")).toBeInTheDocument(); // 관리비는 이미 넘긴 회차
    expect(screen.queryByRole("button", { name: "관리비 이번 회차 건너뛰기" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "월세 이번 회차 건너뛰기" }));
    await waitFor(() => expect(skipNextRecurring).toHaveBeenCalledWith(7, { due_date: "2026-08-15" }));
  });

  it("sends the chosen project item and says where unmatched names went", async () => {
    importTransactionsCsv.mockResolvedValue({ ...RESULT, unmatched_project_items: ["결혼 › 폐백"] });
    const container = renderPage();

    fireEvent.change(screen.getByLabelText("이 파일의 지출을 묶을 항목"), { target: { value: "10" } });
    upload(container);

    expect(await screen.findByText(/고른 항목에 넣었어요: 결혼 › 폐백/)).toBeInTheDocument();
    expect(importTransactionsCsv.mock.calls[0][2]).toBe(10);
  });

  it("undoes the imported rows after confirmation", async () => {
    importTransactionsCsv.mockResolvedValue(RESULT);
    bulkDeleteTransactions.mockResolvedValue({ deleted: 2, failed: [], refunds_deleted: 0 });
    const container = renderPage();
    upload(container);

    fireEvent.click(await screen.findByRole("button", { name: "방금 가져온 2건 되돌리기" }));
    fireEvent.click(await screen.findByRole("button", { name: "되돌리기" }));

    await waitFor(() => expect(bulkDeleteTransactions).toHaveBeenCalledWith([11, 12]));
    await waitFor(() => expect(screen.queryByText(/2건 생성됨/)).not.toBeInTheDocument());
  });

  it("says that fields filled into existing rows stay after undo", async () => {
    importTransactionsCsv.mockResolvedValue({ ...RESULT, updated: 3 });
    const container = renderPage();
    upload(container);

    fireEvent.click(await screen.findByRole("button", { name: "방금 가져온 2건 되돌리기" }));
    expect(await screen.findByText(/이미 있던 거래 3건에 채운 내용은 그대로 남아요/)).toBeInTheDocument();
  });

  it("keeps the result so undo can be retried when it fails midway", async () => {
    importTransactionsCsv.mockResolvedValue(RESULT);
    bulkDeleteTransactions.mockRejectedValue(new Error("network"));
    const container = renderPage();
    upload(container);

    fireEvent.click(await screen.findByRole("button", { name: "방금 가져온 2건 되돌리기" }));
    fireEvent.click(await screen.findByRole("button", { name: "되돌리기" }));

    await waitFor(() => expect(screen.queryByRole("button", { name: "되돌리기" })).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "방금 가져온 2건 되돌리기" })).toBeInTheDocument();
  });

  it("clears the previous result when a later upload fails", async () => {
    importTransactionsCsv.mockResolvedValueOnce(RESULT).mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 422, data: { detail: "CSV 형식이 올바르지 않습니다." } },
    });
    const container = renderPage();
    upload(container);
    await screen.findByText(/2건 생성됨/);

    upload(container, "broken.csv");

    expect(await screen.findByText("CSV 형식이 올바르지 않습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /되돌리기/ })).not.toBeInTheDocument();
  });
});
