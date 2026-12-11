import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import seed_users
from .config import CORS_ORIGIN_REGEX, CORS_ORIGINS, IS_SQLITE, log
from .db import Base, SessionLocal, engine, run_migrations
from .routers import admin, auth, gate, portal, users
from .services import seed_macro_areas


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    run_migrations()
    with SessionLocal() as db:
        seed_macro_areas(db)
        seed_users(db, log)
    yield


# En producción (PostgreSQL) la documentación interactiva de la API se desactiva salvo ENABLE_API_DOCS=1
_docs = IS_SQLITE or os.getenv("ENABLE_API_DOCS", "").strip() == "1"
app = FastAPI(title="Gestión de Parqueaderos", version="1.2.0", lifespan=lifespan,
              docs_url="/docs" if _docs else None, redoc_url=None, openapi_url="/openapi.json" if _docs else None)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_origin_regex=CORS_ORIGIN_REGEX,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(portal.router)
app.include_router(gate.router)


@app.get("/api/health")
def health():
    # Solo el estado: no se exponen rutas, configuración ni versiones de la infraestructura
    return {"status": "ok"}
