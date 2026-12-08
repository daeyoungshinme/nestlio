import { apiGet } from "@/api/client";
import type { TagListItemOut } from "@/types";

/** 태그 목록(이름순, 붙은 거래 수). 태그는 거래를 저장할 때 이름으로 만든다 — 만들기 API는 없다. */
export const fetchTags = () => apiGet<TagListItemOut[]>("/tags");
