import { useId, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  answerTransactionQuestion,
  askTransactionQuestion,
  fetchQuestionForTransaction,
  fetchTransactionQuestion,
  resolveTransactionQuestion,
} from "@/api/transactionQuestions";
import { fetchTransaction } from "@/api/transactions";
import Button from "@/components/common/Button";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { FORM_LABEL, TEXTAREA_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { accentOutlineClass } from "@/utils/colors";
import { QUESTION_EXAMPLES, QUESTION_MAX_LENGTH, questionTxLine } from "@/utils/transactionQuestions";
import { toast } from "@/utils/toast";
import type { TransactionOut, TransactionQuestionOut } from "@/types";

type Target = { transaction: TransactionOut } | { questionId: number } | { transactionId: number };

interface Props {
  target: Target;
  meId: string | undefined;
  onClose: () => void;
  /** "그날 가계부 보기"를 누르면 이 창과 함께 닫을 것(목록 창) — 없으면 이 창만 닫는다. */
  onNavigate?: () => void;
}

type BodyProps = Omit<Props, "target">;

/** 가계부 내역 하나를 배우자에게 묻고 답하는 창. 거래 수정 폼에서 열면(`transaction`) 그 거래의 열린 질문 — 없으면 묻는 칸,
 * 알림함·목록에서 열면(`questionId`) 그 질문을 보인다. 큰 지출 알림의 "물어보기"(`transactionId`)는 거래를 받아 수정 폼에서
 * 연 것처럼 그린다. 묻는 사람은 답할 수 없고(서버 400), 해결은 누구나 한다. */
export default function TransactionQuestionModal({ target, ...rest }: Props) {
  return (
    <Modal onClose={rest.onClose} title="배우자에게 물어보기">
      <div className="space-y-4 overflow-y-auto p-6">
        {"transactionId" in target ? (
          <ByTransactionId transactionId={target.transactionId} {...rest} />
        ) : (
          <QuestionBody target={target} {...rest} />
        )}
      </div>
    </Modal>
  );
}

function ByTransactionId({ transactionId, ...rest }: BodyProps & { transactionId: number }) {
  const query = useQuery({
    queryKey: QUERY_KEYS.transaction(transactionId),
    queryFn: () => fetchTransaction(transactionId),
  });
  return (
    <QueryBoundary
      query={query}
      compact
      errorMessage="이 내역을 찾지 못했어요. 지워졌을 수 있어요."
      loadingFallback={<SkeletonCard rows={2} bare />}
    >
      {(transaction) => <QuestionBody target={{ transaction }} linkToDay {...rest} />}
    </QueryBoundary>
  );
}

function QuestionBody({
  target,
  meId,
  onClose,
  onNavigate,
  linkToDay,
}: BodyProps & {
  target: { transaction: TransactionOut } | { questionId: number };
  /** 가계부 밖(알림함)에서 연 거래라 그날 가계부 링크를 둔다. */
  linkToDay?: boolean;
}) {
  const byTransaction = "transaction" in target;
  const query = useQuery<TransactionQuestionOut | null>({
    queryKey: byTransaction
      ? QUERY_KEYS.transactionQuestionFor(target.transaction.id)
      : QUERY_KEYS.transactionQuestion(target.questionId),
    queryFn: () =>
      byTransaction ? fetchQuestionForTransaction(target.transaction.id) : fetchTransactionQuestion(target.questionId),
  });

  return (
    <QueryBoundary
      query={query}
      compact
      errorMessage="물어본 내용을 불러오지 못했습니다."
      loadingFallback={<SkeletonCard rows={2} bare />}
    >
      {(question) => {
        const open = question !== null && question.resolved_at === null;
        if (open) return (
            <OpenQuestion
              question={question}
              meId={meId}
              onClose={onClose}
              onNavigate={onNavigate}
              linkToDay={!byTransaction || !!linkToDay}
            />
          );
        if (!byTransaction) {
          // 알림함에서 연 질문이 이미 해결됐다 — 묻는 칸 대신 지난 대화만 보인다.
          return question ? <PastQuestion question={question} meId={meId} /> : null;
        }
        return (
          <AskForm
            transaction={target.transaction}
            previous={question}
            meId={meId}
            onAsked={onClose}
          />
        );
      }}
    </QueryBoundary>
  );
}

function personName(id: string | null, name: string | null, meId: string | undefined): string {
  if (id !== null && id === meId) return "나";
  return name ?? "배우자";
}

function useQuestionSaved() {
  const queryClient = useQueryClient();
  return (saved: TransactionQuestionOut) => {
    queryClient.setQueryData(QUERY_KEYS.transactionQuestion(saved.id), saved);
    queryClient.setQueryData(QUERY_KEYS.transactionQuestionFor(saved.transaction_id), saved);
    void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.transactionQuestionsAll });
  };
}

function AskForm({
  transaction,
  previous,
  meId,
  onAsked,
}: {
  transaction: TransactionOut;
  previous: TransactionQuestionOut | null;
  meId: string | undefined;
  onAsked: () => void;
}) {
  const fieldId = useId();
  const [body, setBody] = useState("");
  const saved = useQuestionSaved();
  const mutation = useMutation({
    mutationFn: () => askTransactionQuestion(transaction.id, body.trim()),
    onSuccess: (question) => {
      saved(question);
      toast("배우자에게 물어봤어요. 답이 오면 알림함으로 알려 드려요.", "success");
      onAsked();
    },
  });
  const trimmed = body.trim();

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (trimmed) mutation.mutate();
      }}
    >
      <p className="text-sm text-gray-600 dark:text-gray-300">
        {questionTxLine({
          id: transaction.id,
          transaction_date: transaction.transaction_date,
          type: transaction.type,
          amount: transaction.amount,
          description: transaction.description,
          category_name: transaction.category.name,
        })}
      </p>
      {previous && <PastQuestion question={previous} meId={meId} />}
      <div className="flex flex-wrap gap-2" role="group" aria-label="자주 묻는 말">
        {QUESTION_EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => setBody(example)}
            className={`inline-flex items-center px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full text-xs font-medium ${accentOutlineClass()}`}
          >
            {example}
          </button>
        ))}
      </div>
      <div>
        <label htmlFor={fieldId} className={FORM_LABEL}>
          물어볼 말
        </label>
        <textarea
          id={fieldId}
          value={body}
          maxLength={QUESTION_MAX_LENGTH}
          rows={2}
          onChange={(e) => setBody(e.target.value)}
          className={`w-full ${TEXTAREA_SM}`}
        />
      </div>
      <Button type="submit" loading={mutation.isPending} disabled={!trimmed} className="w-full justify-center">
        물어보기
      </Button>
    </form>
  );
}

function Conversation({ question, meId }: { question: TransactionQuestionOut; meId: string | undefined }) {
  return (
    <div className="space-y-2 text-sm">
      <p className="text-gray-900 dark:text-gray-50">
        <span className="font-medium">{personName(question.asked_by_id, question.asked_by_name, meId)}</span>
        <span className="text-gray-500 dark:text-gray-400"> · 물어봄</span>
        <br />
        {question.body}
      </p>
      {question.answer !== null && (
        <p className="text-gray-900 dark:text-gray-50">
          <span className="font-medium">{personName(question.answered_by_id, question.answered_by_name, meId)}</span>
          <span className="text-gray-500 dark:text-gray-400"> · 답</span>
          <br />
          {question.answer}
        </p>
      )}
    </div>
  );
}

function PastQuestion({ question, meId }: { question: TransactionQuestionOut; meId: string | undefined }) {
  return (
    <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-3 space-y-1">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {question.resolved_at ? "지난번에 물어본 것 · 해결함" : "물어본 것"}
      </p>
      {question.transaction && (
        <p className="text-xs text-gray-500 dark:text-gray-400">{questionTxLine(question.transaction)}</p>
      )}
      <Conversation question={question} meId={meId} />
    </div>
  );
}

function OpenQuestion({
  question,
  meId,
  onClose,
  onNavigate,
  linkToDay,
}: {
  question: TransactionQuestionOut;
  meId: string | undefined;
  onClose: () => void;
  onNavigate?: () => void;
  /** 알림함·목록에서 열었으면 그날 가계부로 가는 링크를 둔다(거래 수정 폼에서 열었으면 이미 그 거래를 보고 있다). */
  linkToDay: boolean;
}) {
  const fieldId = useId();
  const canAnswer = meId !== undefined && question.asked_by_id !== meId;
  const [answer, setAnswer] = useState(question.answer ?? "");
  const saved = useQuestionSaved();
  const answerMutation = useMutation({
    mutationFn: () => answerTransactionQuestion(question.id, answer.trim()),
    onSuccess: (q) => {
      saved(q);
      toast("답을 보냈어요.", "success");
      onClose();
    },
  });
  const resolveMutation = useMutation({
    mutationFn: () => resolveTransactionQuestion(question.id),
    onSuccess: (q) => {
      saved(q);
      toast("해결했어요.", "success");
      onClose();
    },
  });
  const trimmed = answer.trim();
  const busy = answerMutation.isPending || resolveMutation.isPending;

  return (
    <div className="space-y-3">
      {question.transaction && (
        <p className="text-sm text-gray-600 dark:text-gray-300">
          {questionTxLine(question.transaction)}
          {linkToDay && (
            <>
              {" · "}
              <Link
                to={`${ROUTES.transactions}?date=${question.transaction.transaction_date}`}
                onClick={() => {
                  onClose();
                  onNavigate?.();
                }}
                className="text-primary hover:underline"
              >
                그날 가계부 보기
              </Link>
            </>
          )}
        </p>
      )}
      <Conversation question={question} meId={meId} />
      {canAnswer ? (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (trimmed) answerMutation.mutate();
          }}
        >
          <div>
            <label htmlFor={fieldId} className={FORM_LABEL}>
              {question.answer === null ? "답" : "답 고치기"}
            </label>
            <textarea
              id={fieldId}
              value={answer}
              maxLength={QUESTION_MAX_LENGTH}
              rows={2}
              onChange={(e) => setAnswer(e.target.value)}
              className={`w-full ${TEXTAREA_SM}`}
            />
          </div>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => resolveMutation.mutate()}
              loading={resolveMutation.isPending}
              disabled={busy}
              className="flex-1 justify-center"
            >
              해결했어요
            </Button>
            <Button
              type="submit"
              loading={answerMutation.isPending}
              disabled={busy || !trimmed || trimmed === question.answer}
              className="flex-1 justify-center"
            >
              답하기
            </Button>
          </div>
        </form>
      ) : (
        <>
          {question.answer === null && (
            <p className="text-xs text-gray-500 dark:text-gray-400">배우자의 답을 기다리는 중이에요.</p>
          )}
          <Button
            type="button"
            variant="secondary"
            onClick={() => resolveMutation.mutate()}
            loading={resolveMutation.isPending}
            className="w-full justify-center"
          >
            해결했어요
          </Button>
        </>
      )}
    </div>
  );
}
