import { fireEvent, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { TransactionOut, TransactionQuestionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.hoisted(() => vi.fn());
vi.mock("@/utils/toast", () => ({ toast }));

const { default: TransactionQuestionModal } = await import("@/components/transactions/TransactionQuestionModal");
const { default: TransactionQuestionsCard } = await import("@/components/transactions/TransactionQuestionsCard");

const TX = {
  id: 7,
  type: "expense",
  amount: "52000",
  transaction_date: "2026-12-03",
  description: "마트",
  category: { id: 1, name: "식비", type: "variable", color: "#f00", is_active: true, is_savings: false },
} as TransactionOut;

function question(overrides: Partial<TransactionQuestionOut> = {}): TransactionQuestionOut {
  return {
    id: 12,
    transaction_id: 7,
    asked_by_id: PARTNER.id,
    asked_by_name: PARTNER.display_name,
    body: "이거 뭐야?",
    answer: null,
    answered_by_id: null,
    answered_by_name: null,
    created_at: "2026-12-04T09:00:00",
    answered_at: null,
    resolved_at: null,
    transaction: {
      id: 7,
      transaction_date: "2026-12-03",
      type: "expense",
      amount: "52000",
      description: "마트",
      category_name: "식비",
    },
    ...overrides,
  };
}

beforeEach(() => {
  resetApiMock();
  toast.mockClear();
});

describe("TransactionQuestionModal", () => {
  it("질문이 없는 거래는 예시를 골라 물어본다", async () => {
    const onClose = vi.fn();
    mockApi({ "GET /transactions/7/question": null, "POST /transactions/7/question": question({ asked_by_id: ME.id }) });
    renderPage(<TransactionQuestionModal target={{ transaction: TX }} meId={ME.id} onClose={onClose} />);

    expect(await screen.findByText("12/3 마트 52,000원")).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "물어보기" });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "공통으로 할까?" }));
    expect(screen.getByLabelText("물어볼 말")).toHaveValue("공통으로 할까?");
    fireEvent.click(submit);

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(apiWrites).toEqual([{ method: "POST", url: "/transactions/7/question", data: { body: "공통으로 할까?" } }]);
    expect(toast).toHaveBeenCalledWith(expect.stringContaining("물어봤어요"), "success");
  });

  it("알림함에서 거래 id로 열면 거래를 받아 묻는 칸을 보인다", async () => {
    mockApi({ "GET /transactions/7": TX, "GET /transactions/7/question": null });
    renderPage(<TransactionQuestionModal target={{ transactionId: 7 }} meId={ME.id} onClose={vi.fn()} />);

    expect(await screen.findByText("12/3 마트 52,000원")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "물어보기" })).toBeInTheDocument();
  });

  it("거래 id로 연 거래가 지워졌으면 서버 문구로 알린다", async () => {
    mockApi({ "GET /transactions/9": httpError(404, "거래 내역을 찾을 수 없습니다.") });
    renderPage(<TransactionQuestionModal target={{ transactionId: 9 }} meId={ME.id} onClose={vi.fn()} />);

    expect(await screen.findByText("거래 내역을 찾을 수 없습니다.")).toBeInTheDocument();
  });

  it("거래 id로 연 거래에 열린 질문이 있으면 대화와 그날 가계부 링크를 보인다", async () => {
    mockApi({ "GET /transactions/7": TX, "GET /transactions/7/question": question() });
    renderPage(<TransactionQuestionModal target={{ transactionId: 7 }} meId={ME.id} onClose={vi.fn()} />);

    expect(await screen.findByText("이거 뭐야?")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "그날 가계부 보기" })).toHaveAttribute("href", "/transactions?date=2026-12-03");
  });

  it("지난번에 해결한 질문이 있으면 함께 보이고 새로 물을 수 있다", async () => {
    mockApi({
      "GET /transactions/7/question": question({ answer: "회식비", answered_by_id: ME.id, answered_by_name: ME.display_name, resolved_at: "2026-12-05T10:00:00" }),
    });
    renderPage(<TransactionQuestionModal target={{ transaction: TX }} meId={ME.id} onClose={vi.fn()} />);

    expect(await screen.findByText("지난번에 물어본 것 · 해결함")).toBeInTheDocument();
    expect(screen.getByText("회식비")).toBeInTheDocument();
    expect(screen.getByLabelText("물어볼 말")).toBeInTheDocument();
  });

  it("배우자가 물은 질문에 답하고, 해결할 수 있다", async () => {
    const onClose = vi.fn();
    mockApi({
      "GET /transactions/questions/12": question(),
      "POST /transactions/questions/12/answer": question({ answer: "회식비", answered_by_id: ME.id }),
    });
    renderPage(<TransactionQuestionModal target={{ questionId: 12 }} meId={ME.id} onClose={onClose} />);

    expect(await screen.findByText("이거 뭐야?")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "그날 가계부 보기" })).toHaveAttribute("href", "/transactions?date=2026-12-03");
    fireEvent.change(screen.getByLabelText("답"), { target: { value: " 회식비 " } });
    fireEvent.click(screen.getByRole("button", { name: "답하기" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(apiWrites).toEqual([{ method: "POST", url: "/transactions/questions/12/answer", data: { answer: "회식비" } }]);
  });

  it("내가 물은 질문은 답할 칸 없이 기다리고, 해결했어요를 누를 수 있다", async () => {
    const onClose = vi.fn();
    mockApi({
      "GET /transactions/questions/12": question({ asked_by_id: ME.id, asked_by_name: ME.display_name }),
      "POST /transactions/questions/12/resolve": question({ resolved_at: "2026-12-05T10:00:00" }),
    });
    renderPage(<TransactionQuestionModal target={{ questionId: 12 }} meId={ME.id} onClose={onClose} />);

    expect(await screen.findByText("배우자의 답을 기다리는 중이에요.")).toBeInTheDocument();
    expect(screen.queryByLabelText("답")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "해결했어요" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(apiWrites).toEqual([{ method: "POST", url: "/transactions/questions/12/resolve", data: undefined }]);
  });
});

function CardHarness({ initialList = false }: { initialList?: boolean }) {
  const [listOpen, setListOpen] = useState(initialList);
  const [questionId, setQuestionId] = useState<number | null>(null);
  return (
    <TransactionQuestionsCard
      meId={ME.id}
      listOpen={listOpen}
      onListOpenChange={setListOpen}
      questionId={questionId}
      onQuestionChange={setQuestionId}
    />
  );
}

describe("TransactionQuestionsCard", () => {
  it("열린 질문 수와 내가 답할 수를 한 줄로 보이고, 목록에서 질문 하나를 연다", async () => {
    mockApi({
      "GET /transactions/questions": [question(), question({ id: 13, asked_by_id: ME.id, body: "누가 쓴 거야?" })],
      "GET /transactions/questions/12": question(),
    });
    renderPage(<CardHarness />);

    fireEvent.click(await screen.findByRole("button", { name: "물어본 내역 2건 · 내가 답할 것 1건 · 보기" }));
    expect(screen.getByText("12/3 마트 52,000원 · 내가 답할 차례")).toBeInTheDocument();
    expect(screen.getByText("12/3 마트 52,000원 · 답을 기다려요")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /이거 뭐야\?/ }));
    expect(await screen.findByLabelText("답")).toBeInTheDocument();
  });

  it("질문 창에서 그날 가계부로 가면 목록 창도 함께 닫는다", async () => {
    mockApi({ "GET /transactions/questions": [question()], "GET /transactions/questions/12": question() });
    renderPage(<CardHarness initialList />);

    fireEvent.click(await screen.findByRole("button", { name: /이거 뭐야\?/ }));
    fireEvent.click(await screen.findByRole("link", { name: "그날 가계부 보기" }));

    await waitFor(() => expect(screen.queryByText("물어본 내역", { selector: "h2" })).not.toBeInTheDocument());
    expect(screen.queryByRole("link", { name: "그날 가계부 보기" })).not.toBeInTheDocument();
  });

  it("열린 질문이 없으면 줄을 그리지 않는다", async () => {
    mockApi({ "GET /transactions/questions": [] });
    const { container } = renderPage(<CardHarness />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });
});
