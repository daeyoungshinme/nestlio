import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { DeletedTransactionOut } from "@/types";

const fetchDeletedTransactions = vi.fn();
const restoreDeletedTransaction = vi.fn();
vi.mock("@/api/transactions", () => ({
  fetchDeletedTransactions: () => fetchDeletedTransactions(),
  restoreDeletedTransaction: (...args: unknown[]) => restoreDeletedTransaction(...args),
}));
const fetchHouseholdExport = vi.fn();
vi.mock("@/api/settings", () => ({
  fetchHouseholdExport: () => fetchHouseholdExport(),
  fetchJobStatus: () =>
    Promise.resolve([
      {
        job_name: "weekly-backup",
        last_started_at: null,
        last_succeeded_at: "2026-08-10T03:00:00",
        last_failed_at: "2026-08-17T03:00:00",
        last_error: "BackupStorageError",
        consecutive_failures: 3,
      },
    ]),
  fetchErrorEvents: () => fetchErrorEvents(),
}));
const fetchErrorEvents = vi.fn();
const triggerBlobDownload = vi.fn();
vi.mock("@/utils/download", () => ({ triggerBlobDownload: (...args: unknown[]) => triggerBlobDownload(...args) }));
vi.mock("@/utils/toast", () => ({ toast: vi.fn() }));

const { default: DataSafetySection } = await import("@/components/settings/DataSafetySection");

const row: DeletedTransactionOut = {
  id: 7,
  deleted_at: "2026-08-10T12:00:00",
  deleted_by_name: "배우자",
  transaction_date: "2026-08-03",
  type: "expense",
  amount: "12000.00",
  description: "점심",
  category_name: "식비",
};

function renderSection() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DataSafetySection />
    </QueryClientProvider>,
  );
}

describe("DataSafetySection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchErrorEvents.mockResolvedValue([]);
  });

  it("지운 거래가 많으면 다섯 건만 보이고 나머지는 펼친다", async () => {
    fetchDeletedTransactions.mockResolvedValue(
      Array.from({ length: 8 }, (_, i) => ({ ...row, id: i + 1, description: `지출${i + 1}` })),
    );
    renderSection();
    expect(await screen.findByRole("button", { name: "지출5 되돌리기" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "지출6 되돌리기" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "3건 더 보기" }));
    expect(screen.getByRole("button", { name: "지출8 되돌리기" })).toBeInTheDocument();
  });

  it("최근 삭제한 거래를 보여 주고 되돌리기를 누르면 그 거래를 되살린다", async () => {
    fetchDeletedTransactions.mockResolvedValue([row]);
    restoreDeletedTransaction.mockResolvedValue({ transaction: { id: 7 }, warnings: [] });
    renderSection();

    expect(await screen.findByText("점심 · -12,000원")).toBeInTheDocument(); // 가계부 목록과 같은 부호
    expect(screen.getByText(/2026\.08\.10 배우자님이 삭제/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "점심 되돌리기" }));

    await waitFor(() => expect(restoreDeletedTransaction.mock.calls[0]?.[0]).toBe(7));
  });

  it("지운 거래가 없으면 안내 문구, 내려받기는 JSON 파일로 저장한다", async () => {
    fetchDeletedTransactions.mockResolvedValue([]);
    const blob = new Blob(["{}"], { type: "application/json" });
    fetchHouseholdExport.mockResolvedValue(blob);
    renderSection();

    expect(await screen.findByText("최근 30일 안에 지운 거래가 없어요.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "전체 데이터 내려받기" }));

    await waitFor(() => expect(triggerBlobDownload).toHaveBeenCalledWith(blob, expect.stringMatching(/^nestlio-backup-\d{8}\.json$/)));
  });
});

describe("JobStatusList", () => {
  it("작업별 마지막 성공과, 성공보다 나중의 실패를 보여 준다", async () => {
    fetchDeletedTransactions.mockResolvedValue([]);
    renderSection();

    expect(await screen.findByText("자동 백업 (월 3시)")).toBeInTheDocument();
    expect(screen.getByText(/성공$/)).toBeInTheDocument();
    expect(screen.getByText(/실패 \(연속 3번\)$/)).toBeInTheDocument();
  });
});

describe("ErrorEventList", () => {
  it("오류가 없으면 안내 문구를 보여 준다", async () => {
    fetchDeletedTransactions.mockResolvedValue([]);
    fetchErrorEvents.mockResolvedValue([]);
    renderSection();

    expect(await screen.findByText("최근 90일 동안 난 오류가 없어요.")).toBeInTheDocument();
  });

  it("자동 작업은 화면 이름으로, API 경로는 접두사를 떼고, 반복 횟수와 함께 보여 준다", async () => {
    fetchDeletedTransactions.mockResolvedValue([]);
    const base = { last_request_id: null, first_seen_at: "2026-08-10T03:00:00", last_seen_at: "2026-08-17T03:00:00" };
    fetchErrorEvents.mockResolvedValue([
      { ...base, id: 1, source: "job:weekly-backup", error_type: "BackupStorageError", last_message: "400", count: 3 },
      { ...base, id: 2, source: "GET /api/v1/transactions/{tx_id}", error_type: "KeyError", last_message: "", count: 1 },
    ]);
    renderSection();

    expect(await screen.findByText("자동 작업 · 자동 백업 (월 3시)")).toBeInTheDocument();
    expect(screen.getByText("GET /transactions/{tx_id}")).toBeInTheDocument();
    expect(screen.getByText("BackupStorageError — 400")).toBeInTheDocument();
    expect(screen.getByText(/· 3번$/)).toBeInTheDocument();
    expect(screen.getByText("KeyError")).toBeInTheDocument();
  });
});
