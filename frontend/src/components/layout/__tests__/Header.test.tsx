import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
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
    sent_at: "2026-07-14T09:00:00",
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
});
