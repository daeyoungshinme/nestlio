import { beforeEach, describe, expect, it, vi } from "vitest";

const apiPost = vi.hoisted(() => vi.fn());
vi.mock("@/api/client", () => ({ api: {}, apiDelete: vi.fn(), apiGet: vi.fn(), apiPost, apiPut: vi.fn() }));

const { bulkDeleteTransactions } = await import("@/api/transactions");

beforeEach(() => {
  apiPost.mockReset();
});

// 서버는 한 요청에 500개까지만 받는다 — 한 번에 보내면 500건 넘는 CSV 가져오기는 되돌리기가 늘 422였다.
describe("bulkDeleteTransactions", () => {
  const ids = Array.from({ length: 501 }, (_, i) => i + 1);

  it("splits ids by the server limit and adds up the results", async () => {
    apiPost
      .mockResolvedValueOnce({ deleted: 499, failed: [3], refunds_deleted: 2 })
      .mockResolvedValueOnce({ deleted: 0, failed: [501], refunds_deleted: 1 });

    expect(await bulkDeleteTransactions(ids)).toEqual({ deleted: 499, failed: [3, 501], refunds_deleted: 3 });
    expect(apiPost.mock.calls.map(([, body]) => body.ids.length)).toEqual([500, 1]);
  });

  it("rejects and stops when a chunk fails", async () => {
    apiPost.mockRejectedValueOnce(new Error("network"));

    await expect(bulkDeleteTransactions(ids)).rejects.toThrow("network");
    expect(apiPost).toHaveBeenCalledTimes(1);
  });
});
