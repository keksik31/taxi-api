import argparse
import json
import os
from secrets import token_hex, token_urlsafe

from dotenv import dotenv_values, set_key
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import create_user
from database import engine, initialize_schema
from models import Role, Tariff, User
from schemas import RegisterRequest
from security import password_hasher
from settings import ENV_FILE, ROOT, signing_secret

DEMO_FILE = ROOT / ".demo_credentials.json"
DEMO_NAMES = {
    Role.ADMIN: "Демо администратор",
    Role.PASSENGER: "Демо пассажир",
    Role.DRIVER: "Демо водитель",
}


def initialize_secret() -> None:
    secret = os.environ.get("TAXI_JWT_SECRET") or dotenv_values(ENV_FILE).get("TAXI_JWT_SECRET")
    if not secret:
        secret = token_hex(32)
        set_key(str(ENV_FILE), "TAXI_JWT_SECRET", secret, quote_mode="never")
    os.environ["TAXI_JWT_SECRET"] = secret
    signing_secret()


def demo_credentials() -> dict:
    suffix = token_hex(4)
    generated = {
        role.value: {
            "email": f"demo-{role.value}-{suffix}@example.com",
            "password": token_urlsafe(24),
        }
        for role in DEMO_NAMES
    }
    try:
        with DEMO_FILE.open("x", encoding="utf-8") as file:
            json.dump(generated, file, ensure_ascii=False, indent=2)
    except FileExistsError:
        return json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    return generated


def prepare_demo() -> None:
    initialize_schema(engine)
    credentials = demo_credentials()
    with Session(engine, expire_on_commit=False) as db:
        for role, name in DEMO_NAMES.items():
            data = RegisterRequest(name=name, **credentials[role.value])
            user = db.scalar(select(User).where(User.email == data.email))
            if user is None:
                create_user(db, data, role)
            elif user.role != role or not password_hasher.verify(
                data.password.get_secret_value(), user.password_hash
            ):
                raise RuntimeError(f"Existing account conflicts with demo credentials: {data.email}.")

        active_tariff = db.scalar(select(Tariff.id).where(Tariff.is_active.is_(True)).limit(1))
        if active_tariff is None:
            economy = db.scalar(select(Tariff.id).where(Tariff.name == "Эконом"))
            name = "Эконом" if economy is None else f"Эконом (демо {token_hex(3)})"
            db.add(Tariff(name=name, base_price=150, price_per_km=25))
            db.commit()
    print("Demo accounts: .demo_credentials.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize the local Taxi API configuration.")
    parser.add_argument("--demo", action="store_true", help="Create local demonstration accounts.")
    args = parser.parse_args()
    initialize_secret()
    if args.demo:
        prepare_demo()
    print("Local configuration is ready.")


if __name__ == "__main__":
    main()
