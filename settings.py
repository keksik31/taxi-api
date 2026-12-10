import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)


def signing_secret() -> str:
    secret = os.environ.get("TAXI_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("Run local_setup.py to configure TAXI_JWT_SECRET.")
    return secret
