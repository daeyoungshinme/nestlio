import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { fetchGiftHistory } from "@/api/gifts";
import Button from "@/components/common/Button";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import GiftRow from "@/components/gifts/GiftRow";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { cautionTextClass } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import { owedAmount } from "@/utils/gifts";
import type { GiftOut, UserOut } from "@/types";

interface Props {
  name: string;
  users: UserOut[] | undefined;
  onEdit: (gift: GiftOut) => void;
  onAdd: (name: string) => void;
  onClose: () => void;
}

/** 한 사람과 주고받은 기록 — 합계와 최근 기록, 기록마다 고치기. */
export default function GiftPersonModal({ name, users, onEdit, onAdd, onClose }: Props) {
  const historyQuery = useQuery({
    queryKey: QUERY_KEYS.giftHistory(name),
    queryFn: () => fetchGiftHistory(name),
  });

  return (
    <Modal onClose={onClose} title={name}>
      <div className="p-6 overflow-y-auto space-y-4">
        <QueryBoundary query={historyQuery} errorMessage="기록을 불러오지 못했어요." loadingFallback={<SkeletonCard rows={3} bare />}>
          {(history) => {
            const owed = owedAmount({ balance: String(Number(history.received_total) - Number(history.given_total)) });
            return (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <p className="text-xs text-gray-500 dark:text-gray-400">낸 돈</p>
                    <p className="font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                      {formatKrw(history.given_total)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-gray-500 dark:text-gray-400">받은 돈</p>
                    <p className="font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                      {formatKrw(history.received_total)}
                    </p>
                  </div>
                </div>
                {owed > 0 && <p className={`text-sm ${cautionTextClass()}`}>받은 것보다 {formatKrw(owed)} 덜 드렸어요.</p>}
                <ul className="divide-y divide-gray-100 dark:divide-gray-800">
                  {history.records.map((record) => (
                    <li key={record.id}>
                      <GiftRow gift={record} users={users} showName={false} onClick={() => onEdit(record)} />
                    </li>
                  ))}
                </ul>
              </div>
            );
          }}
        </QueryBoundary>
        <Button variant="outline" icon={<Plus size={14} />} className="w-full justify-center" onClick={() => onAdd(name)}>
          이 분과의 기록 더하기
        </Button>
      </div>
    </Modal>
  );
}
