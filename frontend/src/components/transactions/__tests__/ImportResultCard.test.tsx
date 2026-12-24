import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ImportResultCard from "@/components/transactions/ImportResultCard";
import type { ImportResultOut } from "@/types";

describe("ImportResultCard", () => {
  // 형식이 틀린 CSV면 건너뛴 행이 수백 줄이라 5줄만 보이고, 펼치면 전부 보인다.
  it("caps the skipped-row list and expands to every row", () => {
    const result = {
      created: 0,
      created_ids: [],
      auto_categorized: [],
      merged: [],
      unmatched_accounts: [],
      unmatched_owners: [],
      unmatched_cards: [],
      unmatched_project_items: [],
      updated: 0,
      skipped: Array.from({ length: 25 }, (_, i) => ({ line: i + 2, reason: "날짜 형식 오류" })),
    } as unknown as ImportResultOut;
    render(<ImportResultCard result={result} />);
    expect(screen.getAllByText(/행: 날짜 형식 오류/)).toHaveLength(5);
    fireEvent.click(screen.getByRole("button", { name: "20건 더 보기" }));
    expect(screen.getAllByText(/행: 날짜 형식 오류/)).toHaveLength(25);
  });

  it("caps auto-categorized rows and merged groups the same way", () => {
    const result = {
      created: 30,
      created_ids: [],
      skipped: [],
      auto_categorized: Array.from({ length: 8 }, (_, i) => ({
        line: i + 2,
        description: `가게${i}`,
        category_name: "식비",
        source: "keyword",
      })),
      merged: Array.from({ length: 7 }, (_, i) => ({ lines: [i * 2 + 2, i * 2 + 3], description: `점심${i}`, amount: "1000" })),
      unmatched_accounts: [],
      unmatched_owners: [],
      unmatched_cards: [],
      unmatched_project_items: [],
      updated: 0,
    } as unknown as ImportResultOut;
    render(<ImportResultCard result={result} />);
    expect(screen.getAllByText(/→ 식비/)).toHaveLength(5);
    expect(screen.getByRole("button", { name: "3건 더 보기" })).toBeInTheDocument();
    expect(screen.getAllByText(/행 점심/)).toHaveLength(5);
    fireEvent.click(screen.getByRole("button", { name: "2묶음 더 보기" }));
    expect(screen.getAllByText(/행 점심/)).toHaveLength(7);
  });

  it("lists rows whose category was inferred from the memo", () => {
    const result: ImportResultOut = {
      created: 2,
      created_ids: [1, 2],
      skipped: [],
      auto_categorized: [{ line: 3, description: "스타벅스 강남점", category_name: "식비", source: "keyword" }],
      merged: [],
      unmatched_accounts: [],
      unmatched_owners: [],
      unmatched_cards: [],
      unmatched_project_items: [],
      updated: 0,
    };
    render(<ImportResultCard result={result} />);
    expect(screen.getByText("1건은 메모를 보고 카테고리를 자동으로 정했어요")).toBeInTheDocument();
    expect(screen.getByText("3행 스타벅스 강남점 → 식비 (가맹점)")).toBeInTheDocument();
  });

  // 예상 금액으로 자동 기록된 청구서를 파일 금액으로 고친 건수.
  it("shows how many estimated amounts the file confirmed", () => {
    const result: ImportResultOut = {
      created: 1,
      created_ids: [1],
      skipped: [],
      auto_categorized: [],
      merged: [],
      unmatched_accounts: [],
      unmatched_owners: [],
      unmatched_cards: [],
      unmatched_project_items: [],
      updated: 0,
      confirmed: 2,
    };
    render(<ImportResultCard result={result} />);
    expect(screen.getByText(/2건 실제 금액 확인/)).toBeInTheDocument();
  });

  it("lists rows merged into one transaction", () => {
    const result: ImportResultOut = {
      created: 1,
      created_ids: [1],
      skipped: [],
      auto_categorized: [],
      merged: [{ lines: [1, 2], description: "점심", amount: "12000.00" }],
      unmatched_accounts: ["없는카드"],
      unmatched_owners: ["모르는사람"],
      unmatched_cards: ["없는카드2"],
      unmatched_project_items: ["없는항목"],
      updated: 3,
    };
    render(<ImportResultCard result={result} />);
    expect(screen.getByText("같은 날 비슷한 메모 1묶음은 금액을 합쳐 한 건으로 만들었어요")).toBeInTheDocument();
    expect(screen.getByText(/1·2행 점심 →/)).toBeInTheDocument();
    expect(screen.getByText(/계좌 없이 넣었어요: 없는카드/)).toBeInTheDocument();
    expect(screen.getByText(/공통으로 넣었어요: 모르는사람/)).toBeInTheDocument();
    expect(screen.getByText(/카드 없이 넣었어요: 없는카드2/)).toBeInTheDocument();
    expect(screen.getByText(/묶음 없이 넣었어요: 없는항목/)).toBeInTheDocument();
    expect(screen.getByText(/3건 채움/)).toBeInTheDocument();
  });
});
