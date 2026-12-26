/** 받은 명단 붙여넣기 — 엑셀·메모장에서 복사한 줄을 이름·금액·관계·메모로 읽는다. 서버(`POST /gifts/bulk`)는 칸이 나뉜 줄만
 * 받으므로 읽기는 여기서만 하고, 저장 전 미리보기로 틀린 줄을 보여 준다. */

import type { GiftBulkRowIn } from "@/types";

/** 서버 `schemas/gift.GIFT_BULK_MAX`와 같은 값. */
export const GIFT_BULK_MAX = 500;
/** 서버 `models/gift_record.py`의 길이·`KrwAmount` 상한과 같다. */
const NAME_MAX = 50;
const RELATION_MAX = 30;
const MEMO_MAX = 200;
const AMOUNT_LIMIT = 10_000_000_000;

const WON_DIGITS = /^₩?\s*(\d{1,3}(?:,\d{3})+|\d+)\s*원?$/;
const WON_KOREAN = /^(?:(\d{1,6}(?:\.\d{1,4})?)\s*만)?\s*(?:(\d)\s*천)?\s*원?$/;

/** 서버 `app/utils/money.parse_won`과 같은 규칙 — "35000"·"35,000원"·"3만5천"·"3.5만원"을 원으로("35000"). 아니면 null. */
export function parseWon(text: string): string | null {
  const trimmed = text.trim();
  const digits = WON_DIGITS.exec(trimmed);
  if (digits) {
    const value = digits[1].replace(/,/g, "");
    return value.length <= 12 ? value.replace(/^0+(?=\d)/, "") : null;
  }
  const korean = WON_KOREAN.exec(trimmed);
  if (!korean || (korean[1] === undefined && korean[2] === undefined)) return null;
  // 만 단위 소수(3.5만)는 문자열로 자리를 옮겨 부동소수 오차 없이 계산한다.
  const [intPart, fracPart = ""] = (korean[1] ?? "0").split(".");
  const man = BigInt(intPart + fracPart.padEnd(4, "0"));
  return (man + BigInt(korean[2] ?? "0") * 1000n).toString();
}

export interface PastedGiftRow {
  /** 붙여넣은 글의 줄 번호(1부터) — 서버 422의 "N번째 줄"과는 다르다(그쪽은 보낸 줄 순서). */
  line: number;
  person_name: string;
  amount: string | null;
  relation: string | null;
  memo: string | null;
  /** 저장할 수 없는 이유 — 있으면 저장을 막는다. */
  error: string | null;
  /** 같은 이름이 앞에 또 있으면 — 막지는 않는다(동명이인·두 번 낸 사람). */
  duplicate: boolean;
}

export interface PastedGiftList {
  rows: PastedGiftRow[];
  /** 머리글로 보고 건너뛴 첫 줄. */
  skippedHeader: boolean;
}

/** 탭이 있으면 탭으로(엑셀 복사), 없으면 쉼표(천 단위 쉼표 "100,000"은 빼고), 그것도 없으면 공백으로 나눈다(`spaced`). */
function splitFields(line: string): { fields: string[]; spaced: boolean } {
  let fields: string[];
  let spaced = false;
  if (line.includes("\t")) fields = line.split("\t");
  else {
    // 숫자 사이의 쉼표 다음에 숫자 세 자리가 오면 천 단위 쉼표다.
    fields = line.split(/(?<!\d),|,(?!\d{3}(?:\D|$))/);
    if (fields.length === 1) {
      fields = line.split(/\s+/);
      spaced = true;
    }
  }
  return { fields: fields.map((field) => field.trim()).filter((field) => field !== ""), spaced };
}

/** 엑셀 명단 맨 앞의 번호 칸("1"·"1."·"2)") — 그 뒤에 금액으로 읽히는 칸이 또 있을 때만 번호로 본다. 그렇지 않으면 맨 앞
 * 금액("50000 김철수")이다. */
const ROW_NUMBER = /^\d{1,4}[.)]?$/;

function dropRowNumber(fields: string[]): string[] {
  if (fields.length < 3 || !ROW_NUMBER.test(fields[0])) return fields;
  return fields.slice(2).some((field) => parseWon(field) !== null) ? fields.slice(1) : fields;
}

const nameKey = (name: string) => name.trim().split(/\s+/).join(" ").toLocaleLowerCase();
const isHeader = (fields: string[]) => fields.some((field) => /이름|성함|금액/.test(field));

/** 칸으로 나눈 줄(탭·쉼표)은 금액 앞 칸이 모두 이름("John Smith"), 띄어 쓴 줄은 첫 낱말만 이름이고 나머지는 관계·메모. */
function readLine(fields: string[], line: number, spaced: boolean): Omit<PastedGiftRow, "duplicate"> {
  // 이름 다음 칸 중 처음 금액으로 읽히는 칸이 금액, 금액이 맨 앞이면 그다음이 이름.
  const amountIndex = fields.findIndex((field, index) => index > 0 && parseWon(field) !== null);
  const leadingAmount = amountIndex === -1 && fields.length > 1 && parseWon(fields[0]) !== null;
  const amountAt = leadingAmount ? 0 : amountIndex;
  if (amountAt === -1) {
    return { line, person_name: fields[0] ?? "", amount: null, relation: null, memo: null, error: "금액을 읽지 못했어요." };
  }
  const amount = parseWon(fields[amountAt])!;
  const rest = fields.filter((_, index) => index !== amountAt);
  // 공백으로 나눈 "5만 원"의 "원"은 금액의 꼬리다.
  if (rest[amountAt] === "원") rest.splice(amountAt, 1);
  const nameEnd = leadingAmount || spaced ? 1 : amountAt;
  const nameParts = rest.slice(0, nameEnd);
  const after = rest.slice(nameEnd);
  const person_name = nameParts.join(" ");
  const relation = after[0] ?? null;
  const memo = after.length > 1 ? after.slice(1).join(" ") : null;
  let error: string | null = null;
  if (!person_name) error = "이름이 없어요.";
  else if (person_name.length > NAME_MAX) error = `이름은 ${NAME_MAX}자까지예요.`;
  else if (Number(amount) <= 0) error = "금액이 0원이에요.";
  else if (Number(amount) >= AMOUNT_LIMIT) error = "금액이 너무 커요.";
  else if (relation && relation.length > RELATION_MAX) error = `관계는 ${RELATION_MAX}자까지예요.`;
  else if (memo && memo.length > MEMO_MAX) error = `메모는 ${MEMO_MAX}자까지예요.`;
  return { line, person_name, amount, relation, memo, error };
}

/** 붙여넣은 글을 줄마다 읽는다 — 빈 줄은 건너뛰고, 금액이 없는 첫 줄이 "이름·금액" 같은 머리글이면 건너뛴다. 맨 앞 번호
 * 칸은 뺀다(`dropRowNumber`). */
export function parseGiftList(text: string): PastedGiftList {
  const rows: PastedGiftRow[] = [];
  const seen = new Set<string>();
  let skippedHeader = false;
  text.split(/\r?\n/).forEach((raw, index) => {
    const { fields, spaced } = splitFields(raw);
    if (fields.length === 0) return;
    const row = readLine(dropRowNumber(fields), index + 1, spaced);
    if (rows.length === 0 && !skippedHeader && row.amount === null && isHeader(fields)) {
      skippedHeader = true;
      return;
    }
    const key = nameKey(row.person_name);
    rows.push({ ...row, duplicate: row.person_name !== "" && seen.has(key) });
    seen.add(key);
  });
  return { rows, skippedHeader };
}

/** 저장할 줄 — 틀린 줄이 하나라도 있으면 화면이 저장을 막으므로 여기선 모두 맞다고 본다. */
export function toBulkRows(rows: PastedGiftRow[]): GiftBulkRowIn[] {
  return rows.map((row) => ({
    person_name: row.person_name,
    amount: row.amount ?? "0",
    relation: row.relation,
    memo: row.memo,
  }));
}

/** 엑셀이 저장한 CSV는 대개 CP949(EUC-KR)다 — UTF-8로 읽히지 않으면 그걸로 다시 읽는다. */
export function decodeListFile(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes).replace(/^\uFEFF/, "");
  } catch {
    return new TextDecoder("euc-kr").decode(bytes);
  }
}
