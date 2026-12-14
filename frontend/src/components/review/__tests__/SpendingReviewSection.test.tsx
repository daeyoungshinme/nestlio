import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it } from "vitest";
import SpendingReviewSection from "@/components/review/SpendingReviewSection";
import { recurringManageLink } from "@/constants/routes";

it("오른 정기결제는 반복 내역 관리로 보낸다", () => {
  render(
    <MemoryRouter>
      <SpendingReviewSection
        data={{
          year_month: "2026-09",
          months_analyzed: 6,
          items: [
            {
              rule_code: "price_increase",
              severity: "warning",
              category_id: 4,
              title: "정기결제 금액이 올랐어요: 넷플릭스 월 +3,500원",
              detail: "9월부터 13,500원 → 17,000원",
              current_monthly_amount: "17000",
              estimated_monthly_saving: "17000",
              related: [],
            },
          ],
          total_estimated_monthly_saving: "17000",
        }}
      />
    </MemoryRouter>,
  );

  expect(screen.getByText("정기결제 금액이 올랐어요: 넷플릭스 월 +3,500원")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "반복 내역 관리" })).toHaveAttribute("href", recurringManageLink());
});
