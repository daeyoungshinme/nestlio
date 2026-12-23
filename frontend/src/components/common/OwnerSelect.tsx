import { useId } from "react";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import type { UserOut } from "@/types";

interface Props {
  value: string;
  onChange: (value: string) => void;
  users: UserOut[] | undefined;
  label?: string;
  /** 기본 w-full. 인라인 레이아웃에서 폭을 좁혀야 할 때만 넘긴다 (예: "w-32"). */
  selectClassName?: string;
  /** 지금 값이 목록에 없을 때(가구에서 제외된 배우자) 그 선택지의 이름. */
  missingName?: string;
}

/** 계좌/저축상품/부동산/대출/일정/현금흐름·연간계획 폼이 공통으로 쓰는 소유자·담당자 선택 select. */
export default function OwnerSelect({
  value,
  onChange,
  users,
  label = "소유자",
  selectClassName = "w-full",
  missingName,
}: Props) {
  const id = useId();
  // 가구에서 제외된 배우자는 목록(/users)에 없다 — 선택지가 없으면 select가 "공통"으로 보이면서 값은 그 사람으로
  // 남아, 보이는 것과 저장되는 것이 달라진다. 그 사람을 선택지로 남겨 둔다.
  const missing = value !== "" && users !== undefined && !users.some((u) => u.id === value);
  return (
    <div>
      <label htmlFor={id} className={`block mb-1 font-medium ${LABEL_SM}`}>
        {label}
      </label>
      <select
        id={id}
        className={`${INPUT_SM} ${selectClassName}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">공통</option>
        {users?.map((u) => (
          <option key={u.id} value={u.id}>
            {u.display_name}
          </option>
        ))}
        {missing && <option value={value}>{missingName ? `${missingName} (가구에서 나감)` : "가구에서 나간 사람"}</option>}
      </select>
    </div>
  );
}
