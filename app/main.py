import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .db import Base, Session, engine, migrate
from .journal.migrate import migrate_journal
from .mail import get_mail_sender, log_mail_config
from .reminders import reminder_loop
from .routers import api, auth, finder, journal, pages, reminders, subscription


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버가 시작될 때 한 번만 테이블 생성 (import 시점에 DB를 건드리지 않음)
    Base.metadata.create_all(engine)
    migrate()
    migrate_journal(engine)   # 예전 구독별 일지 → 구독과 분리된 일지 테이블로 옮기기
    log_mail_config()   # 시작할 때 메일 모드(콘솔/SMTP)를 로그에 표시
    # 해지 알림 스케줄러: REMINDER_SCHEDULER=off 로 끌 수 있음
    task = None
    if os.getenv("REMINDER_SCHEDULER", "on").lower() != "off":
        task = asyncio.create_task(reminder_loop(Session, get_mail_sender))
    yield
    if task:
        task.cancel()


app = FastAPI(title="구독 매니저", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "dev-secret"),
                   same_site="lax", max_age=60 * 60 * 24 * 7)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(journal.router)
app.include_router(subscription.router)
app.include_router(api.router)
app.include_router(finder.router)
app.include_router(reminders.router)
