import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from .repositories.cache import RedisCache
from .repositories.postgres import Postgres, database_url
from .routes.api import error, router
from .services.persistence import Persistence, PersistenceError


def create_app(persistence: Persistence | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if persistence is not None:
            application.state.persistence = persistence
            yield
            return
        postgres = Postgres(database_url())
        cache = RedisCache(os.environ["REDIS_URL"])
        application.state.persistence = Persistence(postgres, cache)
        try:
            yield
        finally:
            cache.close()
            postgres.close()

    application = FastAPI(title="persistence", lifespan=lifespan)
    application.include_router(router)

    @application.exception_handler(PersistenceError)
    async def persistence_error(request: Request, exc: PersistenceError):
        return error(exc.status, exc.code, str(exc))

    @application.exception_handler(RequestValidationError)
    async def bad_request(request: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in exc.errors()]
        return error(422, "VALIDATION_ERROR", "Request validation failed", {"fields": fields})

    @application.exception_handler(RedisError)
    @application.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, exc: Exception):
        return error(503, "STORAGE_UNAVAILABLE", "Storage request failed")

    return application


app = create_app()
