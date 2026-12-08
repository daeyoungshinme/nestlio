import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import { fetchSettlement, setSettlementShare, settleMonth, unsettleMonth } from "@/api/settlement";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { accountsSectionLink } from "@/constants/routes";
import { formatDate, formatKrw, formatMonthOnly } from "@/utils/format";
import { nameOf, transferLabel } from "@/utils/settlement";
import type { SettlementOut, SettlementTransferOut, UserOut } from "@/types";

interface Props {
  yearMonth: string;
  users: readonly UserOut[];
  meId?: string;
}

interface CardProps extends Props {
  /** 정산 창 — 가계부가 쥔다(알림의 `?settlement=` 딥링크가 바로 연다). */
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** 그 달 부부 정산 한 줄 — 공통 지출을 한 사람 돈으로 냈거나 배우자 카드·계좌로 내 지출을 냈으면 누가 얼마를 보내면 되는지.
 * 보낼 돈·정산 기록·누가 냈는지 모르는 공통 지출이 모두 없으면 그리지 않는다. */
export default function LedgerSettlementCard({ yearMonth, users, meId, open, onOpenChange: setOpen }: CardProps) {
  const query = useQuery({ queryKey: QUERY_KEYS.settlement(yearMonth), queryFn: () => fetchSettlement(yearMonth) });
  const data = query.data;
  if (!data?.available) return null;
  const modal = open && (
    <SettlementModal data={data} yearMonth={yearMonth} users={users} meId={meId} onClose={() => setOpen(false)} />
  );
  // 알림 링크로 열었는데 그사이 정산할 게 없어졌어도 창은 띄운다("보낼 돈이 없어요") — 닫으면 상태도 풀린다.
  const jointCount = data.joint_sources.reduce((sum, s) => sum + s.count, 0);
  if (!data.transfer && !data.settled && data.unknown_count === 0 && jointCount === 0) return modal || null;

  let summary: string;
  if (data.settled && !data.remaining) summary = `정산 끝 · ${transferLabel(data.settled, users, meId)}`;
  else if (data.settled && data.remaining) summary = `정산 뒤 바뀜 · ${transferLabel(data.remaining, users, meId)} 더`;
  else if (data.transfer) summary = `정산 · ${transferLabel(data.transfer, users, meId)}`;
  else if (data.unknown_count > 0) summary = `정산 · 누가 냈는지 모르는 공통 지출 ${data.unknown_count}건`;
  // 명의자를 안 정한 계좌·카드로만 냈으면 보낼 돈이 0 — 정산이 안 되는 이유를 보이게 한 줄은 남긴다.
  else summary = `정산 · 보낼 돈 없음 · 명의자 없는 계좌·카드 지출 ${jointCount}건`;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="w-full rounded-lg border border-gray-200 dark:border-gray-700 px-3 py-2 text-left text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800"
      >
        {summary}
      </button>
      {modal}
    </>
  );
}

function SettlementModal({
  data,
  yearMonth,
  users,
  meId,
  onClose,
}: Props & { data: SettlementOut; onClose: () => void }) {
  const queryClient = useQueryClient();
  const onDone = (next: SettlementOut) => queryClient.setQueryData(QUERY_KEYS.settlement(yearMonth), next);
  // 409(그 사이 거래가 바뀜)면 전역 토스트가 알리고 여기선 새 금액을 다시 받아 보여 준다.
  const refetch = () => queryClient.invalidateQueries({ queryKey: QUERY_KEYS.settlement(yearMonth) });
  const settle = useMutation({
    mutationFn: (t: SettlementTransferOut) => settleMonth({ year_month: yearMonth, ...t }),
    onSuccess: onDone,
    onSettled: (_data, error) => (error ? refetch() : undefined),
  });
  const unsettle = useMutation({ mutationFn: () => unsettleMonth(yearMonth), onSuccess: onDone });
  const name = (id: string) => nameOf(users, id, meId);
  const busy = settle.isPending || unsettle.isPending;
  const pctOf = (id: string) => data.shares.find((s) => s.user_id === id)?.pct ?? 50;
  const halves = data.shares.every((s) => s.pct === 50);
  // 정산 기록이 있고 그 뒤 바뀐 게 없으면 "정산 끝" — 바뀌었으면 지금 금액으로 다시 정산할 수 있다.
  const canSettle = data.transfer !== null && (!data.settled || data.remaining !== null);

  return (
    <Modal onClose={onClose} title="부부 정산">
      <div className="space-y-4 overflow-y-auto p-6 text-sm text-gray-700 dark:text-gray-200">
        <p className="text-base font-semibold">
          {data.transfer ? transferLabel(data.transfer, users, meId) : "보낼 돈이 없어요"}
        </p>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          공통 지출을 한 사람 돈으로 냈으면 상대가 부담 비율만큼을, 내 지출을 배우자 카드·계좌로 냈으면 전액을 돌려줘요.
          명의자가 없는 계좌·카드(공동 통장)로 낸 지출과 저축은 빠져요.
        </p>
        <ShareEditor data={data} yearMonth={yearMonth} users={users} meId={meId} onSaved={onDone} />
        {data.settled && (
          <p className="rounded-md bg-gray-50 dark:bg-gray-800 px-3 py-2">
            {formatDate(data.settled.settled_at.slice(0, 10))}에 정산했어요 · {transferLabel(data.settled, users, meId)}
            {data.remaining && (
              <>
                <br />그 뒤 거래가 바뀌어 더 보낼 돈: {transferLabel(data.remaining, users, meId)}
              </>
            )}
          </p>
        )}
        {data.unknown_count > 0 && (
          <p className="text-xs text-gray-500 dark:text-gray-400">
            카드·계좌를 안 적은 공통 지출 {data.unknown_count}건({formatKrw(data.unknown_amount)})은 누가 냈는지 몰라
            정산에서 뺐어요.
          </p>
        )}
        {data.joint_sources.length > 0 && (
          <div className="space-y-1 rounded-md bg-gray-50 dark:bg-gray-800 px-3 py-2">
            <p className="text-xs text-gray-500 dark:text-gray-400">
              명의자가 없는 계좌·카드로 낸 지출은 공동 돈으로 보고 정산하지 않았어요. 실제로는 한 사람 돈이면 명의자를
              정해 주세요.
            </p>
            <ul aria-label="명의자 없는 계좌·카드" className="text-xs">
              {data.joint_sources.map((s) => (
                <li key={`${s.kind}-${s.id}`} className="flex justify-between gap-3">
                  <span className="truncate">
                    {s.name}
                    <span className="text-gray-500 dark:text-gray-400"> · {s.kind === "card" ? "카드" : "계좌"}</span>
                  </span>
                  <span className="shrink-0">
                    {s.count}건 {formatKrw(s.amount)}
                  </span>
                </li>
              ))}
            </ul>
            <Link to={accountsSectionLink("계좌")} className="inline-block text-xs font-medium text-primary-600 dark:text-primary-400 hover:underline">
              자산에서 명의자 정하기
            </Link>
          </div>
        )}
        {data.items.length > 0 && (
          <ul aria-label="정산 근거 거래" className="divide-y divide-gray-100 dark:divide-gray-800">
            {data.items.map((item) => (
              <li key={item.transaction_id} className="flex items-start justify-between gap-3 py-2">
                <div className="min-w-0">
                  <p className="truncate">{item.description || item.category_name}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {formatDate(item.transaction_date)} · {name(item.payer_user_id)} 결제 ·{" "}
                    {item.owner_user_id === null
                      ? halves
                        ? "공통 반반"
                        : `공통 · ${name(item.owed_by_user_id)} ${pctOf(item.owed_by_user_id)}%`
                      : `${name(item.owner_user_id)} 지출`}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p>{formatKrw(item.amount)}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {name(item.owed_by_user_id)} 몫 {formatKrw(item.owed_amount)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-2">
          {canSettle && data.transfer && (
            <Button
              onClick={() => settle.mutate(data.transfer as SettlementTransferOut)}
              loading={settle.isPending}
              disabled={busy}
              className="flex-1 justify-center"
            >
              정산했어요
            </Button>
          )}
          {data.settled && (
            <Button
              variant="secondary"
              onClick={() => unsettle.mutate()}
              loading={unsettle.isPending}
              disabled={busy}
              className="flex-1 justify-center"
            >
              정산 취소
            </Button>
          )}
        </div>
      </div>
    </Modal>
  );
}

/** 공통 지출 부담 비율 한 줄 + 바꾸기 — 내 부담 %를 적으면 배우자는 나머지. 이 달부터(다음에 정한 달 전까지) 적용된다. */
function ShareEditor({
  data,
  yearMonth,
  users,
  meId,
  onSaved,
}: Props & { data: SettlementOut; onSaved: (next: SettlementOut) => void }) {
  const [editing, setEditing] = useState(false);
  const queryClient = useQueryClient();
  // 비율을 적는 사람 — 나(없으면 첫 사람). 배우자는 나머지
  const subject = data.shares.find((s) => s.user_id === meId) ?? data.shares[0];
  const partner = data.shares.find((s) => s.user_id !== subject?.user_id);
  const [pct, setPct] = useState(String(subject?.pct ?? 50));
  const save = useMutation({
    mutationFn: () => setSettlementShare({ year_month: yearMonth, user_id: subject!.user_id, pct: Number(pct) }),
    onSuccess: (next) => {
      // 비율은 그 뒤 달에도 적용된다 — 이미 받아 둔 다른 달 정산(홈 지난달 카드 등)도 다시 받게 하고, 이 달은 응답으로 바로 채운다
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.settlementAll });
      onSaved(next);
      setEditing(false);
    },
  });
  if (!subject || !partner) return null;
  const name = (id: string) => nameOf(users, id, meId);
  const value = Number(pct);
  const invalid = pct === "" || !Number.isInteger(value) || value < 0 || value > 100;
  const since = data.share_since ? `${formatMonthOnly(data.share_since)}부터` : "기본";

  if (!editing) {
    return (
      <div className="flex items-center justify-between gap-3 text-xs text-gray-500 dark:text-gray-400">
        <span>
          부담 비율 · {name(subject.user_id)} {subject.pct}% : {name(partner.user_id)} {partner.pct}% ({since})
        </span>
        <button
          type="button"
          onClick={() => {
            setPct(String(subject.pct));
            setEditing(true);
          }}
          className={`shrink-0 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} font-medium text-primary-600 dark:text-primary-400 hover:underline`}
        >
          비율 바꾸기
        </button>
      </div>
    );
  }
  return (
    <form
      className="space-y-2 rounded-md bg-gray-50 dark:bg-gray-800 px-3 py-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <FormInput
        label={`${name(subject.user_id)} 부담 %`}
        type="number"
        inputMode="numeric"
        min={0}
        max={100}
        step={1}
        value={pct}
        onChange={(e) => setPct(e.target.value)}
        error={pct !== "" && invalid ? "0부터 100 사이의 정수로 적어 주세요." : undefined}
        hint={`${name(partner.user_id)} ${invalid ? "-" : 100 - value}% · ${formatMonthOnly(yearMonth)}부터 적용돼요. 이미 정산한 달은 다시 계산돼 차액이 생길 수 있어요.`}
        className="w-full"
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" loading={save.isPending} disabled={invalid} className="flex-1 justify-center">
          {formatMonthOnly(yearMonth)}부터 적용
        </Button>
        <Button type="button" size="sm" variant="secondary" onClick={() => setEditing(false)} className="flex-1 justify-center">
          취소
        </Button>
      </div>
    </form>
  );
}
