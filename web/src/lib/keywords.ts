// 검색어를 쉼표(,)나 세미콜론(;)으로 나눠 여러 키워드로 찾는다.
// mode "or": 하나라도 맞으면, "and": 모두 맞아야 결과에 남긴다.
export type KeywordMode = "or" | "and";

export function splitKeywords(q: string): string[] {
  return q
    .split(/[,;，；]/)
    .map((k) => k.trim().toLowerCase())
    .filter(Boolean);
}

// texts: 한 항목에서 검색 대상이 되는 글(제목, 기사 제목, 언론사 등)
export function matchKeywords(texts: string[], keywords: string[], mode: KeywordMode): boolean {
  if (!keywords.length) return true;
  const hay = texts.map((t) => t.toLowerCase());
  const hit = (k: string) => hay.some((t) => t.includes(k));
  return mode === "and" ? keywords.every(hit) : keywords.some(hit);
}
