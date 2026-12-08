from datetime import date

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.tag import (
    TagAssignIn,
    TagAssignOut,
    TagListItemOut,
    TagMergeIn,
    TagOut,
    TagRenameIn,
    TagSummaryOut,
)
from app.services import tag_assign_service, tag_service

# 태그는 거래를 저장할 때 이름으로 만든다 — 여기엔 만들기가 없다.
router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagListItemOut])
def list_tags(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return tag_service.list_tags(db)


@router.get("/summary", response_model=list[TagSummaryOut])
def tag_summary(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """기간(비우면 전체 기간) 안 태그별 지출·저축·수입·건수 — 그 기간에 거래가 없는 태그는 빠진다."""
    return tag_service.summary(db, date_from, date_to)


@router.post("/assign", response_model=TagAssignOut)
def assign_tag(payload: TagAssignIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """고른 거래들에 태그 하나를 붙이거나 뗀다 — 하나라도 못 바꾸면 아무것도 안 바뀐다. 연결된 환불은 원 거래를 따라간다."""
    updated, tag = tag_assign_service.assign_tag(
        db, payload.transaction_ids, payload.name, attach=payload.action == "add"
    )
    return {"updated": updated, "tag": tag}


@router.put("/{tag_id}", response_model=TagOut)
def rename_tag(
    tag_id: DbIntPath, payload: TagRenameIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return tag_service.rename_tag(db, tag_id, payload.name)


@router.post("/{tag_id}/merge", response_model=TagOut)
def merge_tag(
    tag_id: DbIntPath, payload: TagMergeIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return tag_service.merge_tag(db, tag_id, payload.target_id)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(tag_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    tag_service.delete_tag(db, tag_id)
