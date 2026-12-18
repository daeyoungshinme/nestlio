"""계좌 용도(`Account.role`) — 부부 통장 구성에서 이 통장이 맡는 역할. NULL은 미지정.
비상금·적금·투자는 저축상품(`SavingsProduct.product_type`)이 원본이라 여기 두지 않는다.
값을 추가하면 프론트 `constants/accounts.ts`의 라벨도 함께 고친다."""

from typing import Literal, get_args

AccountRole = Literal["salary", "fixed", "living", "allowance", "other"]
ACCOUNT_ROLES: tuple[str, ...] = get_args(AccountRole)

ACCOUNT_ROLE_LABELS: dict[str, str] = {
    "salary": "월급통장",
    "fixed": "고정비 통장",
    "living": "생활비 통장",
    "allowance": "용돈 통장",
    "other": "기타",
}

# 한 사람의 돈이 드나드는 통장이라 소유자(owner_user_id)가 있어야 하는 용도
OWNER_REQUIRED_ROLES: frozenset[str] = frozenset({"salary", "allowance"})

# 부부가 함께 쓰는 통장 용도 — 명의자 없이 두는 게 정상이라 정산의 "명의자 없는 계좌" 안내에서 뺀다
SHARED_ACCOUNT_ROLES: frozenset[str] = frozenset({"fixed", "living"})
