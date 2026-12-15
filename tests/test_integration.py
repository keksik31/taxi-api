from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex, token_urlsafe
from sqlite3 import IntegrityError, connect

import pytest

import jwt
from fastapi.testclient import TestClient

from database import create_sqlite_engine
from main import create_app
from security import JWT_ALGORITHM, password_hasher

TARIFF = {"name": "Эконом", "base_price": 150, "price_per_km": 25}
RIDE = {
    "pickup_address": "Томск, проспект Ленина, 40",
    "destination_address": "Томск, улица Вершинина, 74",
}
EXPECTED_OPERATIONS = {
    ("post", "/auth/register"), ("post", "/auth/login"),
    ("get", "/users/me"), ("patch", "/users/me"),
    ("get", "/tariffs"), ("get", "/tariffs/{tariff_id}"),
    ("post", "/tariffs"), ("patch", "/tariffs/{tariff_id}"),
    ("post", "/rides/estimate"), ("post", "/rides"), ("get", "/rides"),
    ("get", "/rides/{ride_id}"), ("post", "/rides/{ride_id}/accept"),
    ("post", "/rides/{ride_id}/start"), ("post", "/rides/{ride_id}/complete"),
    ("post", "/rides/{ride_id}/cancel"), ("post", "/rides/{ride_id}/review"),
    ("get", "/rides/{ride_id}/review"), ("patch", "/drivers/me/availability"),
    ("get", "/drivers/me/available-rides"), ("post", "/admin/drivers"), ("get", "/admin/drivers"),
}


def create_tariff(client, admin):
    response = client.post("/tariffs", json=TARIFF, headers=admin)
    assert response.status_code == 201
    return response.json()["id"]


def create_ride(client, passenger, tariff_id):
    data = {**RIDE, "tariff_id": tariff_id}
    quote = client.post("/rides/estimate", json=data, headers=passenger)
    assert quote.status_code == 200
    response = client.post(
        "/rides", json={**data, "expected_price": quote.json()["price"]}, headers=passenger
    )
    assert response.status_code == 201
    return f"/rides/{response.json()['id']}"


def go_online(client, driver):
    response = client.patch("/drivers/me/availability", json={"is_online": True}, headers=driver)
    assert response.status_code == 200
    assert response.json()["is_online"] is True


def test_openapi_contains_all_22_operations(api):
    client, _, _ = api
    paths = client.get("/openapi.json").json()["paths"]
    assert {(method, path) for path, methods in paths.items() for method in methods} == EXPECTED_OPERATIONS
    assert client.get("/health").json() == {"status": "ok"}


def test_registration_login_and_profile(api):
    client, _, _ = api
    password = token_urlsafe(24)
    payload = {"name": " Новый пассажир ", "email": "New@example.com", "password": password}
    registered = client.post("/auth/register", json=payload)
    assert registered.status_code == 201
    assert registered.json()["role"] == "passenger"
    assert registered.json()["email"] == "new@example.com"
    assert set(registered.json()) == {"id", "email", "name", "role"}
    assert client.post("/auth/register", json=payload).status_code == 409
    wrong_role = client.post("/auth/register", json={**payload, "role": "admin"})
    assert wrong_role.status_code == 422 and password not in wrong_role.text
    wrong_login = client.post("/auth/login", json={"email": payload["email"], "password": token_hex(8)})
    assert wrong_login.status_code == 401
    token = client.post("/auth/login", json={"email": payload["email"], "password": password}).json()
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    assert client.get("/users/me").status_code == 401
    profile = client.get("/users/me", headers=headers)
    assert profile.json() == registered.json()
    changed = client.patch("/users/me", json={"name": "Новое имя"}, headers=headers)
    assert changed.status_code == 200 and changed.json()["name"] == "Новое имя"


def test_expired_token_is_rejected(tmp_path):
    secret = token_hex(32)
    engine = create_sqlite_engine(tmp_path / "tokens.sqlite")
    with TestClient(create_app(engine, secret)) as client:
        expired = jwt.encode(
            {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
            secret,
            algorithm=JWT_ALGORITHM,
        )
        result = client.get("/users/me", headers={"Authorization": f"Bearer {expired}"})
        assert result.status_code == 401 and result.headers["WWW-Authenticate"] == "Bearer"


def test_admin_tariffs_and_drivers(api):
    client, headers, _ = api
    admin, passenger = headers("admin"), headers("passenger")
    assert client.post("/tariffs", json=TARIFF).status_code == 401
    assert client.post("/tariffs", json=TARIFF, headers=passenger).status_code == 403
    identifier = create_tariff(client, admin)
    assert client.post("/tariffs", json=TARIFF, headers=admin).status_code == 409
    assert client.get(f"/tariffs/{identifier}").json()["price_per_km"] == 25
    assert client.get("/tariffs/9223372036854775808").status_code == 422
    changed = client.patch(
        f"/tariffs/{identifier}", json={"base_price": 200}, headers=admin
    ).json()
    assert changed["base_price"] == 200 and changed["price_per_km"] == 25
    assert client.patch(
        f"/tariffs/{identifier}", json={"is_active": False}, headers=admin
    ).status_code == 200
    assert client.get("/tariffs").json() == []
    assert client.get(f"/tariffs/{identifier}").status_code == 404

    data = {"name": "Водитель", "email": "new-driver@example.com", "password": token_urlsafe(24)}
    assert client.post("/admin/drivers", json=data, headers=passenger).status_code == 403
    driver = client.post("/admin/drivers", json=data, headers=admin)
    assert driver.status_code == 201
    assert driver.json()["role"] == "driver" and not driver.json()["is_online"]
    listing = client.get("/admin/drivers", headers=admin)
    assert any(item["email"] == data["email"] for item in listing.json())
    assert "password_hash" not in listing.text


def test_full_ride_and_review(api):
    client, headers, _ = api
    admin, passenger, driver = headers("admin"), headers("passenger"), headers("driver")
    stranger = headers("other_passenger")
    tariff_id = create_tariff(client, admin)
    estimate = client.post(
        "/rides/estimate", json={**RIDE, "tariff_id": tariff_id}, headers=passenger
    )
    assert estimate.status_code == 200 and estimate.json()["price"] == 350
    ride_path = create_ride(client, passenger, tariff_id)
    assert client.post("/rides", json={**RIDE, "tariff_id": tariff_id, "expected_price": 350}, headers=passenger).status_code == 409
    assert client.get(ride_path, headers=stranger).status_code == 404
    assert client.post(f"{ride_path}/accept", headers=passenger).status_code == 403
    assert client.post(f"{ride_path}/accept", headers=driver).status_code == 409
    go_online(client, driver)
    queue = client.get("/drivers/me/available-rides", headers=driver).json()
    assert queue and set(queue[0]) == {"id", "price", "tariff_id", "distance_km"}
    assert client.post(f"{ride_path}/accept", headers=driver).json()["status"] == "accepted"
    assert client.get("/drivers/me/available-rides", headers=driver).json() == []
    assert client.post(f"{ride_path}/complete", headers=driver).status_code == 409
    assert client.post(f"{ride_path}/start", headers=driver).json()["status"] == "in_progress"
    assert client.post(f"{ride_path}/cancel", headers=passenger).status_code == 409
    assert client.post(f"{ride_path}/review", json={"rating": 5}, headers=passenger).status_code == 409
    assert client.post(f"{ride_path}/complete", headers=driver).json()["status"] == "completed"
    review = client.post(f"{ride_path}/review", json={"rating": 5}, headers=passenger)
    assert review.status_code == 201
    assert client.post(f"{ride_path}/review", json={"rating": 4}, headers=passenger).status_code == 409
    assert client.get(f"{ride_path}/review", headers=driver).json() == review.json()
    assert client.get(f"{ride_path}/review", headers=stranger).status_code == 404
    assert len(client.get("/rides", headers=driver).json()) == 1
    assert client.get("/rides", headers=stranger).json() == []

    client.patch(f"/tariffs/{tariff_id}", json={"price_per_km": 40}, headers=admin)
    assert client.get(ride_path, headers=passenger).json()["price"] == 350
    second_path = create_ride(client, passenger, tariff_id)
    assert client.get(second_path, headers=passenger).json()["price"] == 470


def test_cancel_releases_passenger_and_driver(api):
    client, headers, _ = api
    admin, passenger, driver = headers("admin"), headers("passenger"), headers("driver")
    tariff_id = create_tariff(client, admin)
    ride_path = create_ride(client, passenger, tariff_id)
    go_online(client, driver)
    assert client.post(f"{ride_path}/accept", headers=driver).status_code == 200
    assert client.post(f"{ride_path}/cancel", headers=passenger).json()["status"] == "cancelled"
    retry_path = create_ride(client, passenger, tariff_id)
    assert client.post(f"{retry_path}/accept", headers=driver).status_code == 200


def test_concurrent_drivers_can_claim_ride_once(api):
    client, headers, _ = api
    admin, passenger = headers("admin"), headers("passenger")
    driver, second = headers("driver"), headers("second_driver")
    ride_path = create_ride(client, passenger, create_tariff(client, admin))
    go_online(client, driver)
    go_online(client, second)

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = sorted(pool.map(
            lambda h: client.post(f"{ride_path}/accept", headers=h).status_code,
            (driver, second),
        ))
    assert result == [200, 409]


def test_driver_cannot_claim_two_active_orders(api):
    client, headers, _ = api
    admin, driver = headers("admin"), headers("driver")
    tariff_id = create_tariff(client, admin)
    a = create_ride(client, headers("passenger"), tariff_id)
    b = create_ride(client, headers("other_passenger"), tariff_id)
    go_online(client, driver)

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(
            lambda path: client.post(f"{path}/accept", headers=driver).status_code, (a, b)
        ))
    assert statuses == [200, 409]


def test_existing_users_and_tariffs_are_preserved(tmp_path):
    path = tmp_path / "legacy.sqlite"
    password = token_urlsafe(24)
    with connect(path) as db:
        db.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
            "email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL, "
            "is_online BOOLEAN NOT NULL)"
        )
        db.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
            (1, "Старый профиль", "old@example.com", password_hasher.hash(password), "passenger", 0),
        )
        db.execute(
            "CREATE TABLE tariffs (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, "
            "base_price INTEGER NOT NULL, price_per_km INTEGER NOT NULL, is_active BOOLEAN NOT NULL)"
        )
        db.execute("INSERT INTO tariffs VALUES (1, 'Старый тариф', 150, 25, 1)")

    app = create_app(create_sqlite_engine(path), token_hex(32))
    with TestClient(app) as client:
        token = client.post(
            "/auth/login", json={"email": "old@example.com", "password": password}
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/users/me", headers=headers).json()["name"] == "Старый профиль"
        assert client.get("/tariffs").json()[0]["name"] == "Старый тариф"
        assert create_ride(client, headers, 1) == "/rides/1"
        with connect(path) as db:
            with pytest.raises(IntegrityError):
                db.execute("UPDATE users SET name = '   ' WHERE id=1")
            with pytest.raises(IntegrityError):
                db.execute("UPDATE tariffs SET name = char(9) WHERE id=1")


def test_driver_cannot_go_offline_until_ride_ends(api):
    client, headers, _ = api
    admin, passenger, driver = headers("admin"), headers("passenger"), headers("driver")
    path = create_ride(client, passenger, create_tariff(client, admin))
    go_online(client, driver)
    assert client.post(f"{path}/accept", headers=driver).status_code == 200
    offline = {"is_online": False}
    assert client.patch("/drivers/me/availability", json=offline, headers=driver).status_code == 409
    assert client.post(f"{path}/start", headers=driver).status_code == 200
    assert client.patch("/drivers/me/availability", json=offline, headers=driver).status_code == 409
    assert client.post(f"{path}/complete", headers=driver).status_code == 200
    response = client.patch("/drivers/me/availability", json=offline, headers=driver)
    assert response.status_code == 200 and response.json()["is_online"] is False


def test_rides_pagination(api):
    client, headers, _ = api
    admin, passenger, stranger = headers("admin"), headers("passenger"), headers("other_passenger")
    tariff = create_tariff(client, admin)
    for _ in range(3):
        path = create_ride(client, passenger, tariff)
        assert client.post(f"{path}/cancel", headers=passenger).status_code == 200
    create_ride(client, stranger, tariff)
    first = client.get("/rides?limit=2&offset=0", headers=passenger)
    second = client.get("/rides?limit=2&offset=2", headers=passenger)
    assert first.status_code == second.status_code == 200
    assert [r["id"] for r in first.json()] == [3, 2]
    assert [r["id"] for r in second.json()] == [1]
    assert client.get("/rides?offset=3", headers=passenger).json() == []
    for query in ("limit=0", "limit=101", "offset=-1"):
        assert client.get(f"/rides?{query}", headers=passenger).status_code == 422


def test_distance_is_determined_by_server(api):
    client, headers, _ = api
    admin, passenger = headers("admin"), headers("passenger")
    data = {**RIDE, "tariff_id": create_tariff(client, admin)}
    quote = client.post("/rides/estimate", json=data, headers=passenger)
    assert quote.json()["distance_km"] == 8 and quote.json()["price"] == 350
    assert client.post("/rides/estimate", json={**data, "distance_km": 1}, headers=passenger).status_code == 422
    assert client.post("/rides", json={**data, "distance_km": 1, "expected_price": 175}, headers=passenger).status_code == 422
    unknown = {**data, "destination_address": "Неизвестный адрес"}
    assert client.post("/rides/estimate", json=unknown, headers=passenger).status_code == 422
    assert client.post("/rides", json={**unknown, "expected_price": 350}, headers=passenger).status_code == 422
    result = client.post("/rides", json={**data, "expected_price": 350}, headers=passenger)
    assert result.status_code == 201 and result.json()["distance_km"] == 8


def test_price_change_requires_confirmation(api):
    client, headers, _ = api
    admin, passenger = headers("admin"), headers("passenger")
    tariff = create_tariff(client, admin)
    data = {**RIDE, "tariff_id": tariff}
    quote = client.post("/rides/estimate", json=data, headers=passenger).json()
    assert quote["price"] == 350
    assert client.patch(f"/tariffs/{tariff}", json={"price_per_km": 40}, headers=admin).status_code == 200
    old_price = client.post("/rides", json={**data, "expected_price": quote["price"]}, headers=passenger)
    assert old_price.status_code == 409
    assert old_price.json()["detail"]["new_price"] == 470
    assert client.get("/rides", headers=passenger).json() == []
    confirmed = client.post("/rides", json={**data, "expected_price": 470}, headers=passenger)
    assert confirmed.status_code == 201 and confirmed.json()["price"] == 470


def test_login_rate_limit(api):
    client, _, credentials = api
    for _ in range(5):
        wrong = {**credentials["passenger"], "password": "wrong"}
        assert client.post("/auth/login", json=wrong).status_code == 401
    blocked = client.post("/auth/login", json=credentials["passenger"])
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


def test_blank_fields_rejected_by_database(api):
    client, headers, _ = api
    admin, passenger = headers("admin"), headers("passenger")
    create_ride(client, passenger, create_tariff(client, admin))
    from sqlalchemy.exc import IntegrityError as SQLIntegrityError
    with client.app.state.db_engine.begin() as db:
        for query in (
            "UPDATE users SET name = '   '",
            "UPDATE tariffs SET name = char(9)",
            "UPDATE rides SET pickup_address = ''",
            "UPDATE rides SET destination_address = char(10, 160)",
        ):
            with pytest.raises(SQLIntegrityError):
                db.exec_driver_sql(query)


def test_duplicate_tariff_name_on_update(api):
    client, headers, _ = api
    admin = headers("admin")
    first = create_tariff(client, admin)
    second = client.post("/tariffs", json={**TARIFF, "name": "Комфорт"}, headers=admin).json()["id"]
    response = client.patch(f"/tariffs/{second}", json={"name": TARIFF["name"]}, headers=admin)
    assert response.status_code == 409
    assert client.get(f"/tariffs/{second}").json()["name"] == "Комфорт"
    assert client.patch(f"/tariffs/{second}", json={"name": None}, headers=admin).status_code == 422
    assert client.patch(f"/tariffs/{second}", json={"name": "Бизнес"}, headers=admin).status_code == 200
    assert client.get(f"/tariffs/{first}").json()["name"] == TARIFF["name"]
