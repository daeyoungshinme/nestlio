import { useId, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createGift, deleteGift, fetchGiftHistory, updateGift } from "@/api/gifts";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import OwnerSelect from "@/components/common/OwnerSelect";
import SegmentedControl from "@/components/common/SegmentedControl";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS, TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { useCategories, useUsers } from "@/hooks/useReferenceData";
import { accentOutlineClass, errorMessageTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { formatKrw, formatKrwCompact, toAmountInputValue } from "@/utils/format";
import {
  GIFT_DEFAULT_CATEGORY_NAME,
  GIFT_DIRECTION_LABEL,
  GIFT_EVENT_KIND_LABEL,
  GIFT_QUICK_AMOUNTS,
  giftRecordLine,
} from "@/utils/gifts";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { GiftCreateIn, GiftDirection, GiftEventKind, GiftOut, GiftPendingEventOut } from "@/types";

/** 서버 `models/gift_record.py`의 길이와 같다. */
const PERSON_NAME_MAX = 50;
const RELATION_MAX = 30;
const MEMO_MAX = 200;
/** 지난 기록은 몇 줄까지 보이나. */
const HISTORY_LINES = 3;

const DIRECTION_OPTIONS = (["given", "received"] as const).map((value) => ({
  value,
  label: GIFT_DIRECTION_LABEL[value],
}));
const EVENT_KINDS = Object.keys(GIFT_EVENT_KIND_LABEL) as GiftEventKind[];

/** 가계부에 이미 적은 지출에서 열 때 채울 값 — 낸 돈으로 고정되고 그 거래와 잇는다. */
export interface GiftPrefill {
  transaction_id: number;
  amount: string;
  event_date: string;
  memo: string | null;
  side_user_id: string | null;
}

interface Props {
  /** 있으면 수정. */
  gift?: GiftOut;
  prefill?: GiftPrefill;
  /** 새 기록의 이름을 미리 채운다("이 분께 기록하기"). */
  personName?: string;
  /** 지난 경조사 일정에서 연다(홈 "장부에 적기") — 낸 돈으로 이름·행사·날짜를 채운다("가계부에도 적기"는 기본 켬). */
  fromEvent?: GiftPendingEventOut;
  onClose: () => void;
}

/** 경조사 기록 추가·수정 — 이름을 적으면 그 사람과 주고받은 지난 기록을 한 줄씩 보여 준다. */
export default function GiftFormModal({ gift, prefill, personName, fromEvent, onClose }: Props) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const { data: users } = useUsers();
  const { data: expenseCategories = [] } = useCategories("expense");
  const [direction, setDirection] = useState<GiftDirection>(gift?.direction ?? "given");
  const [name, setName] = useState(gift?.person_name ?? personName ?? fromEvent?.person_name ?? "");
  const [relation, setRelation] = useState(gift?.relation ?? "");
  const [eventKind, setEventKind] = useState<GiftEventKind>(gift?.event_kind ?? fromEvent?.event_kind ?? "wedding");
  const [eventDate, setEventDate] = useState(
    gift?.event_date ?? prefill?.event_date ?? fromEvent?.date ?? currentDateIso(),
  );
  // 일정에서 연 낸 돈 폼은 그분께 지난번 받은 만큼 미리 채운다(고칠 수 있다)
  const lastReceived = gift === undefined && prefill === undefined ? fromEvent?.last_received_amount ?? null : null;
  const [amount, setAmount] = useState(toAmountInputValue(gift?.amount ?? prefill?.amount ?? lastReceived ?? ""));
  const [side, setSide] = useState(gift?.side_user_id ?? prefill?.side_user_id ?? "");
  const [memo, setMemo] = useState(gift?.memo ?? prefill?.memo ?? "");
  const [recordTransaction, setRecordTransaction] = useState(true);
  const [categoryId, setCategoryId] = useState("");
  const [error, setError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const debouncedName = useDebouncedValue(name.trim(), 300);
  const historyQuery = useQuery({
    queryKey: QUERY_KEYS.giftHistory(debouncedName),
    queryFn: () => fetchGiftHistory(debouncedName),
    enabled: debouncedName.length > 0,
  });
  const pastRecords = (historyQuery.data?.records ?? []).filter((record) => record.id !== gift?.id);

  const giftCategories = expenseCategories.filter((c) => c.is_active && !c.is_savings);
  const defaultCategory = giftCategories.find((c) => c.name === GIFT_DEFAULT_CATEGORY_NAME);
  const directionLocked = prefill !== undefined || gift?.transaction_id != null;
  const canRecord = !gift && !prefill && direction === "given";
  const touchesLedger = (canRecord && recordTransaction) || prefill !== undefined;

  const afterSave = (message: string) => {
    invalidateKeys(queryClient, touchesLedger ? [QUERY_KEYS.giftsAll, ...TRANSACTION_RELATED_KEYS] : [QUERY_KEYS.giftsAll]);
    toast(message, "success");
    onClose();
  };
  const saveMutation = useMutation({
    mutationFn: (payload: GiftCreateIn) => (gift ? updateGift(gift.id, payload) : createGift(payload)),
    onSuccess: () =>
      afterSave(gift ? "경조사 기록을 고쳤어요." : touchesLedger && !prefill ? "기록하고 가계부에도 적었어요." : "기록했어요."),
  });
  const deleteMutation = useMutation({
    mutationFn: () => deleteGift(gift!.id),
    onSuccess: () => afterSave("경조사 기록을 지웠어요."),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("이름을 적어 주세요.");
      return;
    }
    if (!amount || Number(amount) <= 0) {
      setError("금액을 적어 주세요.");
      return;
    }
    if (canRecord && recordTransaction && !categoryId && !defaultCategory) {
      setError(`"${GIFT_DEFAULT_CATEGORY_NAME}" 카테고리가 없어요. 가계부에 적을 카테고리를 골라 주세요.`);
      return;
    }
    setError("");
    const payload: GiftCreateIn = {
      direction,
      person_name: name.trim(),
      relation: relation.trim() || null,
      event_kind: eventKind,
      event_date: eventDate,
      amount,
      side_user_id: side || null,
      memo: memo.trim() || null,
    };
    // 수정은 transaction_id를 보내지 않아 연결을 그대로 둔다.
    if (prefill) payload.transaction_id = prefill.transaction_id;
    if (canRecord && recordTransaction) {
      payload.record_transaction = true;
      payload.category_id = categoryId ? Number(categoryId) : null;
    }
    saveMutation.mutate(payload);
  };

  return (
    <Modal onClose={onClose} title={gift ? "경조사 기록 고치기" : "경조사 기록하기"}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto space-y-4">
        {!directionLocked && (
          <SegmentedControl
            options={DIRECTION_OPTIONS}
            value={direction}
            onChange={setDirection}
            ariaLabel="낸 돈·받은 돈"
            layout="fill"
          />
        )}
        <div className="space-y-1">
          <FormInput
            id={`${fieldId}-name`}
            label={direction === "given" ? "누구에게 냈나요" : "누구에게 받았나요"}
            value={name}
            maxLength={PERSON_NAME_MAX}
            placeholder="예: 김민준"
            required
            onChange={(e) => setName(e.target.value)}
          />
          {debouncedName.length > 0 && historyQuery.data && (
            <div className="text-xs text-gray-500 dark:text-gray-400 space-y-0.5" aria-live="polite">
              {pastRecords.length === 0 ? (
                <p>이 이름으로 적은 기록이 없어요.</p>
              ) : (
                <>
                  <p>
                    지금까지 낸 돈 {formatKrw(historyQuery.data.given_total)} · 받은 돈{" "}
                    {formatKrw(historyQuery.data.received_total)}
                  </p>
                  {pastRecords.slice(0, HISTORY_LINES).map((record) => (
                    <p key={record.id}>{giftRecordLine(record)}</p>
                  ))}
                </>
              )}
            </div>
          )}
        </div>
        <FormInput
          id={`${fieldId}-relation`}
          label="관계 (비워도 돼요)"
          value={relation}
          maxLength={RELATION_MAX}
          placeholder="예: 대학 동기"
          onChange={(e) => setRelation(e.target.value)}
        />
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
        <div className="space-y-2">
          <AmountInput id={`${fieldId}-amount`} label="금액" value={amount} required onChange={setAmount} />
          {lastReceived !== null &&
            (amount === toAmountInputValue(lastReceived) ? (
              <p className="text-xs text-gray-500 dark:text-gray-400">
                지난번 받은 만큼({formatKrw(lastReceived)}) 채웠어요. 고쳐도 돼요.
              </p>
            ) : (
              <button
                type="button"
                onClick={() => setAmount(toAmountInputValue(lastReceived))}
                className={`text-xs ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} font-medium text-primary-600 dark:text-primary-400 hover:underline`}
              >
                지난번 받은 만큼({formatKrw(lastReceived)})으로 되돌리기
              </button>
            ))}
          <div className="flex gap-2" role="group" aria-label="금액 빠르게 고르기">
            {GIFT_QUICK_AMOUNTS.map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => setAmount(value)}
                className={`rounded-full px-3 py-1 text-xs ${accentOutlineClass()}`}
              >
                {formatKrwCompact(Number(value))}
              </button>
            ))}
          </div>
        </div>
        <OwnerSelect value={side} onChange={setSide} users={users} label="누구 쪽 손님" />
        <FormInput
          id={`${fieldId}-memo`}
          label="메모 (비워도 돼요)"
          value={memo}
          maxLength={MEMO_MAX}
          onChange={(e) => setMemo(e.target.value)}
        />
        {canRecord && (
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
              <input
                type="checkbox"
                checked={recordTransaction}
                onChange={(e) => setRecordTransaction(e.target.checked)}
              />
              가계부에도 지출로 적기
            </label>
            {recordTransaction && (
              <div className="space-y-1">
                <label htmlFor={`${fieldId}-category`} className={`block font-medium ${LABEL_SM}`}>
                  가계부 카테고리
                </label>
                <select
                  id={`${fieldId}-category`}
                  className={INPUT_SM}
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                >
                  <option value="">
                    {defaultCategory ? `${GIFT_DEFAULT_CATEGORY_NAME} (기본)` : "카테고리를 골라 주세요"}
                  </option>
                  {giftCategories
                    .filter((c) => c.id !== defaultCategory?.id)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                </select>
              </div>
            )}
          </div>
        )}
        {prefill && <p className="text-xs text-gray-500 dark:text-gray-400">가계부의 이 지출과 이어서 기록해요.</p>}
        {gift?.transaction_id != null && (
          <p className="text-xs text-gray-500 dark:text-gray-400">
            가계부 지출과 이어진 기록이에요. 여기서 금액·날짜를 고쳐도 가계부 내역은 그대로예요.
          </p>
        )}
        {error && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            {error}
          </p>
        )}
        <div className="flex gap-2">
          {gift && (
            <Button variant="danger" onClick={() => setConfirmDelete(true)}>
              지우기
            </Button>
          )}
          <Button type="submit" loading={saveMutation.isPending} className="flex-1 justify-center">
            저장
          </Button>
        </div>
      </form>
      {confirmDelete && (
        <ConfirmModal
          message={
            gift?.transaction_id != null
              ? "이 기록을 지울까요? 가계부의 지출은 그대로 남아요."
              : "이 기록을 지울까요?"
          }
          confirmLabel="지우기"
          danger
          loading={deleteMutation.isPending}
          onConfirm={() => deleteMutation.mutate()}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </Modal>
  );
}
