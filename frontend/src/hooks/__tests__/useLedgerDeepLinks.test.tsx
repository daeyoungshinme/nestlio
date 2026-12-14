import { render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { initialLedgerMonth, useLedgerDeepLinks, type LedgerDeepLinkHandlers } from "@/hooks/useLedgerDeepLinks";

function Harness({ handlers }: { handlers: LedgerDeepLinkHandlers }) {
  useLedgerDeepLinks(handlers);
  const location = useLocation();
  return <p data-testid="search">{location.search}</p>;
}

function renderAt(url: string) {
  const handlers = { onDate: vi.fn(), onCategory: vi.fn(), onRecurringManage: vi.fn(), onTag: vi.fn(), onSearch: vi.fn(), onSettlement: vi.fn() };
  render(
    <MemoryRouter initialEntries={[url]}>
      <Harness handlers={handlers} />
    </MemoryRouter>,
  );
  return handlers;
}

describe("useLedgerDeepLinks", () => {
  // 따로 소비하면 같은 틱의 두 replace가 서로의 삭제를 덮어써 하나가 URL에 남았다.
  it("handles every link param together and clears them all in one replace, keeping others", () => {
    const handlers = renderAt("/transactions?view=일정&date=2026-11-03&recurring=manage&category=4&month=2026-10");

    expect(handlers.onDate).toHaveBeenCalledWith("2026-11-03");
    expect(handlers.onCategory).toHaveBeenCalledWith(4, "2026-10");
    expect(handlers.onRecurringManage).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("search")).toHaveTextContent(`?view=${encodeURIComponent("일정")}`);
  });

  it("clears unusable values without calling handlers", () => {
    const handlers = renderAt("/transactions?date=yesterday&category=abc&month=2026-13&recurring=other");

    expect(handlers.onDate).not.toHaveBeenCalled();
    expect(handlers.onCategory).not.toHaveBeenCalled();
    expect(handlers.onRecurringManage).not.toHaveBeenCalled();
    expect(screen.getByTestId("search")).toBeEmptyDOMElement();
  });

  it("태그 링크는 태그 id와 이름(검색어)을 넘기고 둘 다 지운다", () => {
    const handlers = renderAt(`/transactions?tag=7&q=${encodeURIComponent(" 제주 여행 ")}`);
    expect(handlers.onTag).toHaveBeenCalledWith(7, "제주 여행");
    expect(screen.getByTestId("search")).toBeEmptyDOMElement();

    const bad = renderAt("/transactions?tag=x");
    expect(bad.onTag).not.toHaveBeenCalled();
  });

  it("검색어만 있으면 전체 기간 검색으로 넘긴다", () => {
    const handlers = renderAt(`/transactions?q=${encodeURIComponent("쿠팡")}`);
    expect(handlers.onSearch).toHaveBeenCalledWith("쿠팡");
    expect(screen.getByTestId("search")).toBeEmptyDOMElement();

    expect(renderAt("/transactions?tag=7&q=x").onSearch).not.toHaveBeenCalled();
  });

  it("정산 링크는 그 달을 넘기고 지운다", () => {
    const handlers = renderAt("/transactions?settlement=2026-07");
    expect(handlers.onSettlement).toHaveBeenCalledWith("2026-07");
    expect(screen.getByTestId("search")).toBeEmptyDOMElement();

    const bad = renderAt("/transactions?settlement=2026-13");
    expect(bad.onSettlement).not.toHaveBeenCalled();
  });
});

describe("initialLedgerMonth", () => {
  it("starts on the linked month", () => {
    expect(initialLedgerMonth(new URLSearchParams("date=2025-03-09"))).toBe("2025-03");
    expect(initialLedgerMonth(new URLSearchParams("category=4&month=2025-02"))).toBe("2025-02");
    expect(initialLedgerMonth(new URLSearchParams("settlement=2025-01"))).toBe("2025-01");
  });
});
