from secrets import token_hex, token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from auth import create_user
from database import create_sqlite_engine
from main import create_app
from models import Role
from schemas import RegisterRequest


@pytest.fixture
def api(tmp_path):
    engine = create_sqlite_engine(tmp_path / "test.sqlite")
    with TestClient(create_app(engine, token_hex(32))) as client:
        roles = {
            "admin": Role.ADMIN,
            "passenger": Role.PASSENGER,
            "other_passenger": Role.PASSENGER,
            "driver": Role.DRIVER,
            "second_driver": Role.DRIVER,
        }
        credentials = {}
        with Session(engine, expire_on_commit=False) as db:
            for label, role in roles.items():
                email = f"{label.replace('_', '-')}@example.com"
                password = token_urlsafe(24)
                create_user(db, RegisterRequest(name=label, email=email, password=password), role)
                credentials[label] = {"email": email, "password": password}

        def headers(label):
            response = client.post("/auth/login", json=credentials[label])
            assert response.status_code == 200
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        yield client, headers, credentials
