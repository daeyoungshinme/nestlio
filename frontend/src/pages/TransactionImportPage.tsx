import { useId, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import { bulkDeleteTransactions, fetchTransactionsCsv, importTransactionsCsv } from "@/api/transactions";
import { useInvalidateTransactionRelated } from "@/hooks/useInvalidateTransactionRelated";
import { currentYear, currentYearMonth, monthBounds } from "@/utils/date";
import { extractErrorMessage } from "@/utils/error";
import { toast } from "@/utils/toast";
import { triggerBlobDownload } from "@/utils/download";
import { TOUCH_TARGET_MIN_HEIGHT, TOUCH_TARGET_ROW } from "@/constants/uiSizes";
import type { ImportResultOut } from "@/types";
import { useCategories, useExpenseProjects } from "@/hooks/useReferenceData";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { ROUTES } from "@/constants/routes";
import { errorMessageTextClass } from "@/utils/colors";
import DuplicateReviewCard from "@/components/transactions/DuplicateReviewCard";
import ImportResultCard from "@/components/transactions/ImportResultCard";
import ImportUpcomingRecurring from "@/components/transactions/ImportUpcomingRecurring";
import { ProjectItemSelect } from "@/components/transactions/TransactionFormFields";

export default function TransactionImportPage() {
  const fileInputId = useId();
  const fallbackSelectId = useId();
  const projectSelectId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [fallbackCategoryId, setFallbackCategoryId] = useState<number | undefined>(undefined);
  const { data: expenseCategories = [] } = useCategories("expense");
  const [projectItemId, setProjectItemId] = useState("");
  const { data: expenseProjects } = useExpenseProjects();
  // 결과 문구는 업로드한 때의 선택 기준 — 그 뒤 선택을 바꿔도 그대로.
  const [resultUsedProjectItem, setResultUsedProjectItem] = useState(false);
  const [exportingKind, setExportingKind] = useState<"month" | "year" | null>(null);
  const [result, setResult] = useState<ImportResultOut | null>(null);
  const [error, setError] = useState("");
  const [showUndoConfirm, setShowUndoConfirm] = useState(false);
  const invalidateTransactionRelated = useInvalidateTransactionRelated();

  const onImportSuccess = (data: ImportResultOut) => {
    setResult(data);
    setError("");
    invalidateTransactionRelated();
  };
  // 이전 업로드 결과를 지운다 — 남아 있으면 실패한 파일의 결과처럼 보이고, "되돌리기"가 이전 거래를 지운다.
  const onImportError = (err: unknown) => {
    setResult(null);
    setError(extractErrorMessage(err));
  };

  const undoMutation = useMutation({
    mutationFn: (ids: number[]) => bulkDeleteTransactions(ids),
    onSuccess: (res) => {
      setShowUndoConfirm(false);
      setResult(null);
      invalidateTransactionRelated();
      toast(
        res.refunds_deleted > 0
          ? `${res.deleted}건 되돌렸습니다. 그 거래에 적어 둔 환불 ${res.refunds_deleted}건도 지웠어요(설정 › 데이터 지키기에서 되살릴 수 있어요).`
          : `${res.deleted}건 되돌렸습니다.`,
        "success",
      );
      if (res.failed.length > 0) {
        toast(`${res.failed.length}건은 이미 삭제되어 건너뛰었습니다.`, "error");
      }
    },
    onError: (err) => {
      setShowUndoConfirm(false);
      // 나눠 지우다 중간에 실패하면 앞 묶음은 이미 지워졌다. 결과 카드는 남겨 다시 누를 수 있게 한다.
      invalidateTransactionRelated();
      toast(extractErrorMessage(err), "error");
    },
  });

  const csvMutation = useMutation({
    mutationFn: ({ file: f, itemId }: { file: File; itemId?: number }) =>
      importTransactionsCsv(f, fallbackCategoryId, itemId),
    onSuccess: (data, { itemId }) => {
      setResultUsedProjectItem(itemId !== undefined);
      onImportSuccess(data);
    },
    onError: onImportError,
  });

  const exportMutation = useMutation({
    mutationFn: ({ date_from, date_to }: { date_from: string; date_to: string }) =>
      fetchTransactionsCsv({ date_from, date_to }),
    onSuccess: (blob, { date_from, date_to }) =>
      triggerBlobDownload(blob, `transactions_${date_from}_${date_to}.csv`),
    onSettled: () => setExportingKind(null),
  });

  const exportRange = (kind: "month" | "year") => {
    setExportingKind(kind);
    if (kind === "month") {
      exportMutation.mutate(monthBounds(currentYearMonth()));
    } else {
      const y = currentYear();
      exportMutation.mutate({ date_from: `${y}-01-01`, date_to: `${y}-12-31` });
    }
  };

  return (
    <div className="max-w-md space-y-4">
      <Link
        to={ROUTES.transactions}
        className={`gap-2 -ml-1 px-1 text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300 ${TOUCH_TARGET_ROW} w-auto inline-flex`}
      >
        <ArrowLeft size={18} />
        가계부
      </Link>

      <div className="card space-y-3">
        <p className="text-sm font-medium text-gray-900 dark:text-gray-50">CSV 내보내기</p>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          날짜, 구분, 카테고리, 금액, 메모, 입력자, 계좌, 결제수단, 소유자, 카드, 지출묶음, 묶음항목, 태그 순서로 내려받아요 (가져오기와 동일한 형식). 환불은 구분을 환불로, 금액은 양수로 적어요. 태그는 한 칸에 쉼표로 여러 개 적어요.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            size="sm"
            disabled={exportMutation.isPending}
            loading={exportingKind === "month"}
            onClick={() => exportRange("month")}
          >
            이번 달 내보내기
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={exportMutation.isPending}
            loading={exportingKind === "year"}
            onClick={() => exportRange("year")}
          >
            올해 전체 내보내기
          </Button>
        </div>
      </div>

      <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300 pt-2">거래 가져오기</h2>

      <div className="card space-y-3">
        <p className="text-sm text-gray-500 dark:text-gray-400">
          내보내기와 같은 형식의 CSV 파일을 올리세요. 첫 줄에 헤더가 있으면 칸 순서는 달라도 돼요. 계좌는 등록된 계좌 이름으로, 결제수단은 현금·신용카드·체크카드·계좌이체로, 소유자는 구성원 이름이나 "공통"으로 맞춰요. 이미 있는 거래는 비어 있는 계좌·카드·결제수단·소유자·지출 묶음만 채워요. 카테고리 칸을 비워 두면 메모를 보고 이전 거래와 같은
          카테고리로 채우고, 처음 보는 메모는 가맹점 이름(스타벅스·이마트 등)으로 짐작해요. 같은 날 비슷한 메모는 한 건으로 합치고, 이미 있는 거래는 건너뛰어요.
        </p>
        {/* 브라우저 기본 파일 입력은 버튼이 작고 화면마다 모양이 달라 label 버튼으로 감싼다(부부 사진과 같은 방식). */}
        <div className="flex items-center gap-3">
          <label
            htmlFor={fileInputId}
            className={`${TOUCH_TARGET_MIN_HEIGHT} inline-flex items-center px-4 rounded-lg border border-gray-300 dark:border-gray-600 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800 cursor-pointer transition-colors shrink-0`}
          >
            파일 선택
          </label>
          <input
            id={fileInputId}
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="sr-only"
          />
          <span className="min-w-0 truncate text-sm text-gray-500 dark:text-gray-400">
            {file ? file.name : "선택된 파일 없음"}
          </span>
        </div>
        <div>
          <label htmlFor={fallbackSelectId} className={`block mb-1 font-medium ${LABEL_SM}`}>
            메모로도 못 찾은 지출은
          </label>
          <select
            id={fallbackSelectId}
            className={`${INPUT_SM} w-full`}
            value={fallbackCategoryId ?? ""}
            onChange={(e) => setFallbackCategoryId(e.target.value ? Number(e.target.value) : undefined)}
          >
            <option value="">건너뛰기</option>
            {expenseCategories
              .filter((c) => c.is_active)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}(으)로 넣기
                </option>
              ))}
          </select>
        </div>
        <div className="space-y-1">
          <ProjectItemSelect
            id={projectSelectId}
            label="이 파일의 지출을 묶을 항목"
            value={projectItemId}
            projects={expenseProjects}
            onChange={setProjectItemId}
          />
          {expenseProjects?.some((p) => p.is_active) && (
            <p className="text-xs text-gray-500 dark:text-gray-400">
              파일에 지출묶음·묶음항목 칸이 있으면 그 이름이 먼저예요. 가계부에 이미 적은 지출은 날짜·금액이 같고 메모가 비슷해야 같은
              거래로 봐요. 다르게 적었다면 두 번 들어갈 수 있으니, 가져온 뒤 아래에 "두 번 적은 것 같은 내역"이 나오면 확인해 주세요.
            </p>
          )}
        </div>
        <Button
          disabled={!file}
          loading={csvMutation.isPending}
          onClick={() => file && csvMutation.mutate({ file, itemId: projectItemId ? Number(projectItemId) : undefined })}
        >
          업로드
        </Button>
      </div>

      {error && <p className={`text-sm ${errorMessageTextClass()}`}>{error}</p>}
      {result && <ImportResultCard result={result} projectItemChosen={resultUsedProjectItem} onUndo={() => setShowUndoConfirm(true)} />}
      {result && <ImportUpcomingRecurring items={result.upcoming_recurring ?? []} />}
      {/* 메모가 다르면 이미 적은 지출도 새로 들어온다 — 가져온 직후가 확인하기 가장 좋은 때다. */}
      <DuplicateReviewCard />

      {showUndoConfirm && result && (
        <ConfirmModal
          message={`방금 가져온 ${result.created_ids.length}건을 모두 삭제할까요? 지운 거래 목록에는 남지 않아요 — 같은 파일을 다시 가져오면 돌아와요. 그 사이 이 거래에 적은 환불도 함께 지워요(환불은 지운 거래 목록에 남아요).${result.updated > 0 ? ` 이미 있던 거래 ${result.updated}건에 채운 내용은 그대로 남아요.` : ""}${result.upcoming_recurring?.length ? " 건너뛴 반복 내역이 있으면 반복 내역 관리에서 되살려 주세요." : ""}`}
          confirmLabel="되돌리기"
          loading={undoMutation.isPending}
          onConfirm={() => undoMutation.mutate(result.created_ids)}
          onCancel={() => setShowUndoConfirm(false)}
        />
      )}
    </div>
  );
}
