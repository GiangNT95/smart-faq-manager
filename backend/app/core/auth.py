"""Mock authentication (design doc section 2).

The UI sends X-User-Id and X-Role headers. This is not secure and must be
replaced by SSO before real use.
"""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Header, HTTPException, status

Role = Literal["user", "admin"]


@dataclass(frozen=True)
class CurrentUser:
    id: str
    role: Role


def current_user(
    x_user_id: Annotated[str, Header(min_length=1, max_length=64)],
    x_role: Annotated[Role, Header()] = "user",
) -> CurrentUser:
    return CurrentUser(id=x_user_id, role=x_role)


def require_admin(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user


UserDep = Annotated[CurrentUser, Depends(current_user)]
AdminDep = Annotated[CurrentUser, Depends(require_admin)]
