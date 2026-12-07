import { act, fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, Link, RouterProvider } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PAGE_TITLE_ID } from "@/constants/layout";

vi.mock("@/components/layout/Sidebar", () => ({ default: () => null }));
vi.mock("@/components/layout/BottomNav", () => ({ default: () => null }));
vi.mock("@/components/layout/Header", () => ({
  default: () => (
    <h1 id={PAGE_TITLE_ID} tabIndex={-1}>
      제목
    </h1>
  ),
}));

const { default: AppLayout } = await import("@/components/layout/AppLayout");

function renderLayout() {
  const router = createMemoryRouter(
    [
      {
        element: <AppLayout />,
        children: [
          { path: "/", element: <Link to="/plan">계획으로</Link> },
          { path: "/plan", element: <Link to="/plan?view=연간">연간</Link> },
        ],
      },
    ],
    { initialEntries: ["/"] },
  );
  render(<RouterProvider router={router} />);
  return { router, main: screen.getByRole("main") };
}

describe("AppLayout", () => {
  afterEach(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, value: true });
  });

  it("새 화면으로 가면 맨 위에서 시작하고 제목에 포커스를 둔다", () => {
    const { main } = renderLayout();
    main.scrollTop = 500;

    fireEvent.click(screen.getByRole("link", { name: "계획으로" }));

    expect(main.scrollTop).toBe(0);
    expect(document.activeElement?.id).toBe(PAGE_TITLE_ID);
  });

  it("같은 화면의 쿼리만 바뀌거나 뒤로가기면 스크롤을 그대로 둔다", async () => {
    const { router, main } = renderLayout();
    fireEvent.click(screen.getByRole("link", { name: "계획으로" }));
    main.scrollTop = 300;

    fireEvent.click(screen.getByRole("link", { name: "연간" }));
    expect(main.scrollTop).toBe(300);

    await act(() => router.navigate(-1));
    await act(() => router.navigate(-1));
    expect(main.scrollTop).toBe(300);
  });

  it("오프라인이면 서버 깨우기 대신 오프라인 안내를 띄운다", () => {
    renderLayout();
    expect(screen.queryByText(/인터넷에 연결되어 있지 않아요/)).toBeNull();

    act(() => {
      Object.defineProperty(navigator, "onLine", { configurable: true, value: false });
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent("인터넷에 연결되어 있지 않아요");

    act(() => {
      Object.defineProperty(navigator, "onLine", { configurable: true, value: true });
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.queryByText(/인터넷에 연결되어 있지 않아요/)).toBeNull();
  });
});
