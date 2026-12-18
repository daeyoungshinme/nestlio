import { Link } from "react-router-dom";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { accountsSectionLink } from "@/constants/routes";
import { daysUntil, isMaturityNear, maturityLabel } from "@/utils/maturity";
import type { SavingsProductOut } from "@/types";

/** 홈 "예적금 만기" — 만기가 30일 안이거나 지난 상품이 있을 때만 한 줄로 보이고 자산 › 저축·투자로 잇는다. 첫 화면 묶음의
 * 상품 목록만 쓰므로 따로 요청하지 않는다(예상 금액은 자산 화면이 보여준다). */
export default function HomeMaturityCard({ products, today }: { products?: readonly SavingsProductOut[]; today: string }) {
  const due = (products ?? [])
    .flatMap((p) => (p.maturity_date ? [{ name: p.name, daysLeft: daysUntil(p.maturity_date, today) }] : []))
    .filter((p) => isMaturityNear(p.daysLeft))
    .sort((a, b) => a.daysLeft - b.daysLeft);
  if (due.length === 0) return null;

  return (
    <Link
      to={accountsSectionLink("저축·투자")}
      className={NOTICE_ROW_CLASS}
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">예적금 만기</p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {due[0].name} {maturityLabel(due[0].daysLeft)}
          {due.length > 1 ? ` 외 ${due.length - 1}건` : ""}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">확인하기</span>
    </Link>
  );
}
