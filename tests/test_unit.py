import pytest
from pydantic import ValidationError

from domain import PREVIOUS_STATUSES, calculate_price
from models import RideStatus
from schemas import EstimateRequest, ReviewCreate, TariffUpdate


@pytest.mark.parametrize(
    ("base_price", "price_per_km", "distance", "expected"),
    [(150, 25, 8, 350), (0, 1, 1, 1), (100, 25, 200, 5100)],
)
def test_price(base_price, price_per_km, distance, expected):
    assert calculate_price(base_price, price_per_km, distance) == expected


@pytest.mark.parametrize(
    ("current", "target", "allowed"),
    [
        (RideStatus.PENDING, RideStatus.ACCEPTED, True),
        (RideStatus.ACCEPTED, RideStatus.IN_PROGRESS, True),
        (RideStatus.IN_PROGRESS, RideStatus.COMPLETED, True),
        (RideStatus.PENDING, RideStatus.CANCELLED, True),
        (RideStatus.ACCEPTED, RideStatus.CANCELLED, True),
        (RideStatus.IN_PROGRESS, RideStatus.CANCELLED, False),
        (RideStatus.COMPLETED, RideStatus.ACCEPTED, False),
        (RideStatus.PENDING, RideStatus.COMPLETED, False),
    ],
)
def test_transition_rules(current, target, allowed):
    assert (current in PREVIOUS_STATUSES[target]) is allowed


@pytest.mark.parametrize("distance", [0, 201, 1.5, "8"])
def test_invalid_distance(distance):
    with pytest.raises(ValidationError):
        EstimateRequest(tariff_id=1, distance_km=distance)


@pytest.mark.parametrize("rating", [0, 6])
def test_invalid_rating(rating):
    with pytest.raises(ValidationError):
        ReviewCreate(rating=rating)


def test_partial_tariff_update():
    data = TariffUpdate(is_active=False)
    assert data.model_dump(exclude_unset=True) == {"is_active": False}
