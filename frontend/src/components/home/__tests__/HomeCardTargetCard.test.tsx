import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClientMock, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import { cardTargetRemaining } from "@/utils/cardTarget";
import { daysLeftInMonth } from "@/utils/monthEnd";
import type { CardWithUsageOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: HomeCardTargetCard } = await import("@/components/home/HomeCardTargetCard");

const row = (id: number, name: string, target: string | null, spent: string) =>
  ({ card: { id, name, monthly_target: target }, spent_this_month: spent, spent_last_month: "0" }) as CardWithUsageOut;

beforeEach(() => {
  resetApiMock();
  apiClientMock.apiGet.mockClear();
});

describe("HomeCardTargetCard", () => {
  it("월말에 덜 채운 카드를 가장 조금 남은 것부터 한 줄로 보인다", async () => {
    mockApi({
      "GET /cards": [
        row(1, "많이 남은 카드", "500000", "100000"),
        row(2, "거의 채운 카드", "300000", "265000"),
        row(3, "채운 카드", "300000", "300000"),
        row(4, "실적 없는 카드", null, "0"),
      ],
    });
    renderPage(<HomeCardTargetCard today="2026-12-22" />, { route: "/" });

    expect(await screen.findByText("거의 채운 카드 35,000원 더 쓰면 채워요 외 1장")).toBeInTheDocument();
    expect(screen.getByText("카드 실적 · 10일 남음")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts?section=계좌");
  });

  it("월말 전에는 묻지 않고, 다 채웠으면 그리지 않는다", async () => {
    mockApi({ "GET /cards": [row(1, "카드", "300000", "300000")] });
    renderPage(<HomeCardTargetCard today="2026-12-21" />, { route: "/" });
    expect(apiClientMock.apiGet).not.toHaveBeenCalled();

    renderPage(<HomeCardTargetCard today="2026-12-31" />, { route: "/" });
    await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
    expect(screen.queryByRole("link")).toBeNull();
  });
});

it("말일까지 남은 날과 남은 실적을 센다", () => {
  expect([daysLeftInMonth("2026-12-31"), daysLeftInMonth("2028-02-01")]).toEqual([1, 29]);
  expect(cardTargetRemaining(row(1, "환불이 더 많은 달", "300000", "-5000"))).toBe(305000);
  expect(cardTargetRemaining(row(1, "실적 없음", null, "0"))).toBeNull();
});
