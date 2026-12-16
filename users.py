from fastapi import APIRouter

from database import DatabaseSession
from models import User
from schemas import ProfileUpdate, UserResponse
from security import AUTH_RESPONSES, CurrentUser

router = APIRouter(prefix="/users", tags=["Пользователи"], responses=AUTH_RESPONSES)


@router.get("/me", response_model=UserResponse)
def read_me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=UserResponse)
def update_me(data: ProfileUpdate, user: CurrentUser, db: DatabaseSession) -> User:
    user.name = data.name
    db.commit()
    return user
