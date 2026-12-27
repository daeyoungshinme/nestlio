import { useState } from "react";
import { ArrowLeft, ClipboardList, Gift, Plus } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { fetchGiftPeople, fetchGiftPendingEvents, fetchGifts } from "@/api/gifts";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import EmptyState from "@/components/common/EmptyState";
import FormInput from "@/components/common/FormInput";
import QueryBoundary from "@/components/common/QueryBoundary";
import SegmentedControl from "@/components/common/SegmentedControl";
import Tabs from "@/components/common/Tabs";
import GiftFormModal from "@/components/gifts/GiftFormModal";
import GiftPasteModal from "@/components/gifts/GiftPasteModal";
import GiftPersonModal from "@/components/gifts/GiftPersonModal";
import GiftRow from "@/components/gifts/GiftRow";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { GIFT_TABS, ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useUsers } from "@/hooks/useReferenceData";
import { useTabParam } from "@/hooks/useTabParam";
import { cautionTextClass } from "@/utils/colors";
import { formatDate, formatKrw } from "@/utils/format";
import { groupGiftsByYear, matchesGiftName, owedAmount } from "@/utils/gifts";
import { sumAmounts } from "@/utils/amount";
import type { GiftDirection, GiftOut, GiftPendingEventOut, GiftPersonOut } from "@/types";

type DirectionFilter = "all" | GiftDirection;
const DIRECTION_FILTERS: { value: DirectionFilter; label: string }[] = [
  { value: "all", label: "전체" },
  { value: "given", label: "낸 돈" },
  { value: "received", label: "받은 돈" },
];

type FormState = { gift?: GiftOut; personName?: string } | null;

/** 홈 "장부에 적기"(`giftFromEventLink`)가 붙이는 파라미터. */
const FROM_EVENT_PARAM = "from_event";
const PERSON_PARAM = "person";

function PersonRow({ person, onClick }: { person: GiftPersonOut; onClick: () => void }) {
  const owed = owedAmount(person);
  const counts = [
    person.given_count > 0 ? `낸 돈 ${formatKrw(person.given_total)}` : null,
    person.received_count > 0 ? `받은 돈 ${formatKrw(person.received_total)}` : null,
  ].filter(Boolean);
  return (
    <button
      type="button"
      onClick={onClick}
      className={`w-full flex items-center justify-between gap-3 px-1 py-2 ${TOUCH_TARGET_MIN_HEIGHT} text-left hover:bg-gray-50 dark:hover:bg-gray-800 rounded-md`}
    >
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium text-gray-900 dark:text-gray-50">
          {person.name}
          {person.relation && <span className="ml-1.5 text-xs font-normal text-gray-500 dark:text-gray-400">{person.relation}</span>}
        </span>
        <span className="block truncate text-xs text-gray-500 dark:text-gray-400">
          {counts.join(" · ")} · 마지막 {formatDate(person.last_event_date)}
        </span>
      </span>
      {owed > 0 && <span className={`shrink-0 text-xs ${cautionTextClass()}`}>{formatKrw(owed)} 덜 드림</span>}
    </button>
  );
}

/** 경조사 장부 — 누구에게 얼마를 냈고 받았는지. 주 메뉴에 없고 가계부 상단에서 들어온다. */
export default function GiftLedgerPage() {
  const [activeTab, changeTab] = useTabParam("tab", GIFT_TABS, "사람별");
  const [search, setSearch] = useState("");
  const [directionFilter, setDirectionFilter] = useState<DirectionFilter>("all");
  const [form, setForm] = useState<FormState>(null);
  const [personName, setPersonName] = useState<string | null>(null);
  const [showPaste, setShowPaste] = useState(false);
  const { data: users } = useUsers();
  const peopleQuery = useQuery({ queryKey: QUERY_KEYS.giftPeople, queryFn: () => fetchGiftPeople() });
  // ?from_event=<일정 id> — 그 경조사 일정으로 채운 낸 돈 폼을 연다. 폼을 닫을 때 파라미터를 지운다(replace).
  // 그새 장부에 적어 목록에 없으면 폼 없이 장부만 보인다. 한 번 찾은 일정은 붙잡아 둔다 — 폼을 연 사이 배우자가 적거나
  // 넘겨 다시 받은 목록에서 빠져도 입력 중인 폼이 닫히지 않게(렌더 중 파생 상태, effect 아님).
  const [searchParams, setSearchParams] = useSearchParams();
  const fromEventId = Number(searchParams.get(FROM_EVENT_PARAM)) || null;
  const pendingQuery = useQuery({
    queryKey: QUERY_KEYS.giftPendingEvents,
    queryFn: fetchGiftPendingEvents,
    enabled: fromEventId !== null,
  });
  const [openedEvent, setOpenedEvent] = useState<GiftPendingEventOut | null>(null);
  const foundEvent = fromEventId !== null ? pendingQuery.data?.find((row) => row.event_id === fromEventId) : undefined;
  if (foundEvent && openedEvent?.event_id !== foundEvent.event_id) setOpenedEvent(foundEvent);
  const fromEvent = openedEvent !== null && openedEvent.event_id === fromEventId ? openedEvent : undefined;
  const closeFromEvent = () => {
    setOpenedEvent(null);
    setSearchParams(
      (params) => {
        params.delete(FROM_EVENT_PARAM);
        return params;
      },
      { replace: true },
    );
  };
  // ?person=<이름> — 그 사람 기록 창을 연다(경조사 전날 알림). 닫으면 파라미터를 지운다(replace).
  const openPersonName = personName ?? (searchParams.get(PERSON_PARAM) || null);
  const closePerson = () => {
    setPersonName(null);
    if (searchParams.has(PERSON_PARAM)) {
      setSearchParams(
        (params) => {
          params.delete(PERSON_PARAM);
          return params;
        },
        { replace: true },
      );
    }
  };
  const giftsQuery = useQuery({
    queryKey: QUERY_KEYS.gifts,
    queryFn: () => fetchGifts(),
    enabled: activeTab === "기록",
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Link
          to={ROUTES.transactions}
          className={`inline-flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`}
        >
          <ArrowLeft size={16} aria-hidden="true" />
          가계부
        </Link>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" icon={<ClipboardList size={14} />} onClick={() => setShowPaste(true)}>
            명단 붙여넣기
          </Button>
          <Button size="sm" icon={<Plus size={14} />} onClick={() => setForm({})}>
            기록하기
          </Button>
        </div>
      </div>

      <Tabs tabs={GIFT_TABS} activeTab={activeTab} onChange={changeTab} variant="pill" fullWidth />

      {activeTab === "사람별" ? (
        <QueryBoundary query={peopleQuery} errorMessage="경조사 장부를 불러오지 못했어요.">
          {(people) => {
            if (people.length === 0) {
              return (
                <EmptyState
                  icon={Gift}
                  title="아직 적은 경조사가 없어요"
                  description="결혼식·장례식에 낸 돈과 받은 돈을 적어 두면, 다음에 얼마를 할지 바로 볼 수 있어요. 결혼식 축의금 명단은 '명단 붙여넣기'로 한 번에 넣어요."
                />
              );
            }
            const shown = search.trim() ? people.filter((p) => matchesGiftName(p.name, search)) : people;
            return (
              <div className="card space-y-2">
                <FormInput
                  label="이름으로 찾기"
                  type="search"
                  value={search}
                  placeholder="예: 김민준"
                  onChange={(e) => setSearch(e.target.value)}
                />
                {shown.length === 0 ? (
                  <p className="py-4 text-center text-sm text-gray-500 dark:text-gray-400">맞는 이름이 없어요.</p>
                ) : (
                  <ul className="divide-y divide-gray-100 dark:divide-gray-800">
                    {shown.map((person) => (
                      <li key={person.name}>
                        <PersonRow person={person} onClick={() => setPersonName(person.name)} />
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          }}
        </QueryBoundary>
      ) : (
        <QueryBoundary query={giftsQuery} errorMessage="경조사 기록을 불러오지 못했어요.">
          {(gifts) => {
            if (gifts.length === 0) {
              return <EmptyState icon={Gift} title="아직 적은 경조사가 없어요" />;
            }
            const filtered = directionFilter === "all" ? gifts : gifts.filter((g) => g.direction === directionFilter);
            const groups = groupGiftsByYear(filtered);
            return (
              <div className="space-y-3">
                <SegmentedControl
                  options={DIRECTION_FILTERS}
                  value={directionFilter}
                  onChange={setDirectionFilter}
                  ariaLabel="낸 돈·받은 돈 거르기"
                  layout="fit"
                  size="sm"
                />
                {groups.length === 0 && (
                  <p className="py-4 text-center text-sm text-gray-500 dark:text-gray-400">해당하는 기록이 없어요.</p>
                )}
                {groups.map((group, index) => (
                  <CollapsibleGroup
                    key={group.year}
                    defaultOpen={index === 0}
                    header={
                      <span className="text-sm font-medium text-gray-900 dark:text-gray-50">
                        {group.year}년 · {group.gifts.length}건
                      </span>
                    }
                    // 낸 돈과 받은 돈을 섞어 더하면 뜻이 없어 하나로 거를 때만 합계를 보인다.
                    amount={directionFilter === "all" ? undefined : formatKrw(sumAmounts(group.gifts, (g) => g.amount))}
                  >
                    <ul className="divide-y divide-gray-100 dark:divide-gray-800">
                      {group.gifts.map((gift) => (
                        <li key={gift.id}>
                          <GiftRow gift={gift} users={users} onClick={() => setForm({ gift })} />
                        </li>
                      ))}
                    </ul>
                  </CollapsibleGroup>
                ))}
              </div>
            );
          }}
        </QueryBoundary>
      )}

      {openPersonName !== null && (
        <GiftPersonModal
          name={openPersonName}
          users={users}
          onEdit={(gift) => setForm({ gift })}
          onAdd={(name) => setForm({ personName: name })}
          onClose={closePerson}
        />
      )}
      {showPaste && <GiftPasteModal onClose={() => setShowPaste(false)} />}
      {form !== null && (
        <GiftFormModal
          key={form.gift?.id ?? "new"}
          gift={form.gift}
          personName={form.personName}
          onClose={() => setForm(null)}
        />
      )}
      {form === null && fromEvent && <GiftFormModal key={`event-${fromEvent.event_id}`} fromEvent={fromEvent} onClose={closeFromEvent} />}
    </div>
  );
}
