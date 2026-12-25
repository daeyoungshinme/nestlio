import type { ReactNode } from "react";

/** 안내 목록 안의 한 줄 — 누르면 그 화면으로 가는 링크·버튼이 함께 쓴다. */
export const NOTICE_ROW_CLASS =
  "flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-gray-50 dark:hover:bg-gray-800";

/** 홈 위쪽 "확인할 것" — 조건이 맞을 때만 그려지는 안내(예상 금액·정산·잔액 부족·만기·카드 실적·다음 달 큰 지출·월말 정리)를
 * 카드 한 장에 한 줄씩 모은다. 줄마다 따로 카드였을 때는 월말에 여섯 장이 쌓여 목표 카드가 화면 밖으로 밀렸다.
 * 줄은 각자 자기 조건으로 null을 돌려주므로 목록은 그 결과를 모른다 — 모두 비면 `empty:hidden`으로 틀째 숨긴다
 * (자식 사이에 공백 텍스트를 두지 않는다). */
export default function HomeNoticeList({ children }: { children: ReactNode }) {
  return (
    <section
      aria-label="확인할 것"
      className="card-overflow divide-y divide-gray-100 dark:divide-gray-800 empty:hidden"
    >
      {children}
    </section>
  );
}
