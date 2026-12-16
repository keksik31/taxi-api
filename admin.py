from fastapi import APIRouter
from sqlalchemy import select

from auth import create_user
from database import DatabaseSession
from models import Role, User
from schemas import DriverResponse, RegisterRequest
from security import ROLE_RESPONSES, admin_required

router = APIRouter(
    prefix="/admin",
    tags=["Администрирование"],
    dependencies=[admin_required],
    responses=ROLE_RESPONSES,
)


@router.post(
    "/drivers",
    status_code=201,
    response_model=DriverResponse,
    responses={409: {"description": "Email уже зарегистрирован"}},
)
def create_driver(data: RegisterRequest, db: DatabaseSession) -> User:
    return create_user(db, data, Role.DRIVER)


@router.get("/drivers", response_model=list[DriverResponse])
def list_drivers(db: DatabaseSession) -> list[User]:
    return list(db.scalars(select(User).where(User.role == Role.DRIVER).order_by(User.id)))
