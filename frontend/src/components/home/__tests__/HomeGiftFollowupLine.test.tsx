import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import HomeGiftFollowupLine from "@/components/home/HomeGiftFollowupLine";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { GiftPendingEventOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const pending = (overrides: Partial<GiftPendingEventOut> = {}): GiftPendingEventOut => ({
  event_id: 3,
  title: "김민준 결혼식",
  date: "2026-07-14",
  person_name: "김민준",
  event_kind: "wedding",
  given_total: "0",
  received_total: "100000",
  ...overrides,
});

afterEach(() => {
  resetApiMock();
  toast.mockClear();
});

describe("HomeGiftFollowupLine", () => {
  it("links the latest past gift event to the ledger form, with what was exchanged so far", async () => {
    mockApi({ "GET /gifts/pending-events": [pending(), pending({ event_id: 2, date: "2026-07-05" })] });
    renderPage(<HomeGiftFollowupLine today="2026-07-15" />);

    const link = await screen.findByRole("link", { name: /어제 김민준 결혼식/ });
    expect(link).toHaveAttribute("href", "/gifts?from_event=3");
    expect(link).toHaveTextContent("김민준 · 받은 돈 100,000원 · 장부에 안 적은 경조사 1건 더");
    expect(link).toHaveTextContent("장부에 적기");
  });

  it("drops an event on 괜찮아요 and brings it back from the toast", async () => {
    const dismissed = new Set<number>();
    mockApi({
      "GET /gifts/pending-events": () =>
        [pending(), pending({ event_id: 2, title: "이서연 부친상", date: "2026-07-05" })].filter(
          (r) => !dismissed.has(r.event_id),
        ),
      "POST /gifts/pending-events/3/dismiss": () => {
        dismissed.add(3);
        return undefined;
      },
      "DELETE /gifts/pending-events/3/dismiss": () => {
        dismissed.delete(3);
        return undefined;
      },
    });
    renderPage(<HomeGiftFollowupLine today="2026-07-15" />);

    fireEvent.click(await screen.findByRole("button", { name: "김민준 결혼식 장부에 적지 않고 넘기기" }));

    expect(await screen.findByRole("link", { name: /이서연 부친상/ })).toBeInTheDocument();
    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "POST", url: "/gifts/pending-events/3/dismiss" }));
    expect(toast).toHaveBeenCalledWith(
      "김민준 결혼식 — 장부에 적지 않고 넘겼어요.",
      "success",
      expect.objectContaining({ label: "되돌리기" }),
    );

    act(() => toast.mock.calls[0][2].onClick());
    expect(await screen.findByRole("link", { name: /김민준 결혼식/ })).toBeInTheDocument();
    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "DELETE", url: "/gifts/pending-events/3/dismiss" }));
  });

  it("draws nothing when every gift event is in the ledger", async () => {
    mockApi({ "GET /gifts/pending-events": [] });
    const { container } = renderPage(<HomeGiftFollowupLine today="2026-07-15" />);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
  });
});
