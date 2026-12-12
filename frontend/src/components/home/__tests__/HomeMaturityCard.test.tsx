import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomeMaturityCard from "@/components/home/HomeMaturityCard";
import { savingsProduct } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { daysUntil, maturityLabel } from "@/utils/maturity";

const TODAY = "2026-12-12";

describe("HomeMaturityCard", () => {
  it("30일 안이거나 지난 만기만, 가장 급한 것부터 한 줄로 보인다", () => {
    renderPage(
      <HomeMaturityCard
        today={TODAY}
        products={[
          savingsProduct({ id: 1, name: "먼 적금", maturity_date: "2027-01-12" }),
          savingsProduct({ id: 2, name: "새해 예금", maturity_date: "2027-01-11" }),
          savingsProduct({ id: 3, name: "끝난 적금", maturity_date: "2026-12-10" }),
        ]}
      />,
      { route: "/" },
    );
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts?section=저축·투자");
    expect(screen.getByText("끝난 적금 만기 2일 지남 외 1건")).toBeInTheDocument();
  });

  it("알릴 만기가 없으면 그리지 않는다", () => {
    renderPage(<HomeMaturityCard today={TODAY} products={[savingsProduct()]} />, { route: "/" });
    expect(screen.queryByRole("link")).toBeNull();
  });
});

describe("만기 표시", () => {
  it("남은 날을 로컬 날짜로 세고 당일·지난 날을 구분한다", () => {
    expect(daysUntil("2027-01-11", TODAY)).toBe(30);
    expect([maturityLabel(5), maturityLabel(0), maturityLabel(-3)]).toEqual(["만기 5일 남음", "오늘 만기", "만기 3일 지남"]);
  });
});
