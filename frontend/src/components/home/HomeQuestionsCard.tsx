import { Link } from "react-router-dom";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { ledgerQuestionsLink } from "@/constants/routes";
import { useOpenTransactionQuestions } from "@/hooks/useOpenTransactionQuestions";
import { questionCounts } from "@/utils/transactionQuestions";
import type { UserOut } from "@/types";

/** 홈 "배우자와 물어본 내역" — 배우자가 물었는데 내가 아직 답하지 않은 질문, 아니면 답이 온 내 질문이 있을 때만 한 줄.
 * 누르면 가계부의 물어본 내역 목록(`?questions=open`). 두 사람일 때만 묻는다. 보조 위젯이라 로딩 중·실패·없으면 그리지 않는다. */
export default function HomeQuestionsCard({ users, meId }: { users?: readonly UserOut[]; meId?: string }) {
  const couple = users?.length === 2;
  const { data } = useOpenTransactionQuestions(couple);
  const { toAnswer, answered } = questionCounts(data, meId);
  if (!couple || (toAnswer === 0 && answered === 0)) return null;

  return (
    <Link to={ledgerQuestionsLink()} className={NOTICE_ROW_CLASS}>
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          {toAnswer > 0 ? `배우자가 물어본 내역 ${toAnswer}건` : `물어본 내역에 답이 왔어요 ${answered}건`}
        </p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {toAnswer > 0
            ? answered > 0
              ? `답이 온 내 질문도 ${answered}건 있어요`
              : "가계부에서 답해 주세요"
            : "확인하고 해결했어요를 눌러 주세요"}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">
        {toAnswer > 0 ? "답하기" : "보기"}
      </span>
    </Link>
  );
}
