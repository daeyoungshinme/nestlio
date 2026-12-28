import { useId, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createWishItem, deleteWishItem, updateWishItem } from "@/api/wishItems";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import SegmentedControl from "@/components/common/SegmentedControl";
import { LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { errorMessageTextClass } from "@/utils/colors";
import { toAmountInputValue } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import { WISH_PRIORITIES, WISH_PRIORITY_LABEL } from "@/utils/wishItems";
import type { WishItemIn, WishItemOut, WishPriority } from "@/types";

/** 서버 `models/wish_item.py`의 길이와 같다. */
const NAME_MAX = 100;
const URL_MAX = 500;
const MEMO_MAX = 500;

const PRIORITY_OPTIONS = WISH_PRIORITIES.map((value) => ({ value, label: WISH_PRIORITY_LABEL[value] }));

interface Props {
  item?: WishItemOut;
  onClose: () => void;
}

/** 사고 싶은 물건 올리기·고치기 — 이름·가격·우선순위·링크·메모. */
export default function WishItemFormModal({ item, onClose }: Props) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const [name, setName] = useState(item?.name ?? "");
  const [price, setPrice] = useState(toAmountInputValue(item?.price ?? ""));
  const [priority, setPriority] = useState<WishPriority>(item?.priority ?? "normal");
  const [url, setUrl] = useState(item?.url ?? "");
  const [memo, setMemo] = useState(item?.memo ?? "");
  const [error, setError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  // 목표로 만든 물건이면 목표 화면의 이름도 바뀌지 않는다 — 목표 캐시는 건드리지 않는다.
  const afterSave = (message: string) => {
    invalidateKeys(queryClient, [QUERY_KEYS.wishItems]);
    toast(message, "success");
    onClose();
  };
  const saveMutation = useMutation({
    mutationFn: (payload: WishItemIn) => (item ? updateWishItem(item.id, payload) : createWishItem(payload)),
    onSuccess: () => afterSave(item ? "고쳤어요." : "목록에 올렸어요."),
  });
  const deleteMutation = useMutation({
    mutationFn: () => deleteWishItem(item!.id),
    onSuccess: () => afterSave("목록에서 지웠어요."),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmedUrl = url.trim();
    if (!name.trim()) return setError("이름을 적어 주세요.");
    if (!price || Number(price) <= 0) return setError("가격을 적어 주세요.");
    // 서버도 http(s)만 받는다(422) — 화면에서 먼저 알린다
    if (trimmedUrl && !/^https?:\/\//i.test(trimmedUrl)) return setError("링크는 http:// 또는 https://로 시작해야 해요.");
    setError("");
    saveMutation.mutate({
      name: name.trim(),
      price,
      priority,
      url: trimmedUrl || null,
      memo: memo.trim() || null,
    });
  };

  return (
    <Modal title={item ? "물건 고치기" : "사고 싶은 물건 올리기"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="p-6 overflow-y-auto space-y-4">
        <FormInput
          id={`${fieldId}-name`}
          label="이름"
          value={name}
          maxLength={NAME_MAX}
          placeholder="예: 로봇청소기"
          required
          onChange={(e) => setName(e.target.value)}
        />
        <AmountInput id={`${fieldId}-price`} label="가격" value={price} required onChange={setPrice} />
        <div>
          <p id={`${fieldId}-priority`} className={`block mb-1 font-medium ${LABEL_SM}`}>
            우선순위
          </p>
          <SegmentedControl
            ariaLabelledBy={`${fieldId}-priority`}
            options={PRIORITY_OPTIONS}
            value={priority}
            onChange={setPriority}
            layout="fill"
          />
        </div>
        <FormInput
          id={`${fieldId}-url`}
          label="링크 (비워도 돼요)"
          // type="url"이면 브라우저 검사가 먼저 막아 아래 한국어 안내가 안 보인다
          inputMode="url"
          value={url}
          maxLength={URL_MAX}
          placeholder="https://"
          onChange={(e) => setUrl(e.target.value)}
        />
        <FormInput
          id={`${fieldId}-memo`}
          label="메모 (비워도 돼요)"
          value={memo}
          maxLength={MEMO_MAX}
          onChange={(e) => setMemo(e.target.value)}
        />
        {error && (
          <p role="alert" className={`text-sm ${errorMessageTextClass()}`}>
            {error}
          </p>
        )}
        <div className="flex gap-2">
          {item && (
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
            item?.transaction_id != null || item?.goal_id != null
              ? "목록에서 지울까요? 가계부 내역과 목표는 그대로 남아요."
              : "목록에서 지울까요?"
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
