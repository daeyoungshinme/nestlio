import { describe, expect, it } from "vitest";
import { addTag, matchingTags, MAX_TAGS, normalizeTagName } from "@/utils/tags";

describe("tags", () => {
  it("서버와 같은 기준으로 이름을 정리한다", () => {
    expect(normalizeTagName("  ##제주   여행 ")).toBe("제주 여행");
    // 쉼표는 태그를 나누는 글자라 이름에 남기지 않는다(CSV로 내보냈다 가져오면 갈라진다), 안쪽 #는 그대로
    expect(normalizeTagName("가족,여행")).toBe("가족 여행");
    expect(normalizeTagName("#C#")).toBe("C#");
  });

  it("빈 이름·같은 태그(대소문자 무시)·상한 초과는 붙이지 않는다", () => {
    expect(addTag(["Trip"], "#trip")).toEqual(["Trip"]);
    expect(addTag(["Trip"], " # ")).toEqual(["Trip"]);
    const full = Array.from({ length: MAX_TAGS }, (_, i) => `t${i}`);
    expect(addTag(full, "새것")).toBe(full);
    expect(addTag([], "가".repeat(40))).toEqual(["가".repeat(30)]);
  });

  it("자동완성은 앞에서 일치하는 것 먼저, 이미 붙인 것은 뺀다", () => {
    expect(matchingTags(["제주여행", "여행", "여행지", "병원"], "여행", ["여행지"])).toEqual(["여행", "제주여행"]);
    expect(matchingTags(["여행"], "  ", [])).toEqual([]);
  });
});
