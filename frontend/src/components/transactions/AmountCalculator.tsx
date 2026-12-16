import { useId, useState } from "react";
import { amountInputProps } from "@/components/common/AmountInput";
import { INPUT_SM } from "@/constants/inputStyles";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { calcAmount, type AmountOp } from "@/utils/amountCalc";
import { accentOutlineClass, errorMessageTextClass } from "@/utils/colors";
import { formatKrw } from "@/utils/format";

const OPS: { op: AmountOp; button: string; sign: string; label: string; unit: string }[] = [
  { op: "add", button: "+ 더하기", sign: "+", label: "더할 돈", unit: "원" },
  { op: "subtract", button: "− 빼기", sign: "−", label: "뺄 돈", unit: "원" },
  { op: "divide", button: "÷ 나눠 내기", sign: "÷", label: "나눠 낼 사람 수", unit: "명" },
];

/** 거래 폼 금액 칸 아래의 간단 계산(영수증 여러 장 더하기, 따로 받은 돈 빼기, 더치페이 나누기). 숫자 키패드엔 연산 키가 없어
 * 버튼으로 연다. 적는 대로 금액 칸에 바로 들어간다 — "적용" 버튼을 두면 누르지 않고 저장해 틀린 금액이 남는다.
 * 금액 칸이 다른 데서 바뀌면(직접 고침·자주 쓰는 항목) 계산을 접는다. */
export default function AmountCalculator({ amount, onChange }: { amount: string; onChange: (amount: string) => void }) {
  const inputId = useId();
  const [calc, setCalc] = useState<{ op: AmountOp; base: string; operand: string } | null>(null);
  if (calc && calcAmount(calc.base, calc.op, calc.operand) !== amount) {
    setCalc(null);
    return null;
  }
  if (!calc && !(Number(amount) > 0)) return null;

  // 이미 계산한 뒤 다시 누르면 지금 금액에서 이어서 계산하고, 값을 안 적은 같은 버튼은 접는다.
  const press = (op: AmountOp) => {
    if (calc?.op === op && !calc.operand) setCalc(null);
    else setCalc({ op, base: amount || (calc?.base ?? ""), operand: "" });
    if (calc && !amount) onChange(calc.base);
  };
  const changeOperand = (operand: string) => {
    if (!calc) return;
    setCalc({ ...calc, operand });
    onChange(calcAmount(calc.base, calc.op, operand));
  };
  const active = calc && OPS.find((o) => o.op === calc.op);

  return (
    <div className="-mt-1 flex flex-col gap-2">
      <div role="group" aria-label="계산기" className="flex flex-wrap gap-2">
        {OPS.map((o) => (
          <button
            key={o.op}
            type="button"
            aria-pressed={calc?.op === o.op}
            onClick={() => press(o.op)}
            className={`${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full px-3 py-1 text-xs ${
              calc?.op === o.op
                ? accentOutlineClass()
                : "border border-gray-200 text-gray-600 dark:border-gray-700 dark:text-gray-300"
            }`}
          >
            {o.button}
          </button>
        ))}
      </div>
      {calc && active && (
        <div className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-300">
          <label htmlFor={inputId} className="shrink-0">
            {formatKrw(calc.base)} {active.sign}
            <span className="sr-only"> {active.label}</span>
          </label>
          <input
            key={`${calc.op}:${calc.base}`}
            id={inputId}
            // 버튼을 눌러 연 칸이라 바로 적을 수 있게 포커스를 옮긴다
            ref={focusOnMount}
            placeholder={active.label}
            {...amountInputProps(calc.operand, changeOperand)}
            className={`${INPUT_SM} min-w-0 flex-1`}
          />
          <span className="shrink-0">{active.unit}</span>
        </div>
      )}
      {calc && !amount && (
        <p role="alert" className={`text-xs ${errorMessageTextClass()}`}>
          빼는 돈이 원래 금액보다 작아야 해요.
        </p>
      )}
    </div>
  );
}

// 모듈 함수라 렌더마다 다시 불리지 않는다(칸이 새로 생길 때만)
function focusOnMount(el: HTMLInputElement | null) {
  el?.focus();
}
