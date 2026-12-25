import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import AllowanceCard from "@/components/home/AllowanceCard";
import { fetchAllowanceStatus } from "@/api/dashboard";
import type { AllowanceStatusOut } from "@/types";

vi.mock("@/api/dashboard", () => ({ fetchAllowanceStatus: vi.fn() }));

function renderCard(rows: AllowanceStatusOut[]) {
  vi.mocked(fetchAllowanceStatus).mockResolvedValue(rows);
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <AllowanceCard meId="me" yearMonth="2026-11" />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AllowanceCard", () => {
  it("내 용돈을 먼저, 남은 돈·넘은 돈을 보여준다", async () => {
    renderCard([
      { user_id: "spouse", display_name: "지은", allowance: "300000", spent: "330000", remaining: "-30000", pct: 110, status: "critical" },
      { user_id: "me", display_name: "대영", allowance: "300000", spent: "120000", remaining: "180000", pct: 40, status: "ok" },
    ]);
    expect(await screen.findByText("각자 용돈")).toBeInTheDocument();
    const names = screen.getAllByText(/^(나|지은)$/).map((el) => el.textContent);
    expect(names).toEqual(["나", "지은"]);
    expect(fetchAllowanceStatus).toHaveBeenCalledWith("2026-11"); // 홈이 고정한 달
    expect(screen.getByText(/18만원 남았어요/)).toBeInTheDocument();
    expect(screen.getByText(/3만원 넘었어요/)).toBeInTheDocument();
  });

  it("월초에 환불만 들어와 순액이 음수면 '-'가 아니라 환불로, 비율은 0%로", async () => {
    renderCard([
      { user_id: "me", display_name: "대영", allowance: "300000", spent: "-30000", remaining: "330000", pct: -10, status: "ok" },
    ]);
    expect(await screen.findByText(/환불 3만원 \/ 30만원/)).toBeInTheDocument();
    expect(screen.getByText("0% 사용")).toBeInTheDocument();
    expect(screen.queryByText(/-3만원|-10%/)).not.toBeInTheDocument();
  });

  it("아무도 용돈을 안 정했으면 그리지 않는다", async () => {
    const { container } = renderCard([]);
    await vi.waitFor(() => expect(fetchAllowanceStatus).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("이월을 켠 사람은 지난달 이월을 한 줄로, 끈 사람은 없다", async () => {
    renderCard([
      { user_id: "me", display_name: "대영", allowance: "350000", base_allowance: "300000", carried: "50000", spent: "0", remaining: "350000", pct: 0, status: "ok" },
      { user_id: "spouse", display_name: "지은", allowance: "100000", base_allowance: "300000", carried: "-200000", spent: "0", remaining: "100000", pct: 0, status: "ok" },
    ]);
    expect(await screen.findByText("지난달 이월 +5만원")).toBeInTheDocument();
    expect(screen.getByText("지난달 이월 −20만원")).toBeInTheDocument();
  });
});
