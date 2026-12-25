import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClientMock, mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { TransactionQuestionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: HomeQuestionsCard } = await import("@/components/home/HomeQuestionsCard");

const q = (overrides: Partial<TransactionQuestionOut>): TransactionQuestionOut => ({
  id: 1,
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
  transaction: null,
  ...overrides,
});

beforeEach(() => {
  resetApiMock();
  apiClientMock.apiGet.mockClear();
});

describe("HomeQuestionsCard", () => {
  it("배우자가 물었는데 답하지 않은 내역을 세어 가계부 목록으로 잇는다", async () => {
    mockApi({
      "GET /transactions/questions": [
        q({ id: 1 }),
        q({ id: 2, answer: "회식", answered_by_id: ME.id }),
        q({ id: 3, asked_by_id: ME.id, answer: "응", answered_by_id: PARTNER.id }),
      ],
    });
    renderPage(<HomeQuestionsCard users={[ME, PARTNER]} meId={ME.id} />);

    expect(await screen.findByText("배우자가 물어본 내역 1건")).toBeInTheDocument();
    expect(screen.getByText("답이 온 내 질문도 1건 있어요")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/transactions?questions=open");
  });

  it("답할 것이 없으면 답이 온 내 질문을 알린다", async () => {
    mockApi({ "GET /transactions/questions": [q({ asked_by_id: ME.id, answer: "응", answered_by_id: PARTNER.id })] });
    renderPage(<HomeQuestionsCard users={[ME, PARTNER]} meId={ME.id} />);
    expect(await screen.findByText("물어본 내역에 답이 왔어요 1건")).toBeInTheDocument();
  });

  it("혼자면 묻지 않고, 볼 것이 없으면 그리지 않는다", async () => {
    const { container, unmount } = renderPage(<HomeQuestionsCard users={[ME]} meId={ME.id} />);
    expect(container).toBeEmptyDOMElement();
    expect(apiClientMock.apiGet).not.toHaveBeenCalled();
    unmount();

    mockApi({ "GET /transactions/questions": [q({ asked_by_id: ME.id })] });
    const second = renderPage(<HomeQuestionsCard users={[ME, PARTNER]} meId={ME.id} />);
    await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
    expect(second.container).toBeEmptyDOMElement();
  });
});
