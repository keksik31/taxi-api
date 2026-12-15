import os
from collections.abc import Iterator
from pathlib import Path
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from settings import ROOT

database_path = Path(os.environ.get("TAXI_DATABASE_PATH", ROOT / "taxi.db"))


def create_sqlite_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"timeout": 10},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

    return engine


def initialize_schema(db_engine: Engine) -> None:
    from models import Base, nonblank

    Base.metadata.create_all(db_engine)
    # create_all не меняет существующие таблицы. Триггеры добавляют
    # такую же проверку и в уже созданную SQLite-базу без удаления данных.
    columns = {
        "users": ("name",),
        "tariffs": ("name",),
        "rides": ("pickup_address", "destination_address"),
    }
    with db_engine.begin() as connection:
        for table, fields in columns.items():
            condition = " OR ".join(f"NOT ({nonblank('NEW.' + field)})" for field in fields)
            for operation in ("INSERT", "UPDATE"):
                connection.exec_driver_sql(
                    f"CREATE TRIGGER IF NOT EXISTS nonblank_{table}_{operation.lower()} "
                    f"BEFORE {operation} ON {table} WHEN {condition} "
                    "BEGIN SELECT RAISE(ABORT, 'Text fields must not be blank'); END"
                )


engine = create_sqlite_engine(database_path)


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.db_engine, expire_on_commit=False) as db:
        yield db


DatabaseSession = Annotated[Session, Depends(get_db)]


def commit_unique(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(error.orig, "sqlite_errorcode", None) != SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(status_code=409, detail=detail) from error
