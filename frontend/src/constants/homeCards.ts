import type { HomeCardId } from "@/types";

/** 홈에서 각자 숨길 수 있는 카드 — 홈에 그려지는 순서(백엔드 `home_layout_service.HOME_CARD_IDS`와 같은 값).
 * 잡 멈춤·실패 배너, 대표 목표, 이번 달 흐름은 늘 보인다. */
export const HOME_CARD_FIELDS: { id: HomeCardId; label: string; hint?: string }[] = [
  { id: "retrospective", label: "월초 지난달 돌아보기", hint: "매달 1~7일에만 보여요" },
  { id: "settlement", label: "확인할 것 · 지난달 부부 정산" },
  { id: "questions", label: "확인할 것 · 배우자와 물어본 내역" },
  { id: "gift_followup", label: "확인할 것 · 경조사 장부에 적기", hint: "경조사 일정이 지나고 2주 동안" },
  { id: "low_balance", label: "확인할 것 · 통장 잔액 부족 예고" },
  { id: "maturity", label: "확인할 것 · 예적금 만기" },
  { id: "card_target", label: "확인할 것 · 카드 실적", hint: "말일 열흘 전부터" },
  { id: "upcoming_expense", label: "확인할 것 · 다음 달 큰 지출", hint: "말일 열흘 전부터" },
  { id: "month_close", label: "확인할 것 · 월말 정리", hint: "말일 사흘 전부터 다음 달 7일까지" },
  { id: "today_schedule", label: "오늘 일정" },
  { id: "todos", label: "할일" },
  { id: "allowance", label: "각자 용돈" },
  { id: "coaching", label: "코칭 한마디" },
  { id: "review_links", label: "절감 점검·결산 바로가기" },
];
