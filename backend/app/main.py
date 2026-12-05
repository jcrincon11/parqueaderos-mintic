from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import CORS_ORIGIN_REGEX, CORS_ORIGINS, TEMPLATE_PATH
from .db import Base, SessionLocal, engine
from .routers import admin, portal
from .services import seed_macro_areas


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_macro_areas(db)
    yield


app = FastAPI(title="Parqueaderos MinTIC", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_origin_regex=CORS_ORIGIN_REGEX,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(admin.router)
app.include_router(portal.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "template_found": TEMPLATE_PATH.is_file()}
