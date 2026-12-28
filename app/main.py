from fastapi import FastAPI

from app.config import Settings, is_production
from app.config import settings as app_settings
from app.exception_handlers import register_exception_handlers
from app.logging_config import configure_logging
from app.middleware import register_middleware
from app.routers import (
    account_structure,
    accounts,
    annual_plan,
    cards,
    cashflow_plan,
    categories,
    dashboard,
    events,
    expense_projects,
    gifts,
    goals,
    health,
    insurance,
    internal_jobs,
    invites,
    loans,
    media,
    net_worth,
    notifications,
    real_estate,
    recurring,
    reports,
    savings_products,
    settings,
    settlement,
    tags,
    todos,
    transaction_questions,
    transactions,
    users,
    wish_items,
)

API_PREFIX = "/api/v1"
# 등록 순서 = OpenAPI 경로 순서(api.generated.ts) — 바꾸면 생성 타입 파일이 통째로 재배열된다.
API_ROUTERS = (
    users.router,
    categories.router,
    dashboard.router,
    transaction_questions.router,
    transactions.router,
    recurring.router,
    events.router,
    todos.router,
    accounts.router,
    account_structure.router,
    cards.router,
    reports.router,
    settings.router,
    cashflow_plan.router,
    goals.router,
    invites.router,
    savings_products.router,
    insurance.router,
    loans.router,
    real_estate.router,
    net_worth.router,
    notifications.router,
    annual_plan.router,
    expense_projects.router,
    gifts.router,
    tags.router,
    settlement.router,
    wish_items.router,
)



def docs_options(s: Settings) -> dict:
    """운영에선 /docs·/redoc·/openapi.json을 닫는다 — 백엔드 주소로 직접 오면 API 구조 전체가 보인다. 타입 생성
    (`npm run generate:api-types`)은 `app.openapi()`를 직접 덤프하므로 영향이 없다."""
    return {"docs_url": None, "redoc_url": None, "openapi_url": None} if is_production(s) else {}


configure_logging(app_settings.log_level)
app = FastAPI(title="Nestlio", **docs_options(app_settings))
register_middleware(app)
for api_router in API_ROUTERS:
    app.include_router(api_router, prefix=API_PREFIX)
app.include_router(internal_jobs.router)
register_exception_handlers(app)
app.include_router(media.router)
app.include_router(health.router)
