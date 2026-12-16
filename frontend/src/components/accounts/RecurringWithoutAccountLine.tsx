import { Link } from "react-router-dom";
import { recurringManageLink } from "@/constants/routes";
import { useRecurringWithoutAccount } from "@/hooks/useRecurringWithoutAccount";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";

/** 자산 › 계좌 맨 위 한 줄 — 통장이 정해지지 않은 반복 내역이 있을 때만. 보조 안내라 로딩 중·실패면 그리지 않는다. */
export default function RecurringWithoutAccountLine() {
  const items = useRecurringWithoutAccount();
  if (items.length === 0) return null;
  return (
    <Link
      to={recurringManageLink()}
      className={`block rounded-lg px-3 py-2.5 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}
    >
      <span className="font-medium">
        {items[0].name}
        {items.length > 1 ? ` 외 ${items.length - 1}건` : ""}의 통장이 정해지지 않았어요.
      </span>{" "}
      그동안은 자동으로 기록돼도 통장 잔액이 바뀌지 않아요. <span className="underline">통장 정하기</span>
    </Link>
  );
}
