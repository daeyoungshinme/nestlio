import { describe, expect, it } from "vitest";
import { decodeListFile, parseGiftList, parseWon, toBulkRows } from "@/utils/giftPaste";

describe("parseWon", () => {
  it.each([
    ["100000", "100000"],
    ["100,000", "100000"],
    ["₩100,000원", "100000"],
    ["10만", "100000"],
    ["5만원", "50000"],
    ["3만5천", "35000"],
    ["3.5만원", "35000"],
    ["5천원", "5000"],
  ])("%s → %s", (text, expected) => {
    expect(parseWon(text)).toBe(expected);
  });

  it.each(["", "원", "김철수", "1,00", "1234567890123", "십만"])("%s는 금액이 아니다", (text) => {
    expect(parseWon(text)).toBeNull();
  });
});

describe("parseGiftList", () => {
  it("탭·쉼표·공백으로 나눈 줄을 이름·금액·관계·메모로 읽는다", () => {
    const { rows } = parseGiftList("김철수\t100,000\t대학 친구\n이영희 5만 원 회사 신부측\n박지훈,100,000,동네\n\n최민수,3만5천");
    expect(rows.map(({ line, person_name, amount, relation, memo }) => [line, person_name, amount, relation, memo])).toEqual([
      [1, "김철수", "100000", "대학 친구", null],
      [2, "이영희", "50000", "회사", "신부측"],
      [3, "박지훈", "100000", "동네", null],
      [5, "최민수", "35000", null, null],
    ]);
    expect(rows.every((row) => row.error === null)).toBe(true);
  });

  it("엑셀 명단 맨 앞의 번호 칸은 이름에 넣지 않는다", () => {
    const { rows, skippedHeader } = parseGiftList("번호\t이름\t금액\t관계\n1\t김민준\t50000\t친구\n2\t이서연\t100,000\n3. 박지훈 5만원 회사\n4) 최민수 3만");
    expect(skippedHeader).toBe(true);
    expect(rows.map(({ person_name, amount, relation }) => [person_name, amount, relation])).toEqual([
      ["김민준", "50000", "친구"],
      ["이서연", "100000", null],
      ["박지훈", "50000", "회사"],
      ["최민수", "30000", null],
    ]);
  });

  it("맨 앞 숫자 뒤에 금액이 없으면 번호가 아니라 금액이다", () => {
    expect(parseGiftList("50000\t김철수\t친구").rows[0]).toMatchObject({ person_name: "김철수", amount: "50000", relation: "친구" });
  });

  it("금액이 앞에 와도 읽는다", () => {
    expect(parseGiftList("100000 김철수 친구").rows[0]).toMatchObject({ person_name: "김철수", amount: "100000", relation: "친구" });
  });

  it("머리글 첫 줄은 건너뛰고, 금액이 없는 줄은 틀린 줄로", () => {
    const { rows, skippedHeader } = parseGiftList("이름\t금액\t관계\n김철수\t10만\n이영희 친구\n박지훈 0");
    expect(skippedHeader).toBe(true);
    expect(rows.map((row) => row.error)).toEqual([null, "금액을 읽지 못했어요.", "금액이 0원이에요."]);
  });

  it("같은 이름은 막지 않고 표시만 한다", () => {
    const { rows } = parseGiftList("김철수 10만\n김철수  5만");
    expect(rows.map((row) => row.duplicate)).toEqual([false, true]);
  });

  it("저장할 줄은 칸만 남긴다", () => {
    expect(toBulkRows(parseGiftList("김철수 10만 친구 고마워").rows)).toEqual([
      { person_name: "김철수", amount: "100000", relation: "친구", memo: "고마워" },
    ]);
  });
});

describe("decodeListFile", () => {
  it("UTF-8(BOM 포함)과 엑셀의 EUC-KR을 읽는다", () => {
    const utf8 = new TextEncoder().encode("\uFEFF김철수,100000");
    expect(decodeListFile(utf8.buffer)).toBe("김철수,100000");
    // "김" = EUC-KR B1 E8
    expect(decodeListFile(new Uint8Array([0xb1, 0xe8, 0x2c, 0x31]).buffer)).toBe("김,1");
  });
});

describe("띄어 쓴 줄", () => {
  it("첫 낱말이 이름이고 금액 앞뒤 낱말은 관계·메모", () => {
    expect(parseGiftList("이영희 회사 5만 고마워").rows[0]).toMatchObject({
      person_name: "이영희",
      amount: "50000",
      relation: "회사",
      memo: "고마워",
    });
  });
});
