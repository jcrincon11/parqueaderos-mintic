from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL, IS_SQLITE

_is_sqlite = IS_SQLITE
engine = create_engine(
    DATABASE_URL,
    # Supabase pooler (puerto 6543, modo transacción) no admite sentencias preparadas
    connect_args={"check_same_thread": False} if _is_sqlite else {"prepare_threshold": None},
    pool_pre_ping=True,
    pool_recycle=300,
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columnas añadidas después de la primera versión: create_all no altera tablas existentes,
# así que se agregan aquí de forma idempotente al arrancar.
_ADDED_COLUMNS = (
    ("users", "must_change_password", "BOOLEAN NOT NULL DEFAULT FALSE"),
)


def run_migrations():
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            if not insp.has_table(table):
                continue
            if _is_sqlite:
                if column not in {c["name"] for c in insp.get_columns(table)}:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            else:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {ddl}"))
