from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import seed_users
from .config import CORS_ORIGIN_REGEX, CORS_ORIGINS, TEMPLATE_PATH, log
from .db import Base, SessionLocal, engine
from .mailer import smtp_configured
from .routers import admin, auth, portal, users
from .services import seed_macro_areas


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_macro_areas(db)
        seed_users(db, log)
    yield


app = FastAPI(title="Parqueaderos MinTIC", version="1.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_origin_regex=CORS_ORIGIN_REGEX,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(portal.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "template_found": TEMPLATE_PATH.is_file(), "smtp_configured": smtp_configured()}
