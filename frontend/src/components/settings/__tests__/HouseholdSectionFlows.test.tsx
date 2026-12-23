import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ME, PARTNER, REFERENCE_ROUTES } from "@/test/fixtures";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { InviteOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: HouseholdSection } = await import("@/components/settings/HouseholdSection");

function invite(overrides: Partial<InviteOut> = {}): InviteOut {
  return {
    id: "inv-1",
    email: "partner@example.com",
    invited_by_id: ME.id,
    created_at: "2026-08-01T00:00:00",
    expires_at: "2999-01-01T00:00:00",
    accepted_at: null,
    accept_url: "https://example.com/invite/accept?token=t",
    email_sent: true,
    ...overrides,
  };
}

describe("HouseholdSection 흐름", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
  });

  it("빈 자리면 초대를 보내고, 메일이 실패하면 링크를 직접 전하라고 안내한다", async () => {
    mockApi({ "GET /users": [ME], "GET /users/me": ME, "GET /invites": [], "POST /invites": invite({ email_sent: false }) });
    renderPage(<HouseholdSection />);
    const user = userEvent.setup();

    const send = await screen.findByRole("button", { name: "초대" });
    expect(send).toBeDisabled();
    await user.type(screen.getByLabelText(/^배우자 이메일/), "partner@example.com");
    await user.click(send);

    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.stringContaining("링크를 복사해"), "info"));
    expect(apiWrites).toEqual([{ method: "POST", url: "/invites", data: { email: "partner@example.com" } }]);
    expect(screen.getByLabelText(/^배우자 이메일/)).toHaveValue("");
  });

  it("이메일을 적고 Enter를 누르면 앞뒤 공백을 다듬어 초대를 보낸다", async () => {
    mockApi({ "GET /users": [ME], "GET /users/me": ME, "GET /invites": [], "POST /invites": invite() });
    renderPage(<HouseholdSection />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText(/^배우자 이메일/), "  partner@example.com {Enter}");

    await waitFor(() =>
      expect(apiWrites).toEqual([{ method: "POST", url: "/invites", data: { email: "partner@example.com" } }]),
    );
  });

  it("대기 중인 초대만 링크 복사·취소를 보이고, 수락·만료된 초대는 상태만 보인다", async () => {
    mockApi({
      "GET /users": [ME],
      "GET /users/me": ME,
      "GET /invites": [
        invite(),
        invite({ id: "inv-2", email: "old@example.com", expires_at: "2000-01-01T00:00:00" }),
        invite({ id: "inv-3", email: "done@example.com", accepted_at: "2026-08-02T00:00:00" }),
      ],
    });
    renderPage(<HouseholdSection />);
    const user = userEvent.setup();

    expect(await screen.findByText("만료됨")).toBeInTheDocument();
    expect(screen.getByText("수락됨")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "초대 취소" })).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: "초대 취소" }));
    await waitFor(() => expect(apiWrites).toEqual([{ method: "DELETE", url: "/invites/inv-1", data: undefined }]));
    expect(toast).toHaveBeenCalledWith("초대를 취소했습니다.", "success");
  });

  it("정원이 차면 초대 폼 대신 배우자 제거 — 이름을 정확히 입력해야 제거된다", async () => {
    mockApi({ ...REFERENCE_ROUTES, "GET /invites": [] });
    renderPage(<HouseholdSection />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "배우자 제거" }));
    expect(screen.queryByLabelText(/^배우자 이메일/)).not.toBeInTheDocument();

    const confirmInput = screen.getByLabelText(`확인을 위해 배우자 이름(${PARTNER.display_name})을 입력하세요`);
    const remove = screen.getByRole("button", { name: "제거" });
    await user.type(confirmInput, "지");
    expect(remove).toBeDisabled();
    await user.type(confirmInput, "영");
    expect(remove).toBeEnabled();

    await user.click(remove);
    await waitFor(() => expect(apiWrites).toEqual([{ method: "DELETE", url: `/users/${PARTNER.id}`, data: undefined }]));
    expect(toast).toHaveBeenCalledWith("배우자를 제거했습니다.", "success");
  });
});
