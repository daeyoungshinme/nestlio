import { useId } from "react";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import type { ForeignCurrency } from "@/types";
import { formatKrw } from "@/utils/format";
import {
  FOREIGN_CURRENCIES,
  FOREIGN_CURRENCY_LABEL,
  formatForeign,
  sanitizeDecimal,
  wonFromForeign,
} from "@/utils/foreignCurrency";

/** "외화로 냈어요" — 통화·외화 금액·환율을 적으면 원화 금액을 채운다(원 단위 반올림). 원화 금액은 카드 명세서 값으로
 * 다시 고칠 수 있고, 그래도 외화는 그대로 남는다. 환율은 통화마다 마지막 값을 이 기기에 기억한다(바깥 환율 API 없음). */
export default function ForeignAmountFields({
  currency,
  amount,
  rate,
  wonAmount,
  onToggle,
  onChange,
}: {
  currency: ForeignCurrency | "";
  amount: string;
  rate: string;
  wonAmount: string;
  onToggle: (on: boolean) => void;
  onChange: (patch: { foreign_currency?: ForeignCurrency; foreign_amount?: string; foreign_rate?: string }) => void;
}) {
  const id = useId();
  const on = currency !== "";
  const computed = on ? wonFromForeign(amount, rate) : "";
  return (
    <div className="col-span-2 space-y-2">
      <label className={`flex items-center gap-2 ${LABEL_SM}`}>
        <input type="checkbox" checked={on} onChange={(e) => onToggle(e.target.checked)} />
        외화로 냈어요
      </label>
      {on && (
        <>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label htmlFor={`${id}-c`} className={`block mb-1 font-medium ${LABEL_SM}`}>통화</label>
              <select
                id={`${id}-c`}
                className={`${INPUT_SM} w-full`}
                value={currency}
                onChange={(e) => onChange({ foreign_currency: e.target.value as ForeignCurrency })}
              >
                {FOREIGN_CURRENCIES.map((c) => (
                  <option key={c} value={c}>
                    {c} {FOREIGN_CURRENCY_LABEL[c]}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor={`${id}-a`} className={`block mb-1 font-medium ${LABEL_SM}`}>외화 금액</label>
              <input
                id={`${id}-a`}
                type="text"
                inputMode="decimal"
                className={`${INPUT_SM} w-full`}
                value={amount}
                onChange={(e) => onChange({ foreign_amount: sanitizeDecimal(e.target.value, 2) })}
              />
            </div>
            <div>
              <label htmlFor={`${id}-r`} className={`block mb-1 font-medium ${LABEL_SM}`}>환율(원)</label>
              <input
                id={`${id}-r`}
                type="text"
                inputMode="decimal"
                className={`${INPUT_SM} w-full`}
                value={rate}
                placeholder={`1 ${currency}당`}
                onChange={(e) => onChange({ foreign_rate: sanitizeDecimal(e.target.value, 4) })}
              />
            </div>
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {computed
              ? computed === wonAmount
                ? `${formatForeign(currency, amount)} × ${rate}원 = ${formatKrw(computed)}을 금액에 채웠어요. 카드 명세서의 원화 금액으로 고쳐도 외화는 그대로 남아요.`
                : `금액은 ${formatKrw(wonAmount)}으로 두고 외화 ${formatForeign(currency, amount)}을 함께 남겨요.`
              : amount
                ? "환율을 적으면 금액을 채워 드려요. 금액을 직접 적어도 돼요."
                : "외화 금액을 적어야 외화가 함께 남아요."}
          </p>
        </>
      )}
    </div>
  );
}
