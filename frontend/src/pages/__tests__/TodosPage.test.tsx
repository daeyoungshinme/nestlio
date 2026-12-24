import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TodoOut, UserOut } from "@/types";
import { currentDateIso, shiftDateIso } from "@/utils/date";

const me = { id: "me", display_name: "민수" } as UserOut;
const partner = { id: "partner", display_name: "지영" } as UserOut;

const fetchTodos = vi.fn();
const completeTodo = vi.fn();
vi.mock("@/api/todos", () => ({
  fetchTodos: (...args: unknown[]) => fetchTodos(...args),
  completeTodo: (...args: unknown[]) => completeTodo(...args),
  createTodo: vi.fn(),
  updateTodo: vi.fn(),
  deleteTodo: vi.fn(),
}));
vi.mock("@/hooks/useScrollFadeMask", () => ({ useScrollFadeMask: () => ({ ref: { current: null }, style: {} }) }));
vi.mock("@/hooks/useReferenceData", () => ({
  useUsers: () => ({ data: [me, partner] }),
  useMe: () => ({ data: me }),
}));

const { default: TodosPage } = await import("@/pages/TodosPage");

function todo(overrides: Partial<TodoOut>): TodoOut {
  return {
    id: 1,
    title: "할일",
    memo: null,
    due_date: null,
    frequency: "once",
    creator: me,
    assignee: null,
    each_completes: false,
    completions: [],
    priority: "normal",
    completed_at: null,
    completer: null,
    created_at: "2026-07-01T09:00:00",
    ...overrides,
  };
}

function renderPage(entry = "/todos") {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[entry]}>
        <TodosPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("TodosPage", () => {
  beforeEach(() => {
    fetchTodos.mockReset();
    completeTodo.mockReset();
  });

  it("담당 필터는 나·배우자·공동을 나눠 보여준다", async () => {
    fetchTodos.mockResolvedValue([
      todo({ id: 1, title: "내 할일", assignee: me }),
      todo({ id: 2, title: "배우자 할일", assignee: partner }),
      todo({ id: 3, title: "공동 할일" }),
    ]);
    renderPage();
    await screen.findByText("내 할일");
    expect(fetchTodos).toHaveBeenCalledWith("open");

    fireEvent.click(screen.getByRole("tab", { name: "나" }));
    expect(screen.getByText("내 할일")).toBeInTheDocument();
    expect(screen.queryByText("배우자 할일")).not.toBeInTheDocument();
    expect(screen.queryByText("공동 할일")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "배우자" }));
    expect(screen.queryByText("내 할일")).not.toBeInTheDocument();
    expect(screen.getByText("배우자 할일")).toBeInTheDocument();
    expect(screen.queryByText("공동 할일")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "공동" }));
    expect(screen.queryByText("내 할일")).not.toBeInTheDocument();
    expect(screen.queryByText("배우자 할일")).not.toBeInTheDocument();
    expect(screen.getByText("공동 할일")).toBeInTheDocument();
  });

  it("담당 필터 결과가 비면 필터를 반영한 빈 상태를 보여준다", async () => {
    fetchTodos.mockResolvedValue([todo({ id: 1, title: "공동 할일" })]);
    renderPage();
    await screen.findByText("공동 할일");

    fireEvent.click(screen.getByRole("tab", { name: "배우자" }));
    expect(screen.getByText("배우자 담당 할일이 없어요")).toBeInTheDocument();
  });

  it("완료 탭은 완료 목록을 불러오고 완료한 사람을 보여준다", async () => {
    fetchTodos.mockResolvedValue([
      todo({ title: "끝난 일", assignee: me, completed_at: "2026-07-02T09:00:00", completer: partner }),
    ]);
    renderPage("/todos?tab=완료");

    expect(await screen.findByText(/지영 완료 2026\.07\.02/)).toBeInTheDocument();
    expect(fetchTodos).toHaveBeenCalledWith("done");
  });

  it("완료 탭은 완료한 달별로 묶고 가장 최근 달만 펼친다", async () => {
    fetchTodos.mockResolvedValue([
      todo({ id: 1, title: "12월 일", completed_at: "2026-12-20T09:00:00", completer: me }),
      todo({ id: 2, title: "12월 다른 일", completed_at: "2026-12-02T09:00:00", completer: me }),
      todo({ id: 3, title: "11월 일", completed_at: "2026-11-15T09:00:00", completer: me }),
    ]);
    renderPage("/todos?tab=완료");

    expect(await screen.findByRole("button", { name: /2026년 12월\s*2개/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("12월 다른 일")).toBeInTheDocument();
    const november = screen.getByRole("button", { name: /2026년 11월\s*1개/ });
    expect(november).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("11월 일")).toBeNull();
    fireEvent.click(november);
    expect(screen.getByText("11월 일")).toBeInTheDocument();
  });

  it("각자 완료 할일은 진행 상황을 보여주고 내 몫 기준으로 체크한다", async () => {
    fetchTodos.mockResolvedValue([
      todo({
        id: 9,
        title: "건강검진",
        each_completes: true,
        completions: [{ user: partner, completed_at: "2026-07-01T09:00:00" }],
      }),
    ]);
    completeTodo.mockResolvedValue(todo({ id: 9 }));
    renderPage();

    expect(await screen.findByText(/민수 대기 · 지영 완료/)).toBeInTheDocument();
    const box = screen.getByLabelText("건강검진 완료 처리");
    expect(box).not.toBeChecked();

    fireEvent.click(box);
    await waitFor(() => expect(completeTodo).toHaveBeenCalledWith(9, true));
  });

  it("나 탭에 각자 완료 할일이 내 차례로 나온다", async () => {
    fetchTodos.mockResolvedValue([
      todo({ id: 1, title: "내 할일", assignee: me }),
      todo({ id: 2, title: "건강검진", each_completes: true }),
      todo({ id: 3, title: "공동 할일" }),
    ]);
    renderPage();
    await screen.findByText("내 할일");

    fireEvent.click(screen.getByRole("tab", { name: "나" }));
    expect(screen.getByText("건강검진")).toBeInTheDocument();
    expect(screen.getByText("내 차례")).toBeInTheDocument();
    expect(screen.queryByText("공동 할일")).not.toBeInTheDocument();
  });

  it("진행 중은 긴급 → 기한 지남·임박 → 우선순위 순으로 위에 보인다", async () => {
    const today = currentDateIso();
    fetchTodos.mockResolvedValue([
      todo({ id: 1, title: "여유", due_date: shiftDateIso(today, 10) }),
      todo({ id: 2, title: "높음", due_date: shiftDateIso(today, 20), priority: "high" }),
      todo({ id: 3, title: "임박", due_date: shiftDateIso(today, 2) }),
      todo({ id: 4, title: "지남", due_date: shiftDateIso(today, -1) }),
      todo({ id: 5, title: "급한 일", priority: "urgent" }),
    ]);
    renderPage();
    await screen.findByText("여유");

    const titles = screen.getAllByLabelText(/완료 처리$/).map((el) => el.getAttribute("aria-label"));
    expect(titles).toEqual(["급한 일 완료 처리", "지남 완료 처리", "임박 완료 처리", "높음 완료 처리", "여유 완료 처리"]);
    expect(screen.getByText("긴급")).toBeInTheDocument();
    expect(screen.getAllByText("높음")).toHaveLength(2);
    expect(screen.getByText("기한 지남")).toBeInTheDocument();
    expect(screen.getByText("D-2")).toBeInTheDocument();
  });

  it("체크하면 완료 요청을 보낸다", async () => {
    fetchTodos.mockResolvedValue([todo({ id: 7, title: "분리수거" })]);
    completeTodo.mockResolvedValue(todo({ id: 7 }));
    renderPage();

    fireEvent.click(await screen.findByLabelText("분리수거 완료 처리"));

    await waitFor(() => expect(completeTodo).toHaveBeenCalledWith(7, true));
  });

  it("메모가 있으면 줄 아래에 보인다", async () => {
    fetchTodos.mockResolvedValue([todo({ id: 8, title: "택배 반품", memo: "편의점 접수, 영수증 챙기기" })]);
    renderPage();
    expect(await screen.findByText("편의점 접수, 영수증 챙기기")).toBeInTheDocument();
  });

  it("진행 중인 반복 할일을 지우면 다음 회차도 생기지 않는다고 알린다", async () => {
    fetchTodos.mockResolvedValue([
      todo({ id: 9, title: "분리수거", due_date: "2026-07-10", frequency: "weekly" }),
      todo({ id: 10, title: "세금 신고" }),
    ]);
    renderPage();
    await screen.findByText("분리수거");
    const deleteButtons = screen.getAllByRole("button", { name: "삭제" });

    fireEvent.click(deleteButtons[0]);
    expect(await screen.findByText(/반복 할일이라 다음 회차도 더 생기지 않아요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "취소" }));

    fireEvent.click(deleteButtons[1]);
    expect(await screen.findByText(/"세금 신고" 할일을 삭제할까요\?/)).toBeInTheDocument();
    expect(screen.queryByText(/다음 회차도/)).not.toBeInTheDocument();
  });
});
