"""Supabase Storage REST 호출 공용 조각 — 부부 사진(`couple_photo_service`)과 주간 백업(`backup_service`)이 같이 쓴다.

버킷은 `SUPABASE_STORAGE_BUCKET` 하나이고 서비스 롤 키로만 접근한다(버킷은 비공개여야 한다 — 사진도 `/media` 프록시로만
내보낸다). 예외 변환은 호출자가 한다(도메인마다 문구가 달라서) — 여기서는 httpx 응답·예외를 그대로 돌려준다."""

import httpx

from app.config import settings


def is_configured() -> bool:
    return bool(settings.supabase_project_url and settings.supabase_service_role_key)


def auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
    }


def _bucket_url() -> str:
    return f"{settings.supabase_project_url}/storage/v1/object/{settings.supabase_storage_bucket}"


def object_url(key: str) -> str:
    return f"{_bucket_url()}/{key}"


def is_not_found(resp: httpx.Response) -> bool:
    # Supabase Storage는 존재하지 않는 버킷/오브젝트에 404가 아니라 400(NoSuchBucket 등)을 주기도 한다.
    # 호출자는 고정 키·자체 생성 키만 쓰므로(사용자 입력 없음) 400을 "아직 없음"으로 봐도 안전하다.
    return resp.status_code in (404, 400)


def put(key: str, content: bytes, content_type: str, *, timeout: float = 30) -> httpx.Response:
    return httpx.put(
        object_url(key),
        content=content,
        headers={**auth_headers(), "Content-Type": content_type, "x-upsert": "true"},
        timeout=timeout,
    )


def head(key: str, *, timeout: float = 10) -> httpx.Response:
    return httpx.head(object_url(key), headers=auth_headers(), timeout=timeout)


def get(key: str, *, timeout: float = 30) -> httpx.Response:
    return httpx.get(object_url(key), headers=auth_headers(), timeout=timeout)


def delete(keys: list[str], *, timeout: float = 10) -> httpx.Response:
    return httpx.request("DELETE", _bucket_url(), headers=auth_headers(), json={"prefixes": keys}, timeout=timeout)


def list_names(prefix: str, *, limit: int = 100, timeout: float = 10) -> httpx.Response:
    """`prefix`(폴더, 끝 `/` 없이) 바로 아래 오브젝트 목록 — 응답 JSON은 `[{"name": ...}, ...]`(이름은 폴더 기준 상대)."""
    return httpx.post(
        f"{settings.supabase_project_url}/storage/v1/object/list/{settings.supabase_storage_bucket}",
        headers=auth_headers(),
        json={"prefix": prefix, "limit": limit, "sortBy": {"column": "name", "order": "asc"}},
        timeout=timeout,
    )
