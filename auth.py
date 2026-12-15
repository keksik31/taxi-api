from secrets import token_hex

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import DatabaseSession, commit_unique
from models import Role, User
from schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from security import auth_error, create_access_token, password_hasher

router = APIRouter(prefix="/auth", tags=["Аутентификация"])
unknown_user_hash = password_hasher.hash(token_hex(24))


def create_user(db: Session, data: RegisterRequest, role: Role) -> User:
    user = User(
        name=data.name,
        email=data.email.lower(),
        password_hash=password_hasher.hash(data.password.get_secret_value()),
        role=role,
    )
    db.add(user)
    commit_unique(db, "Email уже зарегистрирован")
    return user


@router.post(
    "/register",
    status_code=201,
    response_model=UserResponse,
    responses={409: {"description": "Email уже зарегистрирован"}},
)
def register(data: RegisterRequest, db: DatabaseSession) -> User:
    return create_user(db, data, Role.PASSENGER)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={401: {"description": "Неверный email или пароль"},
               429: {"description": "Слишком много попыток входа"}},
)
def login(data: LoginRequest, request: Request, db: DatabaseSession) -> TokenResponse:
    ip = request.client.host if request.client else "unknown"
    request.app.state.login_limiter.check(ip)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    stored_hash = user.password_hash if user is not None else unknown_user_hash
    valid = password_hasher.verify(data.password.get_secret_value(), stored_hash)
    if user is None or not valid:
        raise auth_error("Неверный email или пароль")
    return TokenResponse(access_token=create_access_token(user.id, request.app.state.jwt_secret))
