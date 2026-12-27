import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { PARTNER, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { CategoryOut, GiftOut, GiftPersonOut } from "@/types";

const toast = vi.hoisted(() => vi.fn());
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));
vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: GiftLedgerPage } = await import("@/pages/GiftLedgerPage");

const GIFT_CATEGORY: CategoryOut = {
  id: 9,
  name: "경조사비",
  kind: "expense",
  type: "irregular",
  color: "#999999",
  is_active: true,
  is_discretionary: false,
  is_debt: false,
  is_savings: false,
  sort_order: 0,
  benchmark_group: null,
  budget_rollover: false,
};

function gift(overrides: Partial<GiftOut> = {}): GiftOut {
  return {
    id: 1,
    direction: "received",
    person_name: "김민준",
    relation: "대학 동기",
    event_kind: "wedding",
    event_date: "2025-05-10",
    amount: "100000",
    side_user_id: null,
    memo: null,
    transaction_id: null,
    created_by_id: "u-me",
    created_at: "2025-05-10T10:00:00",
    updated_at: "2025-05-10T10:00:00",
    ...overrides,
  };
}

function person(overrides: Partial<GiftPersonOut> = {}): GiftPersonOut {
  return {
    name: "김민준",
    relation: "대학 동기",
    given_total: "50000",
    received_total: "100000",
    given_count: 1,
    received_count: 1,
    balance: "50000",
    last_event_date: "2025-05-10",
    ...overrides,
  };
}

describe("GiftLedgerPage", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockClear();
    mockApi({ ...REFERENCE_ROUTES, "GET /categories": [GIFT_CATEGORY] });
  });

  it("사람별로 낸 돈·받은 돈과 덜 드린 금액을 보이고 이름으로 찾는다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /gifts/people": [person(), person({ name: "이서연", relation: null, received_total: "0", received_count: 0, balance: "-50000" })],
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    const row = await screen.findByRole("button", { name: /김민준/ });
    expect(within(row).getByText("50,000원 덜 드림")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /이서연/ })).not.toHaveTextContent("덜 드림");

    await user.type(screen.getByLabelText("이름으로 찾기"), "서연");
    expect(screen.queryByRole("button", { name: /김민준/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /이서연/ })).toBeInTheDocument();
  });

  it("기록이 없으면 빈 상태를 보인다", async () => {
    mockApi({ "GET /gifts/people": [] });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    expect(await screen.findByText("아직 적은 경조사가 없어요")).toBeInTheDocument();
  });

  it("사람을 누르면 그 사람과의 기록을 보이고 기록을 눌러 고친다", async () => {
    const user = userEvent.setup();
    const records = [gift(), gift({ id: 2, direction: "given", amount: "50000", event_date: "2024-03-02" })];
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": () => ({ name: "김민준", given_total: "50000", received_total: "100000", records }),
      "PUT /gifts/1": gift({ amount: "150000" }),
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    await user.click(await screen.findByRole("button", { name: /김민준/ }));
    const personDialog = await screen.findByRole("dialog", { name: "김민준" });
    expect(within(personDialog).getByText("받은 것보다 50,000원 덜 드렸어요.")).toBeInTheDocument();

    await user.click(within(personDialog).getByRole("button", { name: /100,000원/ }));
    const form = await screen.findByRole("dialog", { name: "경조사 기록 고치기" });
    const amount = within(form).getByLabelText(/금액/, { selector: "input" });
    await user.clear(amount);
    await user.type(amount, "150000");
    await user.click(within(form).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({ method: "PUT", url: "/gifts/1", data: { amount: "150000", direction: "received" } });
    // 수정은 transaction_id를 보내지 않아 가계부 연결을 그대로 둔다.
    expect(apiWrites[0].data).not.toHaveProperty("transaction_id");
  });

  it("새 낸 돈은 이름을 적으면 지난 기록을 보이고, 가계부에도 경조사비로 적는다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) =>
        name === "김민준"
          ? { name, given_total: "0", received_total: "100000", records: [gift()] }
          : { name, given_total: "0", received_total: "0", records: [] },
      "POST /gifts": gift({ id: 3, direction: "given" }),
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    await user.click(await screen.findByRole("button", { name: "기록하기" }));
    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });
    await user.type(within(form).getByLabelText(/누구에게 냈나요/), "김민준");
    expect(await within(form).findByText("2025.05.10 결혼식 · 받음 100,000원")).toBeInTheDocument();

    await user.click(within(form).getByRole("button", { name: "10만원" }));
    await user.selectOptions(within(form).getByLabelText("누구 쪽 손님"), PARTNER.id);
    expect(within(form).getByLabelText("가계부에도 지출로 적기")).toBeChecked();
    await user.click(within(form).getByRole("button", { name: "저장" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({
      method: "POST",
      url: "/gifts",
      data: {
        direction: "given",
        person_name: "김민준",
        amount: "100000",
        side_user_id: PARTNER.id,
        record_transaction: true,
        category_id: null,
      },
    });
    expect(toast).toHaveBeenCalledWith("기록하고 가계부에도 적었어요.", "success");
  });

  it("받은 돈에는 가계부에 적는 칸이 없다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /gifts/people": [person()] });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    await user.click(await screen.findByRole("button", { name: "기록하기" }));
    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });
    await user.click(within(form).getByRole("button", { name: "받은 돈" }));
    expect(within(form).queryByLabelText("가계부에도 지출로 적기")).not.toBeInTheDocument();
    expect(within(form).getByLabelText(/누구에게 받았나요/)).toBeInTheDocument();
  });

  it("기록 탭은 해마다 묶고 낸 돈·받은 돈으로 거른다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts": [
        gift({ id: 1, event_date: "2026-05-10" }),
        gift({ id: 2, direction: "given", person_name: "이서연", amount: "50000", event_date: "2026-03-01" }),
        gift({ id: 3, person_name: "박지훈", event_date: "2025-10-01" }),
      ],
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts?tab=기록" });

    expect(await screen.findByText("2026년 · 2건")).toBeInTheDocument();
    expect(screen.getByText("2025년 · 1건")).toBeInTheDocument();
    expect(screen.getByText("이서연")).toBeInTheDocument();
    // 지난해 묶음은 접혀 있다.
    expect(screen.queryByText("박지훈")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "받은 돈" }));
    expect(screen.getByText("2026년 · 1건")).toBeInTheDocument();
    expect(screen.queryByText("이서연")).not.toBeInTheDocument();
  });

  it("받은 명단을 붙여넣으면 미리보기에서 틀린 줄을 막고, 고치면 한 번에 적는다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /gifts/people": [person()], "POST /gifts/bulk": { created: 2, total_amount: "150000" } });
    renderPage(<GiftLedgerPage />, { route: "/gifts" });

    await user.click(await screen.findByRole("button", { name: "명단 붙여넣기" }));
    const dialog = await screen.findByRole("dialog", { name: "받은 명단 붙여넣기" });
    const textarea = within(dialog).getByLabelText(/명단 \(한 줄에 한 분/);
    await user.click(textarea);
    await user.paste("이름\t금액\n김철수\t100,000\t대학 친구\n이영희 친구");

    const preview = within(dialog).getByRole("list", { name: "미리보기" });
    expect(within(preview).getByText("금액을 읽지 못했어요.")).toBeInTheDocument();
    expect(within(dialog).getByText("틀린 줄 1개를 고치거나 지워 주세요.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "2분 받은 돈으로 적기" })).toBeDisabled();

    await user.type(textarea, " 5만");
    expect(within(dialog).getByText(/2분 · 합계 150,000원/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "2분 받은 돈으로 적기" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({
      method: "POST",
      url: "/gifts/bulk",
      data: {
        event_kind: "wedding",
        side_user_id: null,
        rows: [
          { person_name: "김철수", amount: "100000", relation: "대학 친구", memo: null },
          { person_name: "이영희", amount: "50000", relation: "친구", memo: null },
        ],
      },
    });
    expect(toast).toHaveBeenCalledWith("받은 돈 2건(150,000원)을 적었어요.", "success");
  });

  it("?from_event=로 열면 그 경조사 일정으로 채운 낸 돈 폼을 연다", async () => {
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) => ({ name, given_total: "0", received_total: "0", records: [] }),
      "GET /gifts/pending-events": [
        {
          event_id: 7,
          title: "이서연 부친상",
          date: "2026-07-14",
          person_name: "이서연",
          event_kind: "funeral",
          given_total: "0",
          received_total: "0",
        },
      ],
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts?from_event=7" });

    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });
    expect(within(form).getByLabelText(/누구에게 냈나요/)).toHaveValue("이서연");
    expect(within(form).getByLabelText("행사")).toHaveValue("funeral");
    expect(within(form).getByLabelText(/^날짜/)).toHaveValue("2026-07-14");
    expect(within(form).getByLabelText("가계부에도 지출로 적기")).toBeChecked();
  });

  it("폼을 연 사이 그 일정이 목록에서 빠져도(배우자가 적거나 넘김) 폼을 닫지 않는다", async () => {
    let pending = [
      {
        event_id: 7,
        title: "이서연 부친상",
        date: "2026-07-14",
        person_name: "이서연",
        event_kind: "funeral",
        given_total: "0",
        received_total: "0",
      },
    ];
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) => ({ name, given_total: "0", received_total: "0", records: [] }),
      "GET /gifts/pending-events": () => pending,
    });
    const { queryClient } = renderPage(<GiftLedgerPage />, { route: "/gifts?from_event=7" });
    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });

    pending = [];
    await act(() => queryClient.refetchQueries({ queryKey: QUERY_KEYS.giftPendingEvents }));

    expect(screen.getByRole("dialog", { name: "경조사 기록하기" })).toBe(form);
    expect(within(form).getByLabelText(/누구에게 냈나요/)).toHaveValue("이서연");
  });

  it("그분께 받은 기록이 있으면 낸 돈 폼에 지난번 받은 만큼 채우고, 고친 뒤 되돌릴 수 있다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) => ({ name, given_total: "0", received_total: "100000", records: [] }),
      "GET /gifts/pending-events": [
        {
          event_id: 7,
          title: "김민준 결혼식",
          date: "2026-07-14",
          person_name: "김민준",
          event_kind: "wedding",
          given_total: "0",
          received_total: "100000",
          last_received_amount: "100000.00",
        },
      ],
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts?from_event=7" });

    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });
    const amount = within(form).getByLabelText(/금액/, { selector: "input" });
    expect(amount).toHaveValue("100,000");
    expect(within(form).getByText("지난번 받은 만큼(100,000원) 채웠어요. 고쳐도 돼요.")).toBeInTheDocument();

    await user.clear(amount);
    await user.type(amount, "50000");
    await user.click(within(form).getByRole("button", { name: "지난번 받은 만큼(100,000원)으로 되돌리기" }));
    expect(amount).toHaveValue("100,000");
  });

  it("받은 기록이 없으면 금액을 채우지 않는다", async () => {
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) => ({ name, given_total: "0", received_total: "0", records: [] }),
      "GET /gifts/pending-events": [
        {
          event_id: 7,
          title: "이서연 부친상",
          date: "2026-07-14",
          person_name: "이서연",
          event_kind: "funeral",
          given_total: "0",
          received_total: "0",
          last_received_amount: null,
        },
      ],
    });
    renderPage(<GiftLedgerPage />, { route: "/gifts?from_event=7" });

    const form = await screen.findByRole("dialog", { name: "경조사 기록하기" });
    expect(within(form).getByLabelText(/금액/, { selector: "input" })).toHaveDisplayValue("0");
    expect(within(form).queryByText(/지난번 받은 만큼/)).not.toBeInTheDocument();
  });

  it("?person=으로 열면 그 사람 기록 창을 열고, 닫으면 다시 열리지 않는다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /gifts/people": [person()],
      "GET /gifts/history": ({ name }: { name: string }) => ({
        name,
        given_total: "50000",
        received_total: "100000",
        records: [gift()],
      }),
    });
    renderPage(<GiftLedgerPage />, { route: `/gifts?person=${encodeURIComponent("김민준")}` });

    const personDialog = await screen.findByRole("dialog", { name: "김민준" });
    expect(await within(personDialog).findByText("받은 것보다 50,000원 덜 드렸어요.")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    // 목록의 사람 줄은 그대로 눌러 다시 열 수 있다
    await user.click(screen.getByRole("button", { name: /김민준/ }));
    expect(await screen.findByRole("dialog", { name: "김민준" })).toBeInTheDocument();
  });

  it("그새 장부에 적어 목록에 없는 일정이면 폼을 열지 않는다", async () => {
    mockApi({ "GET /gifts/people": [person()], "GET /gifts/pending-events": [] });
    renderPage(<GiftLedgerPage />, { route: "/gifts?from_event=7" });

    expect(await screen.findByText("김민준")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
