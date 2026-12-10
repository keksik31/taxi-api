from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Role(StrEnum):
    PASSENGER = "passenger"
    DRIVER = "driver"
    ADMIN = "admin"


class RideStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


DRIVER_ACTIVE_STATUSES = (RideStatus.ACCEPTED, RideStatus.IN_PROGRESS)
PASSENGER_ACTIVE_STATUSES = (RideStatus.PENDING, *DRIVER_ACTIVE_STATUSES)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('passenger', 'driver', 'admin')", name="valid_user_role"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(9), default=Role.PASSENGER)
    is_online: Mapped[bool] = mapped_column(default=False)


class Tariff(Base):
    __tablename__ = "tariffs"
    __table_args__ = (
        CheckConstraint("base_price >= 0", name="valid_tariff_base_price"),
        CheckConstraint("price_per_km > 0", name="valid_tariff_km_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    base_price: Mapped[int]
    price_per_km: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=True)


class Ride(Base):
    __tablename__ = "rides"
    __table_args__ = (
        CheckConstraint("distance_km BETWEEN 1 AND 200", name="valid_distance"),
        CheckConstraint("price >= 0", name="valid_ride_price"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'in_progress', 'completed', 'cancelled')",
            name="valid_ride_status",
        ),
        CheckConstraint(
            "(status = 'pending' AND driver_id IS NULL) OR status = 'cancelled' "
            "OR (status IN ('accepted', 'in_progress', 'completed') AND driver_id IS NOT NULL)",
            name="driver_required_after_acceptance",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    tariff_id: Mapped[int] = mapped_column(ForeignKey("tariffs.id"))
    pickup_address: Mapped[str] = mapped_column(String(250))
    destination_address: Mapped[str] = mapped_column(String(250))
    distance_km: Mapped[int]
    price: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default=RideStatus.PENDING)


Index(
    "unique_active_ride_per_passenger",
    Ride.passenger_id,
    unique=True,
    sqlite_where=Ride.status.in_(PASSENGER_ACTIVE_STATUSES),
)
Index(
    "unique_active_ride_per_driver",
    Ride.driver_id,
    unique=True,
    sqlite_where=Ride.status.in_(DRIVER_ACTIVE_STATUSES),
)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="valid_review_rating"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("rides.id"), unique=True)
    rating: Mapped[int]
    comment: Mapped[str] = mapped_column(String(500), default="")
