import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .db import Base, engine, migrate
from .routers import auth, pages, subscription


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버가 시작될 때 한 번만 테이블 생성 (import 시점에 DB를 건드리지 않음)
    Base.metadata.create_all(engine)
    migrate()
    yield


app = FastAPI(title="구독 매니저", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "dev-secret"),
                   same_site="lax", max_age=60 * 60 * 24 * 7)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(subscription.router)
