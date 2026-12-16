from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

import admin
import auth
import drivers
import rides
import tariffs
import users
from database import engine, initialize_schema
from login_limit import LoginRateLimiter
from settings import signing_secret


def create_app(db_engine: Engine = engine, jwt_secret: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.jwt_secret = jwt_secret or signing_secret()
        try:
            initialize_schema(db_engine)
            yield
        finally:
            db_engine.dispose()

    app = FastAPI(
        title="Такси API",
        version="1.0.0",
        lifespan=lifespan,
        responses={
            400: {"description": "Некорректный запрос"}
        },
    )



    app.state.db_engine = db_engine
    app.state.login_limiter = LoginRateLimiter()


    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response





    for module in (auth, users, tariffs, rides, drivers, admin):
        app.include_router(module.router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": details})

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
