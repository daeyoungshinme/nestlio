import { useId, useState } from "react";
import type { FormEvent } from "react";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import OwnerSelect from "@/components/common/OwnerSelect";
import EventGiftFields from "@/components/transactions/EventGiftFields";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import type { EventCreateIn, EventFrequency, EventOut, GiftEventKind, UserOut } from "@/types";
import { parseDateIso, shiftDateIso } from "@/utils/date";

const REMINDER_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "없음" },
  { value: "10", label: "10분 전" },
  { value: "30", label: "30분 전" },
  { value: "60", label: "1시간 전" },
  { value: "180", label: "3시간 전" },
  { value: "1440", label: "1일 전" },
];

interface EventFormValues {
  title: string;
  description: string;
  location: string;
  all_day: boolean;
  start_date: string;
  start_time: string;
  end_date: string;
  end_time: string;
  frequency: EventFrequency;
  recurrence_end_date: string;
  reminder_minutes_before: string;
  assignee_id: string;
  /** 경조사 일정 — 한 번짜리 일정에만 보낸다. */
  gift: boolean;
  gift_person_name: string;
  gift_event_kind: GiftEventKind;
  /** 응답에 경조사 칸이 있었나 — 칸이 없던 옛 응답으로 연 수정 폼은 경조사 칸을 숨기고 보내지 않는다(서버가 그대로 둔다). */
  gift_known: boolean;
}

function splitOccurrence(iso: string): { date: string; time: string } {
  const [datePart, timePart] = iso.split("T");
  return { date: datePart, time: timePart ? timePart.slice(0, 5) : "" };
}

export function emptyEventFormValues(dateHint: string): EventFormValues {
  return {
    title: "",
    description: "",
    location: "",
    all_day: false,
    start_date: dateHint,
    start_time: "09:00",
    end_date: "",
    end_time: "",
    frequency: "once",
    recurrence_end_date: "",
    reminder_minutes_before: "",
    assignee_id: "",
    gift: false,
    gift_person_name: "",
    gift_event_kind: "wedding",
    gift_known: true,
  };
}

export function eventToFormValues(event: EventOut): EventFormValues {
  const start = splitOccurrence(event.start_at);
  const end = event.end_at ? splitOccurrence(event.end_at) : null;
  return {
    title: event.title,
    description: event.description ?? "",
    location: event.location ?? "",
    all_day: event.all_day,
    start_date: start.date,
    start_time: start.time || "09:00",
    end_date: end?.date ?? "",
    end_time: end?.time ?? "",
    frequency: event.frequency,
    recurrence_end_date: event.recurrence_end_date ?? "",
    reminder_minutes_before: event.reminder_minutes_before != null ? String(event.reminder_minutes_before) : "",
    assignee_id: event.assignee?.id ?? "",
    gift: Boolean(event.gift_person_name),
    gift_person_name: event.gift_person_name ?? "",
    gift_event_kind: event.gift_event_kind ?? "wedding",
    gift_known: event.gift_person_name !== undefined,
  };
}

interface Props {
  initialValues: EventFormValues;
  submitLabel: string;
  submitting?: boolean;
  users?: UserOut[];
  onSubmit: (payload: EventCreateIn) => void;
}

/** 폼 값 → 저장 요청. 화면이 미리 "끝이 시작보다 앞서요"를 판정할 때도 같은 값을 본다(서버가 같은 조건으로 422). */
function toPayload(form: EventFormValues): EventCreateIn {
  const time = form.all_day ? "00:00" : form.start_time || "00:00";
  return {
    title: form.title,
    description: form.description || null,
    location: form.location || null,
    all_day: form.all_day,
    start_at: `${form.start_date}T${time}:00`,
    // 종료 시각을 비우면 시작 시각으로 — "00:00"이면 같은 날 오후 일정의 종료가 시작보다 앞서 저장이 거부된다.
    // 종료 시간만 적고 종료일을 비우면 시작일의 그 시각 — 조용히 버리면 입력한 종료 시간이 사라진다.
    end_at: form.end_date
      ? `${form.end_date}T${form.all_day ? "00:00" : form.end_time || time}:00`
      : !form.all_day && form.end_time
        ? `${form.start_date}T${form.end_time}:00`
        : null,
    frequency: form.frequency,
    recurrence_end_date: form.frequency !== "once" && form.recurrence_end_date ? form.recurrence_end_date : null,
    reminder_minutes_before: form.reminder_minutes_before ? Number(form.reminder_minutes_before) : null,
    assignee_id: form.assignee_id || null,
    ...(form.gift_known ? giftPayload(form) : {}),
  };
}

/** 경조사 칸 — 둘 다 보내거나 둘 다 null(서버 422 조건과 같다). 반복 일정이면 비운다. */
function giftPayload(form: EventFormValues): Pick<EventCreateIn, "gift_person_name" | "gift_event_kind"> {
  const name = form.gift_person_name.trim();
  return form.gift && form.frequency === "once" && name
    ? { gift_person_name: name, gift_event_kind: form.gift_event_kind }
    : { gift_person_name: null, gift_event_kind: null };
}

function daysBetween(from: string, to: string): number {
  return Math.round((parseDateIso(to).getTime() - parseDateIso(from).getTime()) / 86_400_000);
}

export default function EventForm({ initialValues, submitLabel, submitting, users, onSubmit }: Props) {
  const fieldId = useId();
  const [form, setForm] = useState<EventFormValues>(initialValues);
  const payload = toPayload(form);
  // 시작을 끝 뒤로 옮기면 저장할 때 서버가 거절한다 — 적는 동안 알리고 저장을 막는다
  const endBeforeStart = payload.end_at != null && payload.end_at < payload.start_at;
  const repeatEndsBeforeStart = payload.recurrence_end_date != null && payload.recurrence_end_date < form.start_date;
  const giftNameMissing = form.gift_known && form.gift && form.frequency === "once" && !form.gift_person_name.trim();
  const invalid = endBeforeStart || repeatEndsBeforeStart;
  // 경조사 칸을 켜자마자 빨간 글씨가 뜨지 않게 — 이름 없이 저장하려 할 때 알린다
  const [triedSubmit, setTriedSubmit] = useState(false);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (invalid) return;
    if (giftNameMissing) {
      setTriedSubmit(true);
      return;
    }
    onSubmit(payload);
  };

  /** 시작일을 옮기면 끝나는 날도 같은 만큼 옮긴다 — 2박 3일 여행의 날짜만 바꿀 때 끝을 따로 고치지 않게. */
  const changeStartDate = (startDate: string) =>
    setForm((f) => {
      const movable = f.end_date && f.start_date && startDate && f.end_date >= f.start_date;
      const endDate = movable ? shiftDateIso(f.end_date, daysBetween(f.start_date, startDate)) : f.end_date;
      return { ...f, start_date: startDate, end_date: endDate };
    });

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <FormInput
        label="제목"
        value={form.title}
        maxLength={200}
        onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
        required
      />
      <div className="flex items-center gap-2">
        <input
          id={`${fieldId}-all-day`}
          type="checkbox"
          checked={form.all_day}
          onChange={(e) => setForm((f) => ({ ...f, all_day: e.target.checked }))}
          className="h-4 w-4 rounded-sm border-gray-300"
        />
        <label htmlFor={`${fieldId}-all-day`} className={LABEL_SM}>
          종일
        </label>
      </div>
      <div className="flex flex-wrap gap-3">
        <FormInput
          label="시작일"
          type="date"
          value={form.start_date}
          onChange={(e) => changeStartDate(e.target.value)}
          required
          className="w-40"
        />
        {!form.all_day && (
          <FormInput
            label="시작 시간"
            type="time"
            value={form.start_time}
            onChange={(e) => setForm((f) => ({ ...f, start_time: e.target.value }))}
            className="w-32"
          />
        )}
      </div>
      <div className="flex flex-wrap gap-3">
        <FormInput
          label="종료일 (선택)"
          type="date"
          value={form.end_date}
          onChange={(e) => setForm((f) => ({ ...f, end_date: e.target.value }))}
          error={endBeforeStart ? "끝나는 때가 시작보다 앞서요." : undefined}
          className="w-40"
        />
        {!form.all_day && (
          <FormInput
            label="종료 시간"
            type="time"
            value={form.end_time}
            onChange={(e) => setForm((f) => ({ ...f, end_time: e.target.value }))}
            className="w-32"
          />
        )}
      </div>
      <FormInput
        label="장소 (선택)"
        value={form.location}
        maxLength={255}
        onChange={(e) => setForm((f) => ({ ...f, location: e.target.value }))}
      />
      <OwnerSelect
        label="담당자"
        value={form.assignee_id}
        onChange={(value) => setForm((f) => ({ ...f, assignee_id: value }))}
        users={users}
      />
      <div>
        <label htmlFor={`${fieldId}-0`} className={`block mb-1 font-medium ${LABEL_SM}`}>설명 (선택)</label>
        <textarea
          id={`${fieldId}-0`}
          className={`w-full ${INPUT_SM}`}
          rows={2}
          value={form.description}
          maxLength={1000}
          onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
        />
      </div>
      <div className="flex flex-wrap gap-3">
        <div>
          <label htmlFor={`${fieldId}-1`} className={`block mb-1 font-medium ${LABEL_SM}`}>반복</label>
          <select
            id={`${fieldId}-1`}
            className={`${INPUT_SM} w-28`}
            value={form.frequency}
            onChange={(e) => setForm((f) => ({ ...f, frequency: e.target.value as EventFrequency }))}
          >
            <option value="once">한 번</option>
            <option value="weekly">매주</option>
            <option value="monthly">매월</option>
            <option value="yearly">매년</option>
          </select>
        </div>
        {form.frequency !== "once" && (
          <FormInput
            label="반복 종료일 (선택)"
            type="date"
            value={form.recurrence_end_date}
            onChange={(e) => setForm((f) => ({ ...f, recurrence_end_date: e.target.value }))}
            error={repeatEndsBeforeStart ? "시작일보다 앞서요." : undefined}
            className="w-40"
          />
        )}
        <div>
          <label htmlFor={`${fieldId}-2`} className={`block mb-1 font-medium ${LABEL_SM}`}>리마인더</label>
          <select
            id={`${fieldId}-2`}
            className={`${INPUT_SM} w-28`}
            value={form.reminder_minutes_before}
            onChange={(e) => setForm((f) => ({ ...f, reminder_minutes_before: e.target.value }))}
          >
            {REMINDER_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      {form.gift_known && form.frequency === "once" && (
        <EventGiftFields
          title={form.title}
          gift={form.gift}
          gift_person_name={form.gift_person_name}
          gift_event_kind={form.gift_event_kind}
          nameMissing={triedSubmit && giftNameMissing}
          onChange={(values) => setForm((f) => ({ ...f, ...values }))}
        />
      )}
      <div className="flex justify-end gap-2 pt-2">
        <Button type="submit" loading={submitting} disabled={invalid}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
