import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.common import bounded_str

# 형식만 본다(앞@뒤.끝, 공백 없음) — 실제로 받는 주소인지는 메일과 수락 때 Supabase가 확인한다.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InviteCreateIn(BaseModel):
    email: bounded_str(255)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        # 수락은 대소문자·앞뒤 공백을 무시하고 대조하므로(accept_invite) 저장도 같은 모양으로 — 안 그러면 같은 사람에게
        # 대기 중인 초대가 둘 생긴다.
        email = value.strip().lower()
        if not _EMAIL_RE.match(email):
            raise ValueError("이메일 주소를 확인해 주세요.")
        return email


class InviteAcceptIn(BaseModel):
    display_name: bounded_str(100)


class InviteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    invited_by_id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    accept_url: str
    email_sent: bool | None = None
