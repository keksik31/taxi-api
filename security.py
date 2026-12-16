from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

from database import DatabaseSession
from models import Role, User

JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = 30
AUTH_RESPONSES = {401: {"description": "Требуется действительный токен"}}
ROLE_RESPONSES = {**AUTH_RESPONSES, 403: {"description": "Недостаточно прав"}}
bearer_scheme = HTTPBearer(auto_error=False)
password_hasher = PasswordHash.recommended()


def create_access_token(user_id: int, secret: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires_at}, secret, algorithm=JWT_ALGORITHM)


def auth_error(detail: str = "Требуется действительный токен") -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DatabaseSession,
) -> User:
    if credentials is None:
        raise auth_error()
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise auth_error() from None

    user = db.get(User, user_id) if 0 < user_id < 2**63 else None
    if user is None:
        raise auth_error()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(role: Role) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role != role:
            raise HTTPException(status_code=403, detail="Недостаточно прав")
        return user

    return check


Passenger = Annotated[User, Depends(require_role(Role.PASSENGER))]
Driver = Annotated[User, Depends(require_role(Role.DRIVER))]
admin_required = Depends(require_role(Role.ADMIN))
