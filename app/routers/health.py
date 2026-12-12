from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db, ping

# Render healthCheckPath — DB 왕복까지 해서 DB가 죽으면 실패한다. 인증 없음, OpenAPI 밖.
router = APIRouter()


@router.get("/healthz", include_in_schema=False)
def healthz(db: Session = Depends(get_db)) -> dict[str, bool]:
    ping(db)
    return {"ok": True}
