"""표준 카테고리 그룹 — 사용자가 만든 자유형식 카테고리를, 일반적인 2인 가구 지출
가이드라인과 비교 가능한 공통 단위로 태깅하기 위한 고정 목록. `Category.benchmark_group`과
`app.config.settings`의 `benchmark_{group}_warn_pct` 필드 이름이 이 dict의 키를 그대로 쓴다.
"other"는 태깅은 가능하지만 벤치마크 비교 대상이 아니다(임계값 설정이 없음)."""

BENCHMARK_GROUPS: dict[str, str] = {
    "food": "식비",
    "housing": "주거/공과금",
    "communication": "통신비",
    "transport": "교통비",
    "leisure": "여가/문화",
    "healthcare": "의료/건강",
    "education": "교육",
    "insurance": "보험",
    "other": "기타",
}

# 실제 벤치마크 비교(경고 임계값)가 있는 그룹 — "other" 제외.
COMPARABLE_BENCHMARK_GROUPS: tuple[str, ...] = tuple(g for g in BENCHMARK_GROUPS if g != "other")

# 흔한 카테고리 이름 → 벤치마크 그룹. 기본 시드(scripts/seed_data.py)와, 그룹이 비어 있는 기존 카테고리를 채운
# 데이터 마이그레이션(d3a7e1c5b9f2)이 같은 표를 쓴다 — 그룹이 비어 있으면 벤치마크 조언(코칭·절감 점검)이 영영
# 안 나오고, 주거비가 "구독 해지 후보"로 잡혔다. 뜻이 섞인 이름(자동차세/보험료, 건강보험 같은 준조세, 쇼핑·구독료)은
# 넣지 않는다 — 틀린 그룹보다 비어 있는 편이 낫다. 마이그레이션은 이 시점의 사본을 따로 갖는다(이후 수정과 무관).
DEFAULT_CATEGORY_BENCHMARKS: dict[str, str] = {
    "주거비": "housing",
    "임대료": "housing",
    "월세": "housing",
    "관리비": "housing",
    "보험료": "insurance",
    "자동차보험료": "insurance",
    "식비": "food",
    "장보기": "food",
    "외식": "food",
    "여가": "leisure",
    "교통": "transport",
    "교통비": "transport",
    "의료": "healthcare",
    "의료비": "healthcare",
    "통신비": "communication",
    "교육": "education",
    "교육비": "education",
}
