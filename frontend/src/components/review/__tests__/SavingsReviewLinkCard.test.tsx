import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import SavingsReviewLinkCard from "@/components/review/SavingsReviewLinkCard";

function renderCard(planYearToStart?: number | null, yearMonth?: string) {
  render(
    <MemoryRouter>
      <SavingsReviewLinkCard planYearToStart={planYearToStart} yearMonth={yearMonth} />
    </MemoryRouter>,
  );
}

describe("SavingsReviewLinkCard", () => {
  it("새해 계획이 비어 있으면 그해 연간계획으로 가는 줄을 보여준다", () => {
    renderCard(2027);

    expect(screen.getByRole("link", { name: /2027년 계획 세우기/ })).toHaveAttribute(
      "href",
      "/plan?view=연간&year=2027",
    );
  });

  it("계획을 이미 시작했거나 철이 아니면(null) 줄이 없다", () => {
    renderCard(null);

    expect(screen.queryByRole("link", { name: /계획 세우기/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /절감 점검/ })).toBeInTheDocument();
  });

  it("넘겨받은 달로 결산·연말정산 철을 가른다", () => {
    renderCard(null, "2027-01");

    expect(screen.getByRole("link", { name: /2026년 부부 결산/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /연말정산 미리 보기/ })).toBeInTheDocument();
  });

  it("철이 아닌 달이면 결산·연말정산 줄이 없다", () => {
    renderCard(null, "2027-06");

    expect(screen.queryByRole("link", { name: /부부 결산/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /연말정산 미리 보기/ })).not.toBeInTheDocument();
  });
});
