import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomeNoticeList from "@/components/home/HomeNoticeList";

function Nothing() {
  return null;
}

describe("HomeNoticeList", () => {
  it("줄이 모두 비면 빈 틀이라 empty:hidden으로 숨는다", () => {
    render(
      <HomeNoticeList>
        <Nothing />
        <Nothing />
      </HomeNoticeList>,
    );
    const list = screen.getByRole("region", { name: "확인할 것" });
    expect(list).toBeEmptyDOMElement();
    expect(list).toHaveClass("empty:hidden");
  });

  it("그려진 줄만 한 카드 안에 모인다", () => {
    render(
      <HomeNoticeList>
        <Nothing />
        <a href="/accounts">통장 잔액이 모자랄 수 있어요</a>
      </HomeNoticeList>,
    );
    expect(screen.getByRole("region", { name: "확인할 것" })).toContainElement(screen.getByRole("link"));
  });
});
