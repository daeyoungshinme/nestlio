"""경로·쿼리 int 파라미터 범위 가드.

`/transactions/99999999999`처럼 Postgres INTEGER 범위를 넘는 id는 `::INTEGER` 캐스팅에서 DataError(500)가 난다.
테스트 SQLite는 받아 주므로 운영에서만 터진다 — 입력 스키마의 `DbInt` 가드(`test_schemas_krw_amount`)는 바디만 보므로
경로·쿼리는 여기서 본다. int 파라미터는 `DbIntPath`/`DbIntQuery`(또는 더 좁은 `Query(ge=, le=)`)를 쓴다."""
import types
import typing

from annotated_types import Ge, Le
from fastapi.dependencies.utils import get_flat_params
from fastapi.routing import APIRoute

from app.main import app


def _is_int(annotation) -> bool:
    if annotation is int:
        return True
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        return int in typing.get_args(annotation)
    return False


def _bounded(field) -> bool:
    metadata = field.field_info.metadata
    return any(isinstance(m, Ge) for m in metadata) and any(isinstance(m, Le) for m in metadata)


def _api_routes(routes):
    """include_router로 붙인 라우터는 app.routes에 감싼 항목(original_router)으로 들어 있다 — 펼친다."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _api_routes(route.original_router.routes)


def test_every_path_and_query_int_param_is_bounded():
    unbounded = []
    routes = list(_api_routes(app.routes))
    assert len(routes) > 100  # 펼치기가 깨져 빈 목록으로 통과하지 않게
    for route in routes:
        # 폼 칸(멀티파트 업로드의 fallback_category_id 등)은 body_params에 있다 — JSON 바디 모델은 스키마 가드 몫이라 int만 본다
        for field in [*get_flat_params(route.dependant), *route.dependant.body_params]:
            if _is_int(field.field_info.annotation) and not _bounded(field):
                unbounded.append(f"{sorted(route.methods)} {route.path} :: {field.name}")
    assert unbounded == [], "범위 없는 int 파라미터 — DbIntPath/DbIntQuery를 쓰세요:\n" + "\n".join(unbounded)


def test_out_of_range_id_is_422_not_500(client):
    assert client.delete("/api/v1/transactions/99999999999").status_code == 422
    assert client.get("/api/v1/transactions", params={"category_id": 2**31}).status_code == 422
    upload = client.post(
        "/api/v1/transactions/import",
        files={"file": ("t.csv", "날짜,구분,카테고리,금액\n".encode())},
        data={"fallback_category_id": str(2**31)},
    )
    assert upload.status_code == 422
