import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomeCardsSection from "@/components/settings/HomeCardsSection";
import { setHomeCards } from "@/api/settings";
import { SETTINGS } from "@/test/fixtures";

vi.mock("@/api/settings", () => ({ setHomeCards: vi.fn() }));

function renderSection(hidden: Parameters<typeof HomeCardsSection>[0]["hidden"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <HomeCardsSection hidden={hidden} />
    </QueryClientProvider>,
  );
}

describe("HomeCardsSection", () => {
  beforeEach(() => {
    vi.mocked(setHomeCards).mockReset();
  });

  it("숨긴 카드는 꺼진 채로 보이고, 끄면 숨김 목록에 더해 저장한다", async () => {
    vi.mocked(setHomeCards).mockResolvedValue({ ...SETTINGS, home_hidden_cards: ["coaching", "todos"] });
    renderSection(["coaching"]);

    expect(screen.getByRole("switch", { name: /코칭 한마디/ })).toHaveAttribute("aria-checked", "false");
    const todos = screen.getByRole("switch", { name: /할일/ });
    expect(todos).toHaveAttribute("aria-checked", "true");

    fireEvent.click(todos);
    await waitFor(() => expect(setHomeCards).toHaveBeenCalled());
    expect(vi.mocked(setHomeCards).mock.calls[0][0]).toEqual(["coaching", "todos"]);
  });

  it("켜면 숨김 목록에서 뺀다", async () => {
    vi.mocked(setHomeCards).mockResolvedValue({ ...SETTINGS, home_hidden_cards: [] });
    renderSection(["coaching"]);

    fireEvent.click(screen.getByRole("switch", { name: /코칭 한마디/ }));
    await waitFor(() => expect(setHomeCards).toHaveBeenCalled());
    expect(vi.mocked(setHomeCards).mock.calls[0][0]).toEqual([]);
  });
});
