import Modal from "@/components/common/Modal";
import TransactionQuestionModal from "@/components/transactions/TransactionQuestionModal";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useOpenTransactionQuestions } from "@/hooks/useOpenTransactionQuestions";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";
import { questionCounts, questionTxLine } from "@/utils/transactionQuestions";
import type { TransactionQuestionOut } from "@/types";

interface Props {
  meId: string | undefined;
  /** 목록 창 — 홈 "확인할 것" 링크(`?questions=open`)도 열어서 가계부가 쥔다. */
  listOpen: boolean;
  onListOpenChange: (open: boolean) => void;
  /** 열어 둔 질문 하나 — 알림함 링크(`?question=<id>`)도 연다. */
  questionId: number | null;
  onQuestionChange: (questionId: number | null) => void;
}

/** 가계부 탭 위 한 줄 "물어본 내역 N건"(해결 안 된 질문이 있을 때만, 두 사람인 가구에서만 그린다). 질문은 달을 가리지 않아
 * 보고 있는 달과 상관없이 모두 센다. 누르면 목록 창, 항목을 누르면 그 질문 창. 보조 안내라 조회에 실패하면 줄을 그리지 않는다. */
export default function TransactionQuestionsCard({ meId, listOpen, onListOpenChange, questionId, onQuestionChange }: Props) {
  const { data } = useOpenTransactionQuestions(true);
  const questions = data ?? [];
  const { toAnswer } = questionCounts(questions, meId);

  return (
    <>
      {questions.length > 0 && (
        <button
          type="button"
          onClick={() => onListOpenChange(true)}
          className={`w-full rounded-lg px-3 py-2 text-left text-sm ${TOUCH_TARGET_MIN_HEIGHT} ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}
        >
          물어본 내역 {questions.length}건{toAnswer > 0 ? ` · 내가 답할 것 ${toAnswer}건` : ""} · 보기
        </button>
      )}
      {listOpen && data && (
        <QuestionListModal
          questions={questions}
          meId={meId}
          onPick={(id) => onQuestionChange(id)}
          onClose={() => onListOpenChange(false)}
        />
      )}
      {questionId !== null && (
        <TransactionQuestionModal
          target={{ questionId }}
          meId={meId}
          onClose={() => onQuestionChange(null)}
          // 그날로 가면 목록 창도 닫는다 — 남으면 고른 날짜를 가린다.
          onNavigate={() => onListOpenChange(false)}
        />
      )}
    </>
  );
}

function statusLabel(q: TransactionQuestionOut, meId: string | undefined): string {
  if (q.asked_by_id === meId) return q.answer === null ? "답을 기다려요" : "답이 왔어요";
  return q.answer === null ? "내가 답할 차례" : "답했어요";
}

function QuestionListModal({
  questions,
  meId,
  onPick,
  onClose,
}: {
  questions: TransactionQuestionOut[];
  meId: string | undefined;
  onPick: (questionId: number) => void;
  onClose: () => void;
}) {
  return (
    <Modal onClose={onClose} title="물어본 내역">
      <div className="overflow-y-auto p-6">
        {questions.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-gray-400">해결 안 된 질문이 없어요.</p>
        ) : (
          <ul className="divide-y divide-gray-100 dark:divide-gray-800">
            {questions.map((q) => (
              <li key={q.id}>
                <button
                  type="button"
                  onClick={() => onPick(q.id)}
                  className={`w-full py-2 text-left ${TOUCH_TARGET_MIN_HEIGHT} hover:bg-gray-50 dark:hover:bg-gray-800 rounded-lg px-2 -mx-2`}
                >
                  <span className="block text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{q.body}</span>
                  <span className="block text-xs text-gray-500 dark:text-gray-400 truncate">
                    {q.transaction ? questionTxLine(q.transaction) : "지운 내역"} · {statusLabel(q, meId)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Modal>
  );
}
