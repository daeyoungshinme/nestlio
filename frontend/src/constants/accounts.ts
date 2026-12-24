import type { AccountRole } from "@/types";

/** 항목이 적을 때 유형별로 접어두면 오히려 한눈에 보기 어려워지므로, 이 개수 이상일 때만 그룹핑한다. */
export const GROUP_THRESHOLD = 5;

/** 자산 행 카드는 휴대폰에서 한 줄에 한 장이라 계좌가 열 개 넘으면 화면 몇 장이 된다 — 묶음마다 이만큼만 보이고 나머지는
 * "N개 더 보기"로 펼친다(`common/CappedList`). */
export const ROWS_VISIBLE = 5;

/** 계좌 용도 라벨 — 백엔드 `ACCOUNT_ROLE_LABELS`와 같게 둔다. */
export const ACCOUNT_ROLES: AccountRole[] = ["salary", "fixed", "living", "allowance", "other"];

/** 한 사람의 돈이 드나드는 통장이라 소유자가 있어야 하는 용도(백엔드 `OWNER_REQUIRED_ROLES`). */
export const OWNER_REQUIRED_ROLES: ReadonlySet<AccountRole> = new Set(["salary", "allowance"]);

export const ACCOUNT_ROLE_LABELS: Record<AccountRole, string> = {
  salary: "월급통장",
  fixed: "고정비 통장",
  living: "생활비 통장",
  allowance: "용돈 통장",
  other: "기타",
};
