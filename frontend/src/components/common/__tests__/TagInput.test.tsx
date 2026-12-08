import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import TagInput from "@/components/common/TagInput";

function Harness({ initial = [] as string[], suggestions = [] as string[] }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <TagInput value={value} onChange={setValue} suggestions={suggestions} />
      <output data-testid="value">{value.join("|")}</output>
      <button type="button">다른 곳</button>
    </>
  );
}

const value = () => screen.getByTestId("value").textContent;

describe("TagInput", () => {
  it("Enter·쉼표로 붙이고, 빈 칸에서 Backspace로 마지막 태그를 뗀다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const input = screen.getByLabelText("태그");

    await user.type(input, "#여행{Enter}병원,");
    expect(value()).toBe("여행|병원");
    expect(input).toHaveValue("");

    await user.type(input, "{Backspace}");
    expect(value()).toBe("여행");
    await user.click(screen.getByRole("button", { name: "여행 태그 빼기" }));
    expect(value()).toBe("");
  });

  it("한글 조합 중 Enter는 붙이지 않는다", () => {
    render(<Harness />);
    const input = screen.getByLabelText("태그");
    fireEvent.change(input, { target: { value: "여해" } });
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });
    expect(value()).toBe("");
    expect(input).toHaveValue("여해");
  });

  it("입력칸을 벗어나면 적던 이름도 붙인다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.type(screen.getByLabelText("태그"), "제주");
    await user.click(screen.getByRole("button", { name: "다른 곳" }));
    expect(value()).toBe("제주");
  });

  it("기존 태그를 제안하고 누르면 그 이름으로 붙인다(적던 글자는 따로 붙지 않는다)", async () => {
    const user = userEvent.setup();
    render(<Harness suggestions={["여행", "병원"]} />);
    await user.type(screen.getByLabelText("태그"), "여");
    await user.click(screen.getByRole("button", { name: "#여행" }));
    expect(value()).toBe("여행");
    expect(screen.queryByRole("group", { name: "기존 태그" })).not.toBeInTheDocument();
  });

  it("10개가 차면 입력칸을 막는다", () => {
    render(<Harness initial={Array.from({ length: 10 }, (_, i) => `t${i}`)} />);
    expect(screen.getByLabelText("태그")).toBeDisabled();
  });
});
