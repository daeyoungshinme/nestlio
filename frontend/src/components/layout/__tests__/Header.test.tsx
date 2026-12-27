import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { currentDateIso, shiftDateIso } from "@/utils/date";
import type { NotificationOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: Header } = await import("@/components/layout/Header");

function notification(overrides: Partial<NotificationOut>): NotificationOut {
  return {
    id: 1,
    notif_type: "threshold_alert",
    related_type: null,
    related_id: null,
    year_month: null,
    // 오늘 — 이레가 지난 읽은 알림은 "지난 알림"으로 접힌다
    sent_at: `${currentDateIso()}T09:00:00`,
    detail: "식비 예산의 90%를 썼어요.",
    is_read: false,
    reactions: [],
    ...overrides,
  };
}

describe("Header 알림함", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /notifications": {
        items: [notification({}), notification({ id: 2, notif_type: "email_weekly", detail: null, is_read: true })],
        unread_count: 1,
      },
    });
  });

  it("페이지 제목과 읽지 않은 알림 수를 보여 준다", async () => {
    renderPage(<Header />, { route: "/plan" });

    expect(screen.getByRole("heading", { level: 1, name: "계획" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" })).toBeInTheDocument();
  });

  it("알림함을 열어 하나를 읽음 처리하고 모두 읽음을 보낸다", async () => {
    const user = userEvent.setup();
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    expect(within(inbox).getByText("예산 초과 경고")).toBeInTheDocument();
    expect(within(inbox).getByText("주간 요약")).toBeInTheDocument();

    await user.click(within(inbox).getByText("식비 예산의 90%를 썼어요."));
    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "POST", url: "/notifications/1/read" }));

    await user.click(within(inbox).getByRole("button", { name: "모두 읽음" }));
    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "POST", url: "/notifications/read-all" }));
  });

  it("이레가 지난 읽은 알림은 지난 알림으로 접고, 안 읽은 알림은 오래돼도 보인다", async () => {
    const old = `${shiftDateIso(currentDateIso(), -10)}T09:00:00`;
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /notifications": {
        items: [
          notification({ id: 1, notif_type: "todo", detail: "새 할일", is_read: true }),
          notification({ id: 2, notif_type: "email_weekly", detail: "지난주 요약", is_read: true, sent_at: old }),
          notification({ id: 3, notif_type: "event_reminder", detail: "안 읽은 옛 일정", sent_at: old }),
        ],
        unread_count: 1,
      },
    });
    const user = userEvent.setup();
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    expect(within(inbox).getByText("새 할일")).toBeInTheDocument();
    expect(within(inbox).getByText("안 읽은 옛 일정")).toBeInTheDocument();
    expect(within(inbox).queryByText("지난주 요약")).not.toBeInTheDocument();

    await user.click(within(inbox).getByRole("button", { name: "지난 알림 1건 더 보기" }));
    expect(within(inbox).getByText("지난주 요약")).toBeInTheDocument();
  });

  it("읽었거나 이미 응원한 알림은 이모지 줄 대신 응원 요약 한 줄만 보인다", async () => {
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /notifications": {
        items: [
          notification({ id: 1, notif_type: "partner_saving", detail: "새 저축", is_read: false }),
          notification({
            id: 2,
            notif_type: "goal_milestone",
            detail: "목표 50%",
            is_read: true,
            reactions: [{ user_id: "u-partner", display_name: "배우자", emoji: "🎉", message: null, created_at: "2026-12-01T09:00:00" }],
          }),
        ],
        unread_count: 1,
      },
    });
    const user = userEvent.setup();
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    // 안 읽은 새 알림만 이모지 다섯 개
    expect(within(inbox).getAllByRole("button", { name: "👏로 응원하기" })).toHaveLength(1);
    expect(within(inbox).getByText("🎉 배우자")).toBeInTheDocument();

    await user.click(within(inbox).getByRole("button", { name: "목표 마일스톤 달성 응원하기" }));
    expect(within(inbox).getAllByRole("button", { name: "👏로 응원하기" })).toHaveLength(2);
    await user.click(within(inbox).getAllByRole("button", { name: "👏로 응원하기" })[1]);
    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "PUT", url: "/notifications/2/reaction" }));
  });

  it("알림이 없으면 빈 상태를 보인다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /notifications": { items: [], unread_count: 0 } });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림" }));
    expect(screen.getByText("알림이 없습니다")).toBeInTheDocument();
  });

  it("지난달 정산 알림은 그 달 가계부 정산 창으로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "settlement_reminder", year_month: "2026-07", detail: "7월 부부 정산" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    expect(within(inbox).getByText("부부 정산")).toBeInTheDocument();
    expect(within(inbox).getByRole("link", { name: "정산하기" })).toHaveAttribute("href", "/transactions?settlement=2026-07");
  });

  it("보험 갱신 알림은 보험 점검으로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "insurance_renewal", year_month: "2026-08-14", detail: "자동차보험 갱신" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByRole("link", { name: "보험 점검 보기" })).toHaveAttribute("href", "/review?tab=보험");
  });

  it("반복 내역 미리 알림은 적힐 날의 가계부로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "recurring_reminder", year_month: "2026-07-20", detail: "월세 500,000원이 3일 뒤" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByText("반복 내역 미리 알림")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "그날 가계부 보기" })).toHaveAttribute("href", "/transactions?date=2026-07-20");
  });

  it("대출 만기 알림은 자산의 대출로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "loan_maturity", year_month: "2027-03:soon", detail: "전세대출 만기" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByRole("link", { name: "대출 보기" })).toHaveAttribute("href", "/accounts?section=대출");
  });

  it("평소보다 큰 지출 알림은 그 거래의 물어보기 창으로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "big_expense", related_type: "transaction", related_id: 41, detail: "큰 지출" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByText("평소보다 큰 지출")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "물어보기" })).toHaveAttribute("href", "/transactions?ask=41");
  });

  it("통장 잔액 부족 알림은 자산의 계좌로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "low_balance", year_month: "2026-12-20", detail: "생활비 통장 잔액" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByRole("link", { name: "계좌 보기" })).toHaveAttribute("href", "/accounts?section=계좌");
  });

  it("연말 공제 마감 알림은 연말정산 점검으로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "deduction_deadline", year_month: "2026:soon", detail: "연말 공제 마감" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByRole("link", { name: "연말정산 점검 보기" })).toHaveAttribute("href", "/review?tab=연말정산");
  });

  it("대출 완납 알림은 반복 내역 관리로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "loan_paid_off", year_month: "2026-12-05", detail: "신용대출 잔액이 0원" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    expect(screen.getByRole("link", { name: "반복 내역 관리" })).toHaveAttribute(
      "href",
      "/transactions?recurring=manage",
    );
  });

  it("연말 결산 알림은 그해 결산 화면으로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [notification({ notif_type: "year_review", year_month: "2026", detail: "2026년 부부 결산" })],
        unread_count: 1,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 1건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    expect(within(inbox).getByText("연말 부부 결산")).toBeInTheDocument();
    expect(within(inbox).getByRole("link", { name: "결산 보기" })).toHaveAttribute("href", "/year-review?year=2026");
  });

  it("경조사 전날 알림은 그 사람의 장부 기록으로, 지운 일정이면 장부로 가는 링크를 단다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /notifications": {
        items: [
          notification({
            id: 1,
            notif_type: "gift_event_upcoming",
            year_month: "2026-07-16",
            detail: "내일 김민준 결혼식 — 지난번 받은 돈 100,000원",
            gift_person_name: "김민준",
          }),
          notification({
            id: 2,
            notif_type: "gift_event_upcoming",
            year_month: "2026-07-17",
            detail: "내일 이서연 장례식 — 처음 주고받는 분이에요",
            gift_person_name: null,
          }),
        ],
        unread_count: 2,
      },
    });
    renderPage(<Header />, { route: "/" });

    await user.click(await screen.findByRole("button", { name: "알림, 읽지 않음 2건" }));
    const inbox = screen.getByRole("dialog", { name: "알림" });
    expect(within(inbox).getAllByText("내일 경조사")).toHaveLength(2);
    expect(within(inbox).getByRole("link", { name: "지난 기록 보기" })).toHaveAttribute(
      "href",
      `/gifts?person=${encodeURIComponent("김민준")}`,
    );
    expect(within(inbox).getByRole("link", { name: "장부 보기" })).toHaveAttribute("href", "/gifts");
  });
});
