/** 거래 태그 이름 규칙 — 서버 `tag_service`와 같은 기준(쉼표는 공백으로, 앞뒤 공백·앞의 `#` 제거, 안쪽 공백 한 칸,
 * 대소문자 무시로 같은 태그). 화면에서 미리 맞춰 두어 칩이 서버 응답과 다르게 보이지 않게 한다. */

export const MAX_TAGS = 10;
export const TAG_NAME_MAX = 30;

export function normalizeTagName(raw: string): string {
  return raw.replace(/[,，]/g, " ").trim().replace(/^#+/, "").trim().split(/\s+/).filter(Boolean).join(" ");
}

const tagKey = (name: string) => normalizeTagName(name).toLowerCase();

/** 같은 태그 이름인지(앞의 `#`·공백·대소문자 무시) — 서버의 `name_key`와 같은 기준. */
export function sameTagName(a: string, b: string): boolean {
  return tagKey(a) === tagKey(b);
}

/** `raw`를 정리해 붙인 목록 — 빈 이름·이미 있는 태그(대소문자 무시)·상한 초과는 그대로 둔다. 길면 자른다. */
export function addTag(names: string[], raw: string): string[] {
  const name = normalizeTagName(raw).slice(0, TAG_NAME_MAX).trim();
  if (!name || names.length >= MAX_TAGS) return names;
  const key = tagKey(name);
  return names.some((n) => tagKey(n) === key) ? names : [...names, name];
}

/** 적고 있는 글자를 포함하는 기존 태그(이미 붙인 것 제외) — 앞에서 일치하는 것 먼저, 최대 `limit`개. */
export function matchingTags(candidates: string[], draft: string, chosen: string[], limit = 6): string[] {
  const query = tagKey(draft);
  if (!query) return [];
  const taken = new Set(chosen.map(tagKey));
  const hits = candidates.filter((c) => !taken.has(tagKey(c)) && tagKey(c).includes(query));
  return [...hits.filter((c) => tagKey(c).startsWith(query)), ...hits.filter((c) => !tagKey(c).startsWith(query))].slice(
    0,
    limit,
  );
}
