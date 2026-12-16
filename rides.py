from sqlite3 import SQLITE_CONSTRAINT_UNIQUE

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement, Update

from database import DatabaseSession, commit_unique
from domain import PREVIOUS_STATUSES, calculate_price
from models import Review, Ride, RideStatus, Role, User
from routing import route_distance
from schemas import (
    EstimateRequest,
    EstimateResponse,
    Identifier,
    ReviewCreate,
    ReviewResponse,
    RideCreate,
    RideResponse,
)
from security import ROLE_RESPONSES, CurrentUser, Driver, Passenger
from tariffs import TARIFF_NOT_FOUND, get_active_tariff

router = APIRouter(prefix="/rides", tags=["Поездки"], responses=ROLE_RESPONSES)
RIDE_NOT_FOUND = {404: {"description": "Поездка не найдена"}}
CHANGE_RESPONSES = {
    **RIDE_NOT_FOUND,
    409: {"description": "Операция недоступна при текущем состоянии поездки или водителя"},
}


def participant_filter(user: User) -> ColumnElement[bool]:
    if user.role == Role.PASSENGER:
        return Ride.passenger_id == user.id
    if user.role == Role.DRIVER:
        return Ride.driver_id == user.id
    raise HTTPException(status_code=403, detail="Недостаточно прав")


def participant_ride(db: Session, ride_id: int, participant: ColumnElement[bool]) -> Ride:
    ride = db.scalar(select(Ride).where(Ride.id == ride_id, participant))
    if ride is None:
        raise HTTPException(status_code=404, detail="Поездка не найдена")
    return ride


def commit_ride_update(db: Session, statement: Update) -> Ride | None:
    try:
        ride = db.scalars(statement.returning(Ride)).first()
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(status_code=409, detail="У водителя уже есть активная поездка") from error
    return ride


def change_owned_status(
    db: Session,
    ride_id: int,
    participant: ColumnElement[bool],
    target: RideStatus,
) -> Ride:
    statement = update(Ride).where(
        Ride.id == ride_id,
        participant,
        Ride.status.in_(PREVIOUS_STATUSES[target]),
    ).values(status=target)
    ride = commit_ride_update(db, statement)
    if ride is None:
        participant_ride(db, ride_id, participant)
        raise HTTPException(status_code=409, detail="Недопустимый переход статуса")
    return ride


def calculate_estimate(data: EstimateRequest, db: Session) -> EstimateResponse:
    tariff = get_active_tariff(db, data.tariff_id)
    try:
        distance = route_distance(data.pickup_address, data.destination_address)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "loc": ["body"],
                    "msg": str(error),
                    "type": "route_not_found",
                }
            ],
        ) from error
    return EstimateResponse(
        tariff_id=tariff.id,
        distance_km=distance,
        price=calculate_price(tariff.base_price, tariff.price_per_km, distance),
    )


@router.post("/estimate", response_model=EstimateResponse, responses=TARIFF_NOT_FOUND)
def estimate_ride(data: EstimateRequest, _passenger: Passenger, db: DatabaseSession) -> EstimateResponse:
    return calculate_estimate(data, db)


@router.post(
    "",
    status_code=201,
    response_model=RideResponse,
    responses={**TARIFF_NOT_FOUND, 409: {"description": "Цена изменилась или есть активная поездка"}},
)
def create_ride(data: RideCreate, passenger: Passenger, db: DatabaseSession) -> Ride:
    quote = calculate_estimate(data, db)
    if data.expected_price != quote.price:
        raise HTTPException(
            status_code=409,
            detail={"message": "Цена изменилась. Подтвердите новую стоимость", "new_price": quote.price},
        )
    ride = Ride(
        tariff_id=data.tariff_id,
        pickup_address=data.pickup_address,
        destination_address=data.destination_address,
        distance_km=quote.distance_km,
        passenger_id=passenger.id,
        price=quote.price,
    )
    db.add(ride)
    commit_unique(db, "У пассажира уже есть активная поездка")
    return ride


@router.get("", response_model=list[RideResponse])
def list_rides(
    user: CurrentUser,
    db: DatabaseSession,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=2**63 - 1),
) -> list[Ride]:
    query = (
        select(Ride).where(participant_filter(user))
        .order_by(Ride.id.desc()).limit(limit).offset(offset)
    )
    return list(db.scalars(query))


@router.get("/{ride_id}", response_model=RideResponse, responses=RIDE_NOT_FOUND)
def read_ride(ride_id: Identifier, user: CurrentUser, db: DatabaseSession) -> Ride:
    return participant_ride(db, ride_id, participant_filter(user))


@router.post("/{ride_id}/accept", response_model=RideResponse, responses=CHANGE_RESPONSES)
def accept_ride(ride_id: Identifier, driver: Driver, db: DatabaseSession) -> Ride:
    driver_online = select(User.id).where(
        User.id == driver.id, User.is_online.is_(True)
    ).exists()
    statement = update(Ride).where(
        Ride.id == ride_id,
        Ride.status.in_(PREVIOUS_STATUSES[RideStatus.ACCEPTED]),
        driver_online,
    ).values(driver_id=driver.id, status=RideStatus.ACCEPTED)
    ride = commit_ride_update(db, statement)
    if ride is None:
        if db.get(Ride, ride_id) is None:
            raise HTTPException(status_code=404, detail="Поездка не найдена")
        raise HTTPException(status_code=409, detail="Заказ или водитель сейчас недоступен")
    return ride


@router.post("/{ride_id}/start", response_model=RideResponse, responses=CHANGE_RESPONSES)
def start_ride(ride_id: Identifier, driver: Driver, db: DatabaseSession) -> Ride:
    return change_owned_status(db, ride_id, Ride.driver_id == driver.id, RideStatus.IN_PROGRESS)


@router.post("/{ride_id}/complete", response_model=RideResponse, responses=CHANGE_RESPONSES)
def complete_ride(ride_id: Identifier, driver: Driver, db: DatabaseSession) -> Ride:
    return change_owned_status(db, ride_id, Ride.driver_id == driver.id, RideStatus.COMPLETED)


@router.post("/{ride_id}/cancel", response_model=RideResponse, responses=CHANGE_RESPONSES)
def cancel_ride(ride_id: Identifier, passenger: Passenger, db: DatabaseSession) -> Ride:
    return change_owned_status(
        db, ride_id, Ride.passenger_id == passenger.id, RideStatus.CANCELLED
    )


@router.post(
    "/{ride_id}/review",
    status_code=201,
    response_model=ReviewResponse,
    responses={
        **RIDE_NOT_FOUND,
        409: {"description": "Поездка не завершена или отзыв уже оставлен"},
    },
)
def create_review(
    ride_id: Identifier, data: ReviewCreate, passenger: Passenger, db: DatabaseSession
) -> Review:
    ride = participant_ride(db, ride_id, Ride.passenger_id == passenger.id)
    if ride.status != RideStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Отзыв доступен после завершения поездки")
    review = Review(ride_id=ride.id, **data.model_dump())
    db.add(review)
    commit_unique(db, "Отзыв на эту поездку уже оставлен")
    return review


@router.get(
    "/{ride_id}/review",
    response_model=ReviewResponse,
    responses={404: {"description": "Поездка или отзыв не найдены"}},
)
def read_review(ride_id: Identifier, user: CurrentUser, db: DatabaseSession) -> Review:
    ride = participant_ride(db, ride_id, participant_filter(user))
    review = db.scalar(select(Review).where(Review.ride_id == ride.id))
    if review is None:
        raise HTTPException(status_code=404, detail="Отзыв не найден")
    return review
