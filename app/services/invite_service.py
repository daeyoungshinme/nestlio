import logging
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.models.invite import Invite
from app.models.user import User
from app.services import email_templates, gmail_service, user_service
from app.services.google_auth import is_connected
from app.utils.dates import now_kst

logger = logging.getLogger(__name__)

INVITE_EXPIRY_DAYS = 7


class InviteError(DomainError):
    pass


class HouseholdFullError(InviteError, ConflictError):
    pass


class InviteNotFoundError(InviteError, NotFoundError):
    pass


class InviteExpiredError(InviteError, ConflictError):
    pass


class InviteAlreadyAcceptedError(InviteError, ConflictError):
    pass


class InviteEmailMismatchError(InviteError, ForbiddenError):
    pass


class AlreadyMemberError(InviteError, ConflictError):
    pass


def _accept_url(token: str) -> str:
    return f"{settings.app_base_url}/invite/accept?token={token}"


def to_out(invite: Invite) -> dict:
    return {
        "id": invite.id,
        "email": invite.email,
        "invited_by_id": invite.invited_by_id,
        "created_at": invite.created_at,
        "expires_at": invite.expires_at,
        "accepted_at": invite.accepted_at,
        "accept_url": _accept_url(invite.token),
        "email_sent": invite.email_sent,
    }


def _send_invite_email(invite: Invite) -> bool:
    if not is_connected():
        return False
    subject, body = email_templates.invite_message(_accept_url(invite.token), INVITE_EXPIRY_DAYS)
    try:
        gmail_service.send_email(subject, body, to=invite.email)
        return True
    except Exception:
        logger.exception("배우자 초대 이메일 발송 실패: %s", invite.email)
        return False


def create_invite(db: Session, invited_by_id: uuid.UUID, email: str, now: datetime | None = None) -> Invite:
    now = now or now_kst()
    if not user_service.household_has_capacity(db):
        raise HouseholdFullError("이미 두 명의 사용자가 등록되어 있습니다.")
    # 지금 가구에 있는 사람(대개 초대하는 본인)의 주소로 초대하면 아무도 들어오지 못하는 초대만 남는다. 가구에서 나간
    # 배우자는 다시 초대해 복구할 수 있어야 하므로 활성 사용자만 본다.
    if any(user.email.strip().lower() == email for user in user_service.list_users(db)):
        raise AlreadyMemberError("이미 가구에 있는 사람의 이메일이에요. 배우자의 이메일을 적어 주세요.")

    # 대소문자를 다듬기 전에 만든 초대도 같은 사람으로 본다.
    existing = (
        db.query(Invite).filter(func.lower(Invite.email) == email, Invite.accepted_at.is_(None)).first()
    )
    if existing is not None:
        existing.token = secrets.token_urlsafe(32)
        existing.expires_at = now + timedelta(days=INVITE_EXPIRY_DAYS)
        existing.invited_by_id = invited_by_id
        invite = existing
    else:
        invite = Invite(
            email=email,
            token=secrets.token_urlsafe(32),
            invited_by_id=invited_by_id,
            expires_at=now + timedelta(days=INVITE_EXPIRY_DAYS),
        )
        db.add(invite)
    db.commit()
    db.refresh(invite)

    invite.email_sent = _send_invite_email(invite)
    return invite


def list_invites(db: Session) -> list[Invite]:
    return db.query(Invite).order_by(Invite.created_at.desc()).all()


def cancel_invite(db: Session, invite_id: uuid.UUID) -> None:
    invite = db.get(Invite, invite_id)
    if invite is None:
        raise InviteNotFoundError("초대를 찾을 수 없습니다.")
    if invite.accepted_at is not None:
        raise InviteAlreadyAcceptedError("이미 수락된 초대는 취소할 수 없습니다.")
    db.delete(invite)
    db.commit()


def get_invite_by_token(db: Session, token: str, now: datetime | None = None) -> Invite:
    now = now or now_kst()
    invite = db.query(Invite).filter(Invite.token == token).first()
    if invite is None:
        raise InviteNotFoundError("초대를 찾을 수 없습니다.")
    if invite.accepted_at is not None:
        raise InviteAlreadyAcceptedError("이미 수락된 초대입니다.")
    if invite.expires_at < now:
        raise InviteExpiredError("초대가 만료되었습니다.")
    return invite


def accept_invite(
    db: Session,
    token: str,
    user_id: uuid.UUID,
    email: str,
    display_name: str,
    now: datetime | None = None,
) -> User:
    now = now or now_kst()
    invite = get_invite_by_token(db, token, now=now)

    if email.strip().lower() != invite.email.strip().lower():
        raise InviteEmailMismatchError("초대받은 이메일 계정으로만 수락할 수 있습니다.")

    user = db.get(User, user_id)
    if user is None:
        if not user_service.household_has_capacity(db):
            raise HouseholdFullError("이미 두 명의 사용자가 등록되어 있습니다.")
        user = user_service.mirror_supabase_user(db, user_id, invite.email)
    elif user.removed_at is not None:
        # 제거한 배우자를 다시 초대한 경우 — 지난 기록이 이 행을 참조하므로 새로 만들지 않고 복구한다.
        if not user_service.household_has_capacity(db):
            raise HouseholdFullError("이미 두 명의 사용자가 등록되어 있습니다.")
        user.removed_at = None
        user.removed_by_id = None
    # 새로 만든 경우에도 이름은 여기서 덮는다 — 수락 화면과 병렬로 들어온 다른 요청이 먼저
    # 자동 미러링(get_current_user)으로 행을 만들었어도 PK 충돌 없이 이어간다(mirror_supabase_user).
    user.display_name = display_name
    invite.accepted_at = now
    db.commit()
    db.refresh(user)
    return user
