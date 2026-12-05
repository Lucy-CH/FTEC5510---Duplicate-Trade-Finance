from __future__ import annotations

import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from config import settings
from models import Base

logger = logging.getLogger(__name__)

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

ReadOnlyEngine = None


def get_readonly_engine():
    global ReadOnlyEngine
    if ReadOnlyEngine is None:
        url = settings.llm_readonly_database_url or settings.database_url
        ReadOnlyEngine = (
            engine if url == settings.database_url else create_engine(url, pool_pre_ping=True, future=True)
        )
    return ReadOnlyEngine


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def grant_readonly_role() -> None:
    """Least-privilege grants for the LLM role. Best-effort: ignored on SQLite dev DBs."""
    if engine.dialect.name != "postgresql":
        return
    statements = [
        "GRANT SELECT ON public.trade_records TO llm_readonly",
        "REVOKE ALL ON public.applications FROM llm_readonly",
        "REVOKE ALL ON public.review_flags FROM llm_readonly",
        "REVOKE ALL ON public.ground_truth_ledger FROM llm_readonly",
        "REVOKE ALL ON public.trade_records FROM PUBLIC",
        "GRANT SELECT ON public.trade_records TO PUBLIC",
    ]
    try:
        with engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))
    except Exception as exc:  # pragma: no cover - depends on deployment privileges
        logger.warning("Could not apply read-only role grants: %s", exc)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    grant_readonly_role()


def database_ready() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
