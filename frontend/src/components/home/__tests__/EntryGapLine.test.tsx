import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import EntryGapLine, { entryGapDays } from "@/components/home/EntryGapLine";

describe("entryGapDays", () => {
  it("counts days since the last entry", () => {
    expect(entryGapDays("2026-12-12", "2026-12-15")).toBe(3);
    expect(entryGapDays("2026-11-30", "2026-12-01")).toBe(1);
    expect(entryGapDays(null, "2026-12-15")).toBeNull();
    expect(entryGapDays("2026-12-16", "2026-12-15")).toBeNull();
  });
});

describe("EntryGapLine", () => {
  it("stays hidden for a short gap or a household with no entries", () => {
    const { container, rerender } = render(<EntryGapLine lastRecordedOn="2026-12-13" today="2026-12-15" onAdd={() => {}} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<EntryGapLine lastRecordedOn={null} today="2026-12-15" onAdd={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says how long nothing was written and opens quick add", () => {
    const onAdd = vi.fn();
    render(<EntryGapLine lastRecordedOn="2026-12-11" today="2026-12-15" onAdd={onAdd} />);
    expect(screen.getByText(/12월 11일 뒤로 4일째 새로 적은 내역이 없어요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "지금 적기" }));
    expect(onAdd).toHaveBeenCalledOnce();
  });
});
