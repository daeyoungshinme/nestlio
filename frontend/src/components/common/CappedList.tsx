import { useState } from "react";
import type { ReactNode } from "react";
import ShowMoreToggle from "@/components/common/ShowMoreToggle";

interface Props<T> {
  items: T[];
  /** 처음에 보일 개수 — 넘으면 나머지는 "N개 더 보기"로 펼친다. */
  limit: number;
  /** 보이는 항목을 그린다(감싸는 격자·목록 모양은 부르는 쪽이 정한다). */
  children: (visible: T[]) => ReactNode;
  noun?: string;
  unit?: string;
}

/** 목록의 앞 몇 개만 그리고 아래에 펼치기 버튼(`ShowMoreToggle`)을 붙인다. limit 이하면 버튼 없이 다 그린다. */
export default function CappedList<T>({ items, limit, children, noun, unit }: Props<T>) {
  const [expanded, setExpanded] = useState(false);
  const hidden = items.length - limit;
  return (
    <>
      {children(expanded || hidden <= 0 ? items : items.slice(0, limit))}
      {hidden > 0 && (
        <ShowMoreToggle
          expanded={expanded}
          hiddenCount={hidden}
          noun={noun}
          unit={unit}
          onToggle={() => setExpanded((v) => !v)}
        />
      )}
    </>
  );
}
