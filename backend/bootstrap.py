"""Production start-up helpers invoked by entrypoint.sh before uvicorn starts.

Usage (inside the backend container):

    python bootstrap.py pre-migrate    # wait for PostgreSQL, rotate the llm_readonly password
    alembic upgrade head
    python bootstrap.py post-migrate   # re-apply read-only grants, idempotent seed

Everything here is idempotent, so a container restart is always safe.
"""

from __future__ import annotations

import logging
import os
import sys
import time

from psycopg import sql
from sqlalchemy import text

from db import SessionLocal, database_ready, engine, grant_readonly_role
from seed import seed_if_empty

logger = logging.getLogger("bootstrap")

READONLY_ROLE = "llm_readonly"


def readonly_password_statement(password: str) -> str:
    """Build `ALTER ROLE llm_readonly WITH PASSWORD '<pw>'` with psycopg's safe literal quoting.

    `ALTER ROLE` does not accept bind parameters, so the password is rendered with
    `psycopg.sql.Literal`, which applies the same escaping the driver uses for values.
    """
    if not password:
        raise ValueError("password must be non-empty")
    return (
        sql.SQL("ALTER ROLE {} WITH PASSWORD {}")
        .format(sql.Identifier(READONLY_ROLE), sql.Literal(password))
        .as_string()
    )


def set_readonly_password(db_engine, password: str) -> bool:
    """Override the development default password of the read-only role. Returns True when applied."""
    if not password:
        logger.info("LLM_READONLY_PASSWORD not set; leaving %s password unchanged", READONLY_ROLE)
        return False
    with db_engine.begin() as conn:
        conn.execute(text(readonly_password_statement(password)))
    logger.info("Password for role %s updated", READONLY_ROLE)
    return True


def wait_for_db(attempts: int = 60, delay: float = 1.0) -> None:
    for i in range(1, attempts + 1):
        if database_ready():
            logger.info("Database reachable after %d attempt(s)", i)
            return
        time.sleep(delay)
    logger.error("Database not reachable after %d attempts", attempts)
    raise SystemExit(1)


def pre_migrate() -> None:
    wait_for_db()
    set_readonly_password(engine, os.environ.get("LLM_READONLY_PASSWORD", ""))


def post_migrate() -> None:
    grant_readonly_role()
    with SessionLocal() as session:
        seed_if_empty(session)
    logger.info("Read-only grants refreshed and seed verified")


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5.5s [%(name)s] %(message)s")
    commands = {"pre-migrate": pre_migrate, "post-migrate": post_migrate}
    if len(argv) != 2 or argv[1] not in commands:
        print(f"usage: python bootstrap.py {{{'|'.join(commands)}}}", file=sys.stderr)
        return 2
    commands[argv[1]]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
