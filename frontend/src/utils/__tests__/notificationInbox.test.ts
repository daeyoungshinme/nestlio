import { describe, expect, it } from "vitest";
import { splitInbox } from "@/utils/notificationInbox";
import type { NotificationOut } from "@/types";

function n(id: number, sent: string, is_read: boolean): NotificationOut {
  return {
    id,
    notif_type: "todo",
    related_type: null,
    related_id: null,
    year_month: null,
    sent_at: `${sent}T09:00:00`,
    detail: null,
    is_read,
    reactions: [],
  };
}

describe("splitInbox", () => {
  it("안 읽은 알림은 오래돼도 보이고, 이레보다 오래된 읽은 알림만 접는다", () => {
    const items = [n(1, "2026-12-25", true), n(2, "2026-12-18", true), n(3, "2026-12-17", true), n(4, "2026-12-01", false)];
    const { recent, older } = splitInbox(items, "2026-12-25");
    expect(recent.map((x) => x.id)).toEqual([1, 2, 4]);
    expect(older.map((x) => x.id)).toEqual([3]);
  });
});
