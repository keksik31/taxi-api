from fastapi import APIRouter
from sqlalchemy import select

from database import DatabaseSession
from models import DRIVER_ACTIVE_STATUSES, Ride, RideStatus, User
from schemas import AvailabilityUpdate, AvailableRideResponse, DriverResponse
from security import ROLE_RESPONSES, Driver

router = APIRouter(prefix="/drivers/me", tags=["Водители"], responses=ROLE_RESPONSES)


@router.patch("/availability", response_model=DriverResponse)
def set_availability(data: AvailabilityUpdate, driver: Driver, db: DatabaseSession) -> User:
    driver.is_online = data.is_online
    db.commit()
    return driver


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
