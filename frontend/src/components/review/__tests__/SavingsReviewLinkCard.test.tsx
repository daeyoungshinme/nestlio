import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import SavingsReviewLinkCard from "@/components/review/SavingsReviewLinkCard";

function renderCard(planYearToStart?: number | null) {
  render(
    <MemoryRouter>
      <SavingsReviewLinkCard planYearToStart={planYearToStart} />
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
});
