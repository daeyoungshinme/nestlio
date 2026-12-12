import { shiftYearMonth } from "@/utils/date";
import { formatYearMonth } from "@/utils/format";
import type { LoanOut } from "@/types";

/** 만기를 강조하기 시작하는 시점 — 백엔드 `settings.loan_maturity_alert_months`와 같은 값. */
const NOTICE_MONTHS = 3;

type MaturityFields = Pick<LoanOut, "balance" | "origination_year_month" | "term_months" | "repayment_method">;

/** 대출 행에 보일 만기. 대출연월·기간이 없으면 null. 나눠 갚는 방식은 만기에 저절로 끝나므로 강조하지 않는다
 * (백엔드 `has_lump_at_maturity`와 같은 기준). */
export function loanMaturity(loan: MaturityFields, currentMonth: string): { label: string; caution: boolean } | null {
  if (!loan.origination_year_month || !loan.term_months || loan.term_months <= 0 || Number(loan.balance) <= 0) return null;
  const month = shiftYearMonth(loan.origination_year_month, loan.term_months);
  const label = `만기 ${formatYearMonth(month)}`;
  // "YYYY-MM"은 문자열 비교가 곧 시간 순서다
  if (month < currentMonth) return { label: `${label} 지남 — 연장했으면 대출기간을 고쳐 주세요`, caution: true };
  const lump = loan.repayment_method === null || loan.repayment_method === "bullet" || loan.repayment_method === "other";
  return { label, caution: lump && month <= shiftYearMonth(currentMonth, NOTICE_MONTHS) };
}
