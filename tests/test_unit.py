from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from domain import PREVIOUS_STATUSES, calculate_price
from models import RideStatus
from login_limit import LoginRateLimiter
from routing import route_distance
from demo_flow import request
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


@pytest.mark.parametrize("distance", [0, 8, 201, 1.5, "8"])
def test_client_distance_rejected(distance):
    with pytest.raises(ValidationError):
        EstimateRequest(
            tariff_id=1, pickup_address="Томск, проспект Ленина, 40",
            destination_address="Томск, улица Вершинина, 74", distance_km=distance
        )


@pytest.mark.parametrize("rating", [0, 6])
def test_invalid_rating(rating):
    with pytest.raises(ValidationError):
        ReviewCreate(rating=rating)


def test_partial_tariff_update():
    data = TariffUpdate(is_active=False)
    assert data.model_dump(exclude_unset=True) == {"is_active": False}


def test_route_distance():
    start = "Томск, проспект Ленина, 40"
    end = "Томск, улица Вершинина, 74"
    assert route_distance(start.upper(), end) == 8
    assert route_distance(end, start) == 8
    with pytest.raises(ValueError):
        route_distance(start, "Неизвестный адрес")


def test_login_limit_expires_and_is_separate_per_ip():
    now = [0.0]
    limiter = LoginRateLimiter(limit=2, window=60, clock=lambda: now[0])
    limiter.check("first")
    limiter.check("first")
    with pytest.raises(HTTPException) as error:
        limiter.check("first")
    assert error.value.status_code == 429
    limiter.check("second")
    now[0] = 60.0
    limiter.check("first")


@pytest.mark.parametrize(("status", "body", "expected"), [
    (204, b"", None),
    (200, b'{"ok": true}', {"ok": True}),
    (200, b"plain text", "plain text"),
])
def test_demo_handles_response_formats(status, body, expected):
    with patch("demo_flow.HTTPConnection") as connection:
        response = connection.return_value.getresponse.return_value
        response.status = status
        response.read.return_value = body
        assert request("GET", "/test", status) == expected
        connection.return_value.close.assert_called_once()


def test_demo_handles_non_json_error():
    with patch("demo_flow.HTTPConnection") as connection:
        response = connection.return_value.getresponse.return_value
        response.status = 500
        response.read.return_value = b"Internal Server Error"
        with pytest.raises(RuntimeError, match="received 500"):
            request("GET", "/test", 200)
        connection.return_value.close.assert_called_once()
