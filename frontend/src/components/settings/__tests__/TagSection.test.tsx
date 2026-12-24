import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import { QUERY_KEYS } from "@/constants/queryKeys";
import type { TagListItemOut, TagSummaryOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: TagSection } = await import("@/components/settings/TagSection");

const TAGS: TagListItemOut[] = [
  { id: 1, name: "가족", transaction_count: 4, recurring_count: 0 },
  { id: 2, name: "병원", transaction_count: 1, recurring_count: 0 },
  { id: 3, name: "여행", transaction_count: 7, recurring_count: 2 },
];

function summary(id: number, name: string, expense: string, count: number): TagSummaryOut {
  return { id, name, expense, savings: "0", income: "0", transaction_count: count };
}

function setup(tags: TagListItemOut[] = TAGS) {
  const summaryParams: unknown[] = [];
  mockApi({
    "GET /tags": tags,
    "GET /tags/summary": (params?: Record<string, unknown>) => {
      summaryParams.push(params);
      // 이번 달엔 여행만, 전체 기간엔 여행·가족
      return params?.date_from
        ? [summary(3, "여행", "120000", 3)]
        : [summary(3, "여행", "500000", 7), summary(1, "가족", "-3000", 4)];
    },
    "PUT /tags/2": { id: 2, name: "치과" },
    "POST /tags/2/merge": { id: 1, name: "가족" },
  });
  const { queryClient } = renderPage(<TagSection />);
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  return { user: userEvent.setup(), summaryParams, invalidate };
}

const rowNames = () =>
  screen
    .getAllByRole("listitem")
    .map((li) => within(li).getByText(/^#/).textContent);

describe("TagSection", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
  });

  it("기간 합계가 있는 태그를 지출 큰 순으로 먼저, 나머지는 이름순으로 보인다", async () => {
    const { user, summaryParams } = setup();

    expect(await screen.findByText("12만원")).toBeInTheDocument();
    expect(rowNames()).toEqual(["#여행", "#가족", "#병원"]);
    expect(screen.getByText("전체 7건 · 반복거래 2개")).toBeInTheDocument();
    expect(screen.getByText("전체 1건")).toBeInTheDocument();
    expect(summaryParams[0]).toMatchObject({ date_from: expect.stringMatching(/-01$/) });

    await user.click(screen.getByRole("button", { name: "전체" }));
    expect(await screen.findByText("50만원")).toBeInTheDocument();
    // 환불이 더 큰 태그는 "환불 N"으로
    expect(screen.getByText("환불 3,000원")).toBeInTheDocument();
    expect(summaryParams.at(-1)).toEqual({});
  });

  it("태그가 많으면 열 개만 보이고 나머지는 펼친다", async () => {
    setup(Array.from({ length: 13 }, (_, i) => ({ id: i + 1, name: `태그${String(i + 1).padStart(2, "0")}`, transaction_count: 1, recurring_count: 0 })));
    expect(await screen.findByText("#태그10")).toBeInTheDocument();
    expect(screen.queryByText("#태그11")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "3개 더 보기" }));
    expect(screen.getByText("#태그13")).toBeInTheDocument();
  });

  it("태그가 없으면 안내만 보인다", async () => {
    setup([]);
    expect(await screen.findByText("아직 태그가 없어요.")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "합계 기간" })).not.toBeInTheDocument();
  });

  it("태그를 눌러 거래 보기 링크·이름 바꾸기를 한다", async () => {
    const { user, invalidate } = setup();
    await user.click(await screen.findByRole("button", { name: /#병원/ }));

    expect(screen.getByRole("link", { name: /이 태그 거래 보기/ })).toHaveAttribute(
      "href",
      `/transactions?tag=2&q=${encodeURIComponent("병원")}`,
    );
    const rename = screen.getByRole("button", { name: "이름 바꾸기" });
    expect(rename).toBeDisabled(); // 같은 이름이면 보낼 게 없다
    await user.clear(screen.getByLabelText("이름"));
    await user.type(screen.getByLabelText("이름"), "#치과");
    await user.click(rename);

    await waitFor(() => expect(apiWrites).toEqual([{ method: "PUT", url: "/tags/2", data: { name: "#치과" } }]));
    expect(toast).toHaveBeenCalledWith("태그 이름을 바꿨어요.", "success");
    // 거래·반복거래 행도 태그 이름을 싣는다 — 반복거래 수정 폼에 옛 이름이 남으면 저장하며 되살린다
    const invalidated = invalidate.mock.calls.map(([filters]) => filters?.queryKey);
    expect(invalidated).toEqual(expect.arrayContaining([QUERY_KEYS.tags, QUERY_KEYS.transactionsAll, QUERY_KEYS.recurring]));
  });

  it("다른 태그로 합치기는 확인 뒤에 보낸다", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: /#병원/ }));
    await user.selectOptions(screen.getByLabelText("다른 태그로 합치기"), "1");
    await user.click(screen.getByRole("button", { name: "합치기" }));
    expect(apiWrites).toEqual([]);

    await user.click(within(screen.getAllByRole("dialog").at(-1)!).getByRole("button", { name: "합치기" }));
    await waitFor(() => expect(apiWrites).toEqual([{ method: "POST", url: "/tags/2/merge", data: { target_id: 1 } }]));
    expect(toast).toHaveBeenCalledWith("#가족(으)로 합쳤어요.", "success");
  });

  it("삭제는 확인 뒤 거래는 그대로 두고 태그만 지운다", async () => {
    const { user } = setup();
    await user.click(await screen.findByRole("button", { name: /#여행/ }));
    await user.click(screen.getByRole("button", { name: "태그 삭제" }));
    // 반복거래에서도 떼어진다는 것을 알린다
    expect(screen.getByText(/거래 7건·반복거래 2개는 그대로 두고 태그만 떼요/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "삭제" }));
    await waitFor(() => expect(apiWrites).toEqual([{ method: "DELETE", url: "/tags/3", data: undefined }]));
  });
});
