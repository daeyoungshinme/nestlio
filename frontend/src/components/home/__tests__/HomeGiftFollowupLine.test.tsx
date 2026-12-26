import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import HomeGiftFollowupLine from "@/components/home/HomeGiftFollowupLine";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { GiftPendingEventOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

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

afterEach(() => resetApiMock());

describe("HomeGiftFollowupLine", () => {
  it("links the latest past gift event to the ledger form, with what was exchanged so far", async () => {
    mockApi({ "GET /gifts/pending-events": [pending(), pending({ event_id: 2, date: "2026-07-05" })] });
    renderPage(<HomeGiftFollowupLine today="2026-07-15" />);

    const link = await screen.findByRole("link", { name: /어제 김민준 결혼식/ });
    expect(link).toHaveAttribute("href", "/gifts?from_event=3");
    expect(link).toHaveTextContent("김민준 · 받은 돈 100,000원 · 장부에 안 적은 경조사 1건 더");
    expect(link).toHaveTextContent("장부에 적기");
  });

  it("draws nothing when every gift event is in the ledger", async () => {
    mockApi({ "GET /gifts/pending-events": [] });
    const { container } = renderPage(<HomeGiftFollowupLine today="2026-07-15" />);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
  });
});
