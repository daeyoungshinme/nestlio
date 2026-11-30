import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SegmentedControl from "@/components/common/SegmentedControl";

describe("SegmentedControl", () => {
  it("이름 붙은 그룹으로 그리고 선택한 칸만 aria-pressed다", () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        ariaLabel="구분"
        options={[
          { value: "expense", label: "지출" },
          { value: "income", label: "수입" },
        ]}
        value="expense"
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("group", { name: "구분" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "지출" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "수입" })).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(screen.getByRole("button", { name: "수입" }));
    expect(onChange).toHaveBeenCalledWith("income");
  });

  it("빈 문자열 값(공통)도 고를 수 있다", () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        ariaLabel="누가"
        options={[
          { value: "me", label: "나" },
          { value: "", label: "공통" },
        ]}
        value=""
        onChange={onChange}
        layout="fill"
      />,
    );
    expect(screen.getByRole("button", { name: "공통" })).toHaveAttribute("aria-pressed", "true");
  });
});
