import { useEffect, useLayoutEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { currentYearMonth } from "@/utils/date";

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const YEAR_MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;
/** 가계부가 읽고 지우는 일회성 파라미터 전부 — 한 replace로 함께 지운다. `month`는 여기 없다 — 보고 있는 달이라 남긴다. */
const LEDGER_LINK_PARAMS = ["date", "category", "recurring", "tag", "q", "settlement", "question", "questions", "ask"] as const;
/** 보고 있는 달 — 상태로만 쥐면 다른 화면에 다녀오거나 뒤로가기·새로고침할 때 이번 달로 돌아갔다. */
export const LEDGER_MONTH_PARAM = "month";

export interface LedgerDeepLinkHandlers {
  /** `?date=YYYY-MM-DD` — 옛 일정 경로 리다이렉트·알림 딥링크. 그 날을 고른다. */
  onDate: (date: string) => void;
  /** `?category=<id>[&month=YYYY-MM]` — 코칭·절감 점검의 "이 카테고리 지출 보기". 달은 이 훅이 `?month=`에 남긴다. */
  onCategory: (categoryId: number, yearMonth: string | null) => void;
  /** `?recurring=manage` — 계획 탭의 "반복 거래 규칙 수정하기"(`recurringManageLink`). */
  onRecurringManage: () => void;
  /** `?tag=<id>[&q=<태그 이름>]` — 설정 › 태그의 "거래 보기"(`ledgerTagLink`). 그 태그로 거르고, 이름이 있으면 전체 기간에서
   * 찾는다(한 달 보기로는 다른 달에 붙은 태그를 못 본다). */
  onTag: (tagId: number, query: string | null) => void;
  /** `?q=<검색어>`만 — 절감 점검의 가게별 지출(`ledgerSearchLink`). 전체 기간에서 찾는다. */
  onSearch: (query: string) => void;
  /** `?settlement=YYYY-MM` — 정산 알림·월간 메일의 "정산하기". 그 달로 가서 정산 창을 연다. */
  onSettlement: (yearMonth: string) => void;
  /** `?question=<id>` — 거래 확인 요청 알림·메일(`ledgerQuestionLink`). 그 질문 창을 연다(달은 바꾸지 않는다 — 질문은 달을 가리지 않는다). */
  onQuestion: (questionId: number) => void;
  /** `?questions=open` — 홈 "확인할 것"의 물어본 내역 줄(`ledgerQuestionsLink`). 해결 안 된 질문 목록을 연다. */
  onOpenQuestions: () => void;
  /** `?ask=<거래 id>` — 큰 지출 알림의 "물어보기"(`ledgerAskLink`). 그 거래의 물어보기 창을 연다(달은 바꾸지 않는다). */
  onAsk: (transactionId: number) => void;
}

/** 딥링크가 가리키는 달(날짜 → 정산 달), 없으면 null. */
function linkedMonth(searchParams: URLSearchParams): string | null {
  const d = searchParams.get("date");
  if (d && ISO_DATE_RE.test(d)) return d.slice(0, 7);
  const settlement = searchParams.get("settlement");
  if (settlement && YEAR_MONTH_RE.test(settlement)) return settlement;
  return null;
}

/** 가계부가 보는 달 — 딥링크가 가리키는 달, 아니면 `?month=`, 아니면 이번 달. 딥링크를 지우기 전 첫 렌더부터 그 달을 받는다
 * (이번 달을 먼저 받았다가 바꾸지 않게) — 지울 때 같은 달을 `?month=`에 남긴다. */
export function ledgerMonth(searchParams: URLSearchParams): string {
  const ym = searchParams.get(LEDGER_MONTH_PARAM);
  return linkedMonth(searchParams) ?? (ym && YEAR_MONTH_RE.test(ym) ? ym : currentYearMonth());
}

/** 가계부 딥링크를 한 곳에서 소비한다 — 있는 것만 처리하고 처리할 수 없는 값까지 **한 번의 replace로** 지운다.
 * 파라미터마다 `useConsumeSearchParam`을 따로 두면 같은 틱에 온 둘의 replace가 서로의 삭제를 덮어써 하나가 URL에 남는다
 * (새로고침하면 같은 링크를 다시 읽는다). 이미 마운트된 상태에서 파라미터만 바뀌어도 다시 처리한다. */
export function useLedgerDeepLinks(handlers: LedgerDeepLinkHandlers): void {
  const [searchParams, setSearchParams] = useSearchParams();
  const handlersRef = useRef(handlers);
  const searchParamsRef = useRef(searchParams);
  const setSearchParamsRef = useRef(setSearchParams);
  useLayoutEffect(() => {
    handlersRef.current = handlers;
    searchParamsRef.current = searchParams;
    setSearchParamsRef.current = setSearchParams;
  });

  // 값이 바뀔 때만 다시 돈다 — 무관한 파라미터(?view= 등) 변경에는 반응하지 않게 키를 문자열로 만든다.
  const linkKey = LEDGER_LINK_PARAMS.map((n) => `${n}=${searchParams.get(n) ?? ""}`).join("&");
  useEffect(() => {
    const params = searchParamsRef.current;
    if (!LEDGER_LINK_PARAMS.some((n) => params.has(n))) return;
    const { onDate, onCategory, onRecurringManage, onTag, onSearch, onSettlement, onQuestion, onOpenQuestions, onAsk } =
      handlersRef.current;

    const date = params.get("date");
    if (date && ISO_DATE_RE.test(date)) onDate(date);
    const rawCategory = params.get("category");
    if (rawCategory !== null) {
      const categoryId = Number(rawCategory);
      const ym = params.get("month");
      if (Number.isInteger(categoryId) && categoryId > 0) onCategory(categoryId, ym && YEAR_MONTH_RE.test(ym) ? ym : null);
    }
    if (params.get("recurring") === "manage") onRecurringManage();
    const rawTag = params.get("tag");
    if (rawTag !== null) {
      const tagId = Number(rawTag);
      if (Number.isInteger(tagId) && tagId > 0) onTag(tagId, params.get("q")?.trim() || null);
    } else {
      const query = params.get("q")?.trim();
      if (query) onSearch(query);
    }
    const settlement = params.get("settlement");
    if (settlement && YEAR_MONTH_RE.test(settlement)) onSettlement(settlement);
    const rawQuestion = params.get("question");
    if (rawQuestion !== null) {
      const questionId = Number(rawQuestion);
      if (Number.isInteger(questionId) && questionId > 0) onQuestion(questionId);
    } else if (params.get("questions") === "open") {
      onOpenQuestions();
    }
    const rawAsk = params.get("ask");
    if (rawAsk !== null) {
      const transactionId = Number(rawAsk);
      if (Number.isInteger(transactionId) && transactionId > 0) onAsk(transactionId);
    }

    // 링크가 가리킨 달(날짜·정산)을 같은 replace로 `?month=`에 남긴다 — 따로 바꾸면 같은 틱의 두 replace가 서로를 덮어쓴다.
    // `?category=&month=`의 달은 지우지 않으니 그대로 남는다.
    const month = linkedMonth(params);
    setSearchParamsRef.current(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const n of LEDGER_LINK_PARAMS) next.delete(n);
        if (month) next.set(LEDGER_MONTH_PARAM, month);
        return next;
      },
      { replace: true },
    );
  }, [linkKey]);
}
