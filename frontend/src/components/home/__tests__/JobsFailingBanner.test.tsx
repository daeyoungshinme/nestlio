import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import JobsFailingBanner from "@/components/home/JobsFailingBanner";

function renderBanner(jobs: string[]) {
  return render(
    <MemoryRouter>
      <JobsFailingBanner jobs={jobs} />
    </MemoryRouter>,
  );
}

describe("JobsFailingBanner", () => {
  it("연달아 실패한 작업을 화면 이름으로 보여 주고 설정으로 안내한다", () => {
    renderBanner(["weekly-backup", "daily-due-date-check"]);

    expect(screen.getByText("자동 작업이 계속 실패해요")).toBeInTheDocument();
    expect(screen.getByText(/자동 백업 \(월 3시\), 반복거래 자동 기록 \(매일 7시\) 작업이/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "작업별 기록·최근 오류 보기" })).toHaveAttribute("href", "/settings");
  });

  it("모르는 작업(없앤 잡의 남은 기록)만 있으면 그리지 않는다", () => {
    const { container } = renderBanner(["removed-job"]);
    expect(container).toBeEmptyDOMElement();
  });
});
