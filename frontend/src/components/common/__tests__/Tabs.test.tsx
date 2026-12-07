import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import Tabs from "@/components/common/Tabs";

const TABS = ["이번 달", "연간"] as const;

function Harness({ variant }: { variant: "pill" | "underline" }) {
  const [active, setActive] = useState<(typeof TABS)[number]>("이번 달");
  return <Tabs tabs={TABS} activeTab={active} onChange={setActive} variant={variant} />;
}

describe.each(["pill", "underline"] as const)("Tabs (%s)", (variant) => {
  it("누른 탭을 선택하고 선택된 탭만 Tab 순서에 둔다", async () => {
    const user = userEvent.setup();
    render(<Harness variant={variant} />);
    const [month, year] = screen.getAllByRole("tab");
    expect(screen.getByRole("tablist")).toBeInTheDocument();
    expect(month).toHaveAttribute("aria-selected", "true");
    expect(month).toHaveAttribute("tabindex", "0");
    expect(year).toHaveAttribute("tabindex", "-1");

    await user.click(year);

    expect(year).toHaveAttribute("aria-selected", "true");
    expect(month).toHaveAttribute("aria-selected", "false");
    expect(year).toHaveAttribute("tabindex", "0");
  });
});
