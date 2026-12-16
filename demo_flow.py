import json
from http.client import HTTPConnection
from secrets import token_hex, token_urlsafe

from settings import ROOT


def request(
    method: str, path: str, status: int, data: dict | None = None, token: str | None = None
):
    connection = HTTPConnection("127.0.0.1", 8000, timeout=15)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode("utf-8") if data is not None else None
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        if not raw:
            payload = None
        else:
            try:
                payload = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                payload = raw.decode("utf-8", errors="replace")
    finally:
        connection.close()
    if response.status != status:
        raise RuntimeError(f"{method} {path}: expected {status}, received {response.status}")
    print(f"{method:<5} {path:<36} {response.status}")
    return payload


def login(credentials: dict) -> str:
    return request("POST", "/auth/login", 200, credentials)["access_token"]


def test_account(role: str) -> dict:
    return {"email": f"scenario-{role}-{token_hex(4)}@example.com", "password": token_urlsafe(24)}


def main() -> None:
    credentials = json.loads((ROOT / ".demo_credentials.json").read_text(encoding="utf-8"))
    admin = login(credentials["admin"])
    passenger_data = test_account("passenger")
    driver_data = test_account("driver")
    request("POST", "/auth/register", 201, {"name": "Пассажир", **passenger_data})
    request("POST", "/admin/drivers", 201, {"name": "Водитель", **driver_data}, admin)
    passenger = login(passenger_data)
    driver = login(driver_data)
    request("GET", "/users/me", 401)
    request("GET", "/users/me", 200, token=passenger)
    tariffs = request("GET", "/tariffs", 200)
    tariff = min(tariffs, key=lambda item: item["id"])
    estimate = {
        "tariff_id": tariff["id"],
        "pickup_address": "Томск, проспект Ленина, 40",
        "destination_address": "Томск, улица Вершинина, 74",
    }
    quote = request("POST", "/rides/estimate", 200, estimate, passenger)
    data = {**estimate, "expected_price": quote["price"]}
    ride = request("POST", "/rides", 201, data, passenger)
    path = f"/rides/{ride['id']}"
    request("PATCH", "/drivers/me/availability", 200, {"is_online": True}, driver)
    request("GET", "/drivers/me/available-rides", 200, token=driver)
    request("POST", f"{path}/accept", 200, token=driver)
    request("POST", f"{path}/start", 200, token=driver)
    complete = request("POST", f"{path}/complete", 200, token=driver)
    review = request("POST", f"{path}/review", 201, {"rating": 5}, passenger)
    request("GET", f"{path}/review", 200, token=driver)
    print(f"Ride {ride['id']}: {complete['status']}; price {quote['price']} RUB; rating {review['rating']}/5")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        raise SystemExit(f"Run-Taxi.bat must be active. {error}") from None
    except RuntimeError as error:
        raise SystemExit(f"Demo failed: {error}") from None
