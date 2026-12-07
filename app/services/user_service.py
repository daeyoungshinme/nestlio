import uuid
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import DomainError, ForbiddenError, InvalidInputError
from app.models.user import User
from app.services import request_cache
from app.utils.dates import now_kst

# 부부 전용 앱이라 로컬 users는 최대 2명으로 제한된다 (app/dependencies.py의 자동 미러링,
# app/services/invite_service.py의 초대 발송/수락 둘 다 이 상한을 공유한다).
MAX_HOUSEHOLD_USERS = 2

# app/dependencies.py::get_current_user가 제거된 계정으로 들어온 요청을 403으로 거부할 때
# 쓰는 detail 문자열. frontend/src/api/client.ts가 이 문자열을 정확히 매칭해 자동 로그아웃
# 처리를 하므로, 문구를 바꾸면 프론트도 함께 바꿔야 한다.
REMOVED_USER_DETAIL = "가구에서 제외된 계정입니다. 다시 로그인해 주세요."


class UserError(DomainError):
    pass


class InvalidOwnerError(InvalidInputError):
    """소유자로 지정한 사용자가 없거나(Postgres FK 위반 → 500) 가구에서 제거됨."""


class CannotRemoveSelfError(UserError, InvalidInputError):
    pass


class HouseholdCapacityError(UserError, ForbiddenError):
    pass


@request_cache.memoized
def all_users(db: Session) -> list[User]:
    """제거된 배우자까지 모든 사용자(표시 이름순) — 과거 거래의 소유자 이름처럼 제거된 사람도 보여야 할 때. 가구는 많아야
    몇 명이라 현재 구성원(`list_users`)도 이 목록에서 거른다(화면 응답 하나에서 사용자 표를 한 번만 읽게)."""
    return db.query(User).order_by(User.display_name).all()


def list_users(db: Session) -> list[User]:
    return [user for user in all_users(db) if user.removed_at is None]


def household_has_capacity(db: Session) -> bool:
    """새 로컬 User를 하나 더 만들 여지가 있는지 (가구 정원 MAX_HOUSEHOLD_USERS 미만)."""
    return len(list_users(db)) < MAX_HOUSEHOLD_USERS


def mirror_supabase_user(db: Session, user_id: uuid.UUID, email: str) -> User:
    """Supabase Auth 사용자를 로컬 User 행으로 미러링한다 (dependencies.get_current_user 전용).
    정원 체크는 호출부가 먼저 한다 — 여기서는 쓰기만 담당해 라우터→서비스→모델 계층을 지킨다.

    첫 로그인 직후 SPA가 여러 API를 병렬로 호출하면 요청마다 "아직 없음"을 보고 동시에 INSERT한다 —
    먼저 커밋한 요청이 이기고 나머지는 PK 충돌이 나므로, 그때는 롤백하고 이긴 쪽 행을 돌려준다."""
    user = User(id=user_id, email=email, display_name=email.split("@")[0] if email else "user")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(User, user_id)
        if existing is None:
            raise
        return existing
    db.refresh(user)
    return user


def ensure_mirrored_user(db: Session, user_id: uuid.UUID, email: str) -> User:
    """처음 보는 Supabase 사용자를 로컬 User로 자동 미러링한다(dependencies.get_current_user 전용).

    nestlio는 자체 회원가입이 없다 — 인증된(=Supabase JWT가 유효한) 요청이면 가구 정원(MAX_HOUSEHOLD_USERS)에
    도달할 때까지 첫 요청에서 바로 등록한다. growlio처럼 같은 Supabase 프로젝트를 공유하는 계정도 이 정원
    안에서는 초대 없이 로그인만으로 등록된다. 배우자 초대(invite_service)는 표시 이름을 미리 정해 초대장을
    보내는 보조 수단일 뿐 계정 생성의 게이트가 아니다. 정원이 차면 HouseholdCapacityError(403)."""
    if not household_has_capacity(db):
        raise HouseholdCapacityError(f"이미 가구 인원({MAX_HOUSEHOLD_USERS}명)이 모두 등록되어 있습니다.")
    return mirror_supabase_user(db, user_id, email)


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def validate_owner(db: Session, owner_user_id: uuid.UUID | None, *, current: uuid.UUID | None = None) -> None:
    """계좌·상품·대출·계획 항목의 `owner_user_id` 검사 — 없는 사용자는 FK 위반(500)이라 400으로 막고, 제거된 배우자는
    **새로** 지정할 때만 막는다(지난 항목을 고칠 때 그대로 돌아오는 값은 통과)."""
    ensure_assignable(db, owner_user_id, InvalidOwnerError("소유자를 찾을 수 없습니다."), current=current)


def ensure_assignable(
    db: Session, user_id: uuid.UUID | None, error: Exception, *, current: uuid.UUID | None = None
) -> None:
    """사람을 가리키는 칸(소유자·일정/할일 담당자)에 지정할 수 있는지 — 비었거나 그대로(`current`)면 통과, 없거나 제거된
    사용자면 `error`를 던진다(도메인마다 예외 종류·문구가 다르다)."""
    if user_id is None or user_id == current:
        return
    if get_active_user(db, user_id) is None:
        raise error


def get_active_user(db: Session, user_id: uuid.UUID) -> User | None:
    """제거(소프트 삭제)되지 않은 가구 구성원만 — 제거된 배우자는 목록(list_users)에서 빠지므로
    이름 변경·재제거 같은 수정 대상도 아니다(없는 사용자와 똑같이 취급)."""
    user = get_user(db, user_id)
    return user if user is not None and user.removed_at is None else None


def update_display_name(db: Session, user: User, display_name: str) -> User:
    user.display_name = display_name
    db.commit()
    db.refresh(user)
    return user


def remove_user(db: Session, target: User, requested_by: User, now: datetime | None = None) -> User:
    """target을 소프트 삭제한다 - 거래내역 등 target.id를 참조하는 기존 데이터는 그대로 두고
    removed_at만 채운다 (하드 삭제는 users.id를 참조하는 여러 테이블의 FK 위반을 일으킨다). list_users()가 이후
    target을 제외하므로 가구 정원이 다시 열려 새 계정이 그 자리를 채울 수 있다."""
    now = now or now_kst()
    if target.id == requested_by.id:
        raise CannotRemoveSelfError("본인 계정은 이 방법으로 제거할 수 없습니다.")
    target.removed_at = now
    target.removed_by_id = requested_by.id
    # 남은 사람이 거부한 공동 growlio 행은 제거된 배우자만 보낼 수 있었다 — 실패 목록에 띄운다.
    from app.services import growlio_push_service  # 말단이 아닌 서비스라 지연 import(todo_service와 같은 방식)

    growlio_push_service.abandon_rows_left_for_removed_user(db, target.id)
    db.commit()
    # 남은 사람이 이미 체크해 둔 "각자 완료" 할일은 이제 완료 조건을 채웠다 — 아무도 다시 체크하지 않으면 영영 열려 있다.
    from app.services import todo_service  # todo_service → user_service라 지연 import

    todo_service.complete_satisfied_each_todos(db, requested_by.id, now)
    db.refresh(target)
    return target
