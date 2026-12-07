import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER, REFERENCE_ROUTES, SETTINGS } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: SettingsPage } = await import("@/pages/SettingsPage");

describe("SettingsPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /settings": SETTINGS,
      "GET /settings/allowances": [
        { user_id: ME.id, display_name: ME.display_name, amount: "300000" },
        { user_id: PARTNER.id, display_name: PARTNER.display_name, amount: "0" },
      ],
      "GET /invites": [],
      "GET /settings/jobs": [],
      "GET /settings/errors": [],
      "GET /transactions/deleted": [],
    });
  });

  it("설정 섹션을 순서대로 그린다", async () => {
    renderPage(<SettingsPage />, { route: "/settings" });

    expect(await screen.findByText("계정")).toBeInTheDocument();
    for (const title of ["고급", "로그아웃"]) expect(screen.getByText(title)).toBeInTheDocument();
    expect(await screen.findByDisplayValue(ME.display_name)).toBeInTheDocument();
  });

  it("화면 모드를 고르면 바로 바뀐다", async () => {
    const user = userEvent.setup();
    renderPage(<SettingsPage />, { route: "/settings" });

    await user.click(await screen.findByRole("button", { name: "어둡게" }));

    expect(screen.getByRole("button", { name: "어둡게" })).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem("nestlio:theme")).toBe("dark");
    localStorage.clear();
  });

  it("표시 이름을 바꿔 저장한다", async () => {
    const user = userEvent.setup();
    mockApi({ "PUT /users/me": { ...ME, display_name: "남편" } });
    renderPage(<SettingsPage />, { route: "/settings" });

    const input = await screen.findByDisplayValue(ME.display_name);
    await user.clear(input);
    await user.type(input, "남편");
    await user.click(screen.getAllByRole("button", { name: "저장" })[0]);

    expect(apiWrites).toContainEqual(expect.objectContaining({ method: "PUT", url: "/users/me" }));
  });

  it("설정을 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /settings": httpError(500, "잠시 후 다시 시도해 주세요.") });
    renderPage(<SettingsPage />, { route: "/settings" });

    expect(await screen.findByText("불러오지 못했습니다")).toBeInTheDocument();
    expect(screen.getByText("잠시 후 다시 시도해 주세요.")).toBeInTheDocument();
    expect(screen.queryByText("계정")).not.toBeInTheDocument();
    expect(screen.getByText("로그아웃")).toBeInTheDocument();
  });
});
