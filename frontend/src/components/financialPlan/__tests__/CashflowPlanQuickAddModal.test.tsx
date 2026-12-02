import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CashflowPlanItemOut } from "@/types";

const loaded = { data: [], error: null, isError: false, isLoading: false, refetch: vi.fn() };
const failed = { data: undefined, error: new Error(""), isError: true, isLoading: false, refetch: vi.fn() };
const useAccounts = vi.fn();

vi.mock("@/hooks/useReferenceData", () => ({
  useAccounts: () => useAccounts(),
  useSavingsProducts: () => loaded,
  useUsers: () => loaded,
}));
vi.mock("@/hooks/useInvalidateTransactionRelated", () => ({
  useCreateTransaction: () => ({ isPending: false, mutate: vi.fn(), mutateAsync: vi.fn() }),
}));
vi.mock("@/stores/authStore", () => ({
  useAuthStore: (select: (state: { userId: string }) => unknown) => select({ userId: "me" }),
}));
const { formProps } = vi.hoisted(() => ({ formProps: vi.fn() }));
vi.mock("@/components/transactions/TransactionForm", () => ({
  default: (props: unknown) => {
    formProps(props);
    return <p>입력 양식</p>;
  },
}));

const { default: CashflowPlanQuickAddModal } = await import("@/components/financialPlan/CashflowPlanQuickAddModal");

const item = { id: 1, name: "월세", amount: "500000", section: "fixed", category_id: 2 } as CashflowPlanItemOut;

function renderModal(target: CashflowPlanItemOut = item) {
  render(<CashflowPlanQuickAddModal item={target} categories={[]} onClose={vi.fn()} onAdded={vi.fn()} />);
}

const prefilledOwner = () => {
  const props = formProps.mock.lastCall?.[0] as { initialValues: { owner_user_id: string } } | undefined;
  return props?.initialValues.owner_user_id;
};

// 참조 데이터 조회가 실패하면 스켈레톤에 영원히 갇히지 않고 에러·다시 시도를 보여야 한다.
describe("CashflowPlanQuickAddModal", () => {
  it("shows an error instead of a permanent skeleton when a lookup fails", () => {
    useAccounts.mockReturnValue(failed);
    renderModal();
    expect(screen.getByText("입력 양식을 불러오지 못했습니다.")).toBeInTheDocument();
    expect(screen.queryByText("입력 양식")).not.toBeInTheDocument();
  });

  // 계획 항목에서 여는 폼도 새 거래다 — 수정 모드로 열면 메모 카테고리 제안·마지막 결제 기억이 꺼진다.
  it("opens the form as a new transaction without the quick-pick chips", () => {
    useAccounts.mockReturnValue(loaded);
    renderModal();
    expect(formProps.mock.lastCall?.[0]).toEqual(expect.objectContaining({ isNew: true, showQuickPicks: false }));
  });

  it("shows the form once every lookup has data", () => {
    useAccounts.mockReturnValue(loaded);
    renderModal();
    expect(screen.getByText("입력 양식")).toBeInTheDocument();
  });

  // '누가 썼나'가 공통으로 미리 골라지면 계획에서 넘긴 개인 지출이 공통으로 저장된다.
  it("prefills the owner from the plan item, else me for expenses and shared for income", () => {
    useAccounts.mockReturnValue(loaded);
    renderModal({ ...item, owner_user_id: "spouse" } as CashflowPlanItemOut);
    expect(prefilledOwner()).toBe("spouse");
    renderModal({ ...item, owner_user_id: null } as CashflowPlanItemOut);
    expect(prefilledOwner()).toBe("me");
    renderModal({ ...item, section: "income", owner_user_id: null } as CashflowPlanItemOut);
    expect(prefilledOwner()).toBe("");
  });
});
