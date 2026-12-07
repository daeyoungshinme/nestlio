from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.account_structure import AccountStructureOut
from app.schemas.common import YearMonth
from app.services import account_structure_service
from app.utils.dates import today_kst, year_month_str

router = APIRouter(prefix="/account-structure", tags=["account-structure"])


@router.get("", response_model=AccountStructureOut)
def get_account_structure(
    year_month: YearMonth | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """부부 통장 구성 점검(계좌 용도)과 그 달 통장별 배분표. 생략하면 이번 달."""
    return account_structure_service.build(db, year_month or year_month_str(today_kst()))
