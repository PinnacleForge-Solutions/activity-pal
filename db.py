"""Database connection helpers for the Neon Postgres database."""

import logging
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"{name} is not set. Copy .env.example to .env and fill it in "
            "from the Neon Console."
        )
    return value


def get_connection(direct: bool = False) -> psycopg.Connection:
    """Open a connection to Neon.

    Uses the pooled DATABASE_URL by default; pass direct=True to use
    DATABASE_URL_UNPOOLED (for migrations or long-running admin work).
    """
    name = "DATABASE_URL_UNPOOLED" if direct else "DATABASE_URL"
    try:
        return psycopg.connect(_require_env(name))
    except psycopg.Error:
        logger.exception("Could not connect to the database using %s", name)
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with get_connection() as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
        print(f"Connected: {version}")
