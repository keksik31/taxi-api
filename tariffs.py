from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import DatabaseSession, commit_unique
from models import Tariff
from schemas import Identifier, TariffCreate, TariffResponse, TariffUpdate
from security import ROLE_RESPONSES, admin_required

router = APIRouter(prefix="/tariffs", tags=["Тарифы"])
TARIFF_NOT_FOUND = {404: {"description": "Тариф не найден"}}


def get_active_tariff(db: Session, tariff_id: int) -> Tariff:
    tariff = db.get(Tariff, tariff_id)
    if tariff is None or not tariff.is_active:
        raise HTTPException(status_code=404, detail="Тариф не найден")
    return tariff


@router.get("", response_model=list[TariffResponse])
def list_tariffs(db: DatabaseSession) -> list[Tariff]:
    query = select(Tariff).where(Tariff.is_active.is_(True)).order_by(Tariff.id)
    return list(db.scalars(query))


@router.get("/{tariff_id}", response_model=TariffResponse, responses=TARIFF_NOT_FOUND)
def read_tariff(tariff_id: Identifier, db: DatabaseSession) -> Tariff:
    return get_active_tariff(db, tariff_id)


@router.post(
    "",
    status_code=201,
    response_model=TariffResponse,
    dependencies=[admin_required],
    responses={**ROLE_RESPONSES, 409: {"description": "Название тарифа уже занято"}},
)
def create_tariff(data: TariffCreate, db: DatabaseSession) -> Tariff:
    tariff = Tariff(**data.model_dump())
    db.add(tariff)
    commit_unique(db, "Название тарифа уже занято")
    return tariff


@router.patch(
    "/{tariff_id}",
    response_model=TariffResponse,
    dependencies=[admin_required],
    responses={**ROLE_RESPONSES, **TARIFF_NOT_FOUND, 409: {"description": "Название тарифа уже занято"}},
)
def update_tariff(tariff_id: Identifier, data: TariffUpdate, db: DatabaseSession) -> Tariff:
    tariff = db.get(Tariff, tariff_id)
    if tariff is None:
        raise HTTPException(status_code=404, detail="Тариф не найден")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(tariff, field, value)
    commit_unique(db, "Название тарифа уже занято")
    return tariff
