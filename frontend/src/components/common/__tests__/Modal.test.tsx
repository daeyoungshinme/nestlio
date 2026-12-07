import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import Modal from "@/components/common/Modal";

function Harness({ closeOnBackdrop = false, nested = false }: { closeOnBackdrop?: boolean; nested?: boolean }) {
  const [open, setOpen] = useState(false);
  const [inner, setInner] = useState(nested);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        열기
      </button>
      {open && (
        <Modal title="거래 수정" onClose={() => setOpen(false)} closeOnBackdrop={closeOnBackdrop}>
          <input aria-label="금액" />
          <button type="button">저장</button>
          {inner && (
            <Modal title="삭제 확인" onClose={() => setInner(false)}>
              <button type="button">확인</button>
            </Modal>
          )}
        </Modal>
      )}
    </>
  );
}

describe("Modal", () => {
  it("열리면 첫 입력에 포커스하고 Tab·Shift+Tab이 모달 안에서 돈다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "열기" }));

    const close = screen.getByRole("button", { name: "닫기" });
    expect(close).toHaveFocus(); // 제목 줄의 닫기 버튼이 첫 포커스 대상

    await user.tab();
    expect(screen.getByLabelText("금액")).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "저장" })).toHaveFocus();
    await user.tab(); // 마지막에서 Tab → 처음으로
    expect(close).toHaveFocus();
    await user.tab({ shift: true }); // 처음에서 Shift+Tab → 마지막으로
    expect(screen.getByRole("button", { name: "저장" })).toHaveFocus();
  });

  it("Esc로 닫고 연 버튼에 포커스를 돌려준다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const opener = screen.getByRole("button", { name: "열기" });
    await user.click(opener);

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
    expect(document.body.style.overflow).toBe("");
  });

  it("겹친 모달은 Esc 한 번에 맨 위만 닫는다", async () => {
    const user = userEvent.setup();
    render(<Harness nested />);
    await user.click(screen.getByRole("button", { name: "열기" }));
    expect(screen.getAllByRole("dialog")).toHaveLength(2);

    await user.keyboard("{Escape}");

    expect(screen.getAllByRole("dialog")).toHaveLength(1);
    expect(screen.getByRole("dialog", { name: "거래 수정" })).toBeInTheDocument();
  });

  it("closeOnBackdrop이면 바깥을 눌러 닫고, 안쪽 클릭은 닫지 않는다", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <Modal title="필터" onClose={onClose} closeOnBackdrop>
        <p>내용</p>
      </Modal>,
    );

    await user.click(screen.getByText("내용"));
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole("dialog").parentElement!);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("열려 있는 동안 뒤 화면 스크롤을 잠근다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "열기" }));
    expect(document.body.style.overflow).toBe("hidden");
  });
});
