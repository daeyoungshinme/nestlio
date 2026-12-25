import { useId, useMemo, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { createReceivedGiftsBulk } from "@/api/gifts";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import OwnerSelect from "@/components/common/OwnerSelect";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { useUsers } from "@/hooks/useReferenceData";
import { sumAmounts } from "@/utils/amount";
import { cautionTextClass, errorMessageTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import { GIFT_EVENT_KIND_LABEL } from "@/utils/gifts";
import { decodeListFile, GIFT_BULK_MAX, parseGiftList, toBulkRows } from "@/utils/giftPaste";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { GiftEventKind } from "@/types";

const EVENT_KINDS = Object.keys(GIFT_EVENT_KIND_LABEL) as GiftEventKind[];
const PLACEHOLDER = "김철수\t100,000\t대학 친구\n이영희 5만원 회사\n박지훈, 10만";

interface Props {
  onClose: () => void;
}

/** 받은 명단 한꺼번에 넣기 — 결혼식 뒤 축의금 명단을 붙여넣거나 파일로 열어, 미리보기에서 틀린 줄을 고친 뒤 한 번에 적는다. */
export default function GiftPasteModal({ onClose }: Props) {
  const fieldId = useId();
  const fileRef = useRef<HTMLInputElement>(null);
  const queryClient = useQueryClient();
  const { data: users } = useUsers();
  const [eventKind, setEventKind] = useState<GiftEventKind>("wedding");
  const [eventDate, setEventDate] = useState(currentDateIso());
  const [side, setSide] = useState("");
  const [text, setText] = useState("");

  const { rows, skippedHeader } = useMemo(() => parseGiftList(text), [text]);
  const errorCount = rows.filter((row) => row.error).length;
  const total = sumAmounts(
    rows.filter((row) => !row.error),
    (row) => row.amount,
  );
  const tooMany = rows.length > GIFT_BULK_MAX;

  const saveMutation = useMutation({
    mutationFn: () =>
      createReceivedGiftsBulk({
        event_kind: eventKind,
        event_date: eventDate,
        side_user_id: side || null,
        rows: toBulkRows(rows),
      }),
    onSuccess: (result) => {
      invalidateKeys(queryClient, [QUERY_KEYS.giftsAll]);
      toast(`받은 돈 ${result.created}건(${formatKrw(result.total_amount)})을 적었어요.`, "success");
      onClose();
    },
  });

  const openFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) setText(decodeListFile(await file.arrayBuffer()));
  };

  return (
    <Modal onClose={onClose} title="받은 명단 붙여넣기" size="lg">
      <div className="p-6 overflow-y-auto space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <label htmlFor={`${fieldId}-kind`} className={`block font-medium ${LABEL_SM}`}>
              행사
            </label>
            <select
              id={`${fieldId}-kind`}
              className={INPUT_SM}
              value={eventKind}
              onChange={(e) => setEventKind(e.target.value as GiftEventKind)}
            >
              {EVENT_KINDS.map((kind) => (
                <option key={kind} value={kind}>
                  {GIFT_EVENT_KIND_LABEL[kind]}
                </option>
              ))}
            </select>
          </div>
          <FormInput
            id={`${fieldId}-date`}
            label="날짜"
            type="date"
            value={eventDate}
            required
            onChange={(e) => setEventDate(e.target.value)}
          />
        </div>
        <OwnerSelect value={side} onChange={setSide} users={users} label="누구 쪽 손님" />

        <div className="space-y-1">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={`${fieldId}-text`} className={`block font-medium ${LABEL_SM}`}>
              명단 (한 줄에 한 분 — 이름 금액 관계 메모)
            </label>
            <Button variant="secondary" size="sm" icon={<FileUp size={14} />} onClick={() => fileRef.current?.click()}>
              파일 열기
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,.txt,text/csv,text/plain"
              className="hidden"
              aria-label="명단 파일"
              onChange={openFile}
            />
          </div>
          <textarea
            id={`${fieldId}-text`}
            className={`${INPUT_SM} min-h-32 font-mono`}
            value={text}
            placeholder={PLACEHOLDER}
            onChange={(e) => setText(e.target.value)}
          />
          <p className="text-xs text-gray-500 dark:text-gray-400">
            엑셀에서 칸을 복사해 붙여넣거나, 칸을 쉼표·띄어쓰기로 나눠 적어요. 금액은 100,000·10만·5만원처럼 적어도 돼요.
          </p>
        </div>

        {rows.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm text-gray-700 dark:text-gray-300">
              {rows.length}분 · 합계 {formatKrw(total)}
              {skippedHeader && <span className="text-xs text-gray-500 dark:text-gray-400"> (첫 줄은 머리글로 보고 뺐어요)</span>}
            </p>
            <ul className="max-h-64 overflow-y-auto divide-y divide-gray-100 dark:divide-gray-800 text-sm" aria-label="미리보기">
              {rows.map((row) => (
                <li key={row.line} className="flex items-start justify-between gap-3 py-1.5">
                  <span className="min-w-0">
                    <span className="text-xs text-gray-500 dark:text-gray-400 tabular-nums mr-2">{row.line}</span>
                    <span className="text-gray-900 dark:text-gray-50">{row.person_name || "(이름 없음)"}</span>
                    {(row.relation || row.memo) && (
                      <span className="ml-1.5 text-xs text-gray-500 dark:text-gray-400">
                        {[row.relation, row.memo].filter(Boolean).join(" · ")}
                      </span>
                    )}
                    {row.error && <span className={`block text-xs ${errorMessageTextClass()}`}>{row.error}</span>}
                    {!row.error && row.duplicate && (
                      <span className={`block text-xs ${cautionTextClass()}`}>위에 같은 이름이 또 있어요.</span>
                    )}
                  </span>
                  <span className="shrink-0 tabular-nums text-gray-900 dark:text-gray-50">
                    {row.amount ? formatKrw(row.amount) : "-"}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {errorCount > 0 && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            틀린 줄 {errorCount}개를 고치거나 지워 주세요.
          </p>
        )}
        {tooMany && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            한 번에 {GIFT_BULK_MAX}분까지 적을 수 있어요. 나눠서 넣어 주세요.
          </p>
        )}
        <Button
          className="w-full justify-center"
          loading={saveMutation.isPending}
          disabled={rows.length === 0 || errorCount > 0 || tooMany}
          onClick={() => saveMutation.mutate()}
        >
          {rows.length > 0 ? `${rows.length}분 받은 돈으로 적기` : "적기"}
        </Button>
      </div>
    </Modal>
  );
}
