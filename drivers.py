from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update

from database import DatabaseSession
from models import DRIVER_ACTIVE_STATUSES, Ride, RideStatus, User
from schemas import AvailabilityUpdate, AvailableRideResponse, DriverResponse
from security import ROLE_RESPONSES, Driver

router = APIRouter(prefix="/drivers/me", tags=["Водители"], responses=ROLE_RESPONSES)


@router.patch(
    "/availability",
    response_model=DriverResponse,
    responses={409: {"description": "У водителя есть активная поездка"}},
)
def set_availability(data: AvailabilityUpdate, driver: Driver, db: DatabaseSession) -> User:
    statement = update(User).where(User.id == driver.id)
    if not data.is_online:
        active_ride = select(Ride.id).where(
            Ride.driver_id == driver.id, Ride.status.in_(DRIVER_ACTIVE_STATUSES)
        ).exists()
        statement = statement.where(~active_ride)
    changed = db.scalars(statement.values(is_online=data.is_online).returning(User)).first()
    if changed is None:
        db.rollback()
        raise HTTPException(status_code=409, detail="Сначала завершите активную поездку")
    db.commit()
    return changed


@router.get("/available-rides", response_model=list[AvailableRideResponse])
def available_rides(driver: Driver, db: DatabaseSession) -> list[Ride]:
    if not driver.is_online:
        return []
    active_ride = db.scalar(
        select(Ride.id).where(Ride.driver_id == driver.id, Ride.status.in_(DRIVER_ACTIVE_STATUSES))
    )
    if active_ride is not None:
        return []
    query = select(Ride).where(Ride.status == RideStatus.PENDING).order_by(Ride.id)
    return list(db.scalars(query))
