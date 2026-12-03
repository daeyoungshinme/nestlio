from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.expense_project import (
    ExpenseProjectAssignIn,
    ExpenseProjectAssignOut,
    ExpenseProjectDetailOut,
    ExpenseProjectIn,
    ExpenseProjectOut,
)
from app.services import expense_project_service

router = APIRouter(prefix="/expense-projects", tags=["expense-projects"])


def _found[T](result: T | None) -> T:
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="지출 묶음을 찾을 수 없습니다.")
    return result


@router.get("", response_model=list[ExpenseProjectOut])
def list_projects(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return expense_project_service.list_projects(db)


@router.post("", response_model=ExpenseProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ExpenseProjectIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return expense_project_service.create_project(db, payload.name, payload.items)


@router.post("/assign", response_model=ExpenseProjectAssignOut)
def assign_transactions(
    payload: ExpenseProjectAssignIn, db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    return {"updated": expense_project_service.assign_transactions(db, payload.transaction_ids, payload.item_id)}


@router.get("/{project_id}", response_model=ExpenseProjectDetailOut)
def get_project(project_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _found(expense_project_service.detail(db, project_id))


@router.put("/{project_id}", response_model=ExpenseProjectOut)
def update_project(
    project_id: DbIntPath,
    payload: ExpenseProjectIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _found(expense_project_service.update_project(db, project_id, payload.name, payload.items))


@router.post("/{project_id}/archive", response_model=ExpenseProjectOut)
def archive_project(project_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _found(expense_project_service.set_active(db, project_id, False))


@router.post("/{project_id}/unarchive", response_model=ExpenseProjectOut)
def unarchive_project(project_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _found(expense_project_service.set_active(db, project_id, True))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    if not expense_project_service.delete_project(db, project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="지출 묶음을 찾을 수 없습니다.")
