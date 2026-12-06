"""Apply pending SQL migrations from the migrations/ folder, in filename order.

Each file runs in its own transaction and is recorded in schema_migrations,
so running this again only applies new files. Uses the direct (unpooled)
connection, as recommended for schema changes.

Usage: python migrate.py
"""

import logging
from pathlib import Path

from db import get_connection

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

logger = logging.getLogger(__name__)


def migrate() -> None:
    with get_connection(direct=True) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename   TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.commit()

        applied = {
            row[0] for row in conn.execute("SELECT filename FROM schema_migrations")
        }
        pending = sorted(
            p for p in MIGRATIONS_DIR.glob("*.sql") if p.name not in applied
        )
        if not pending:
            logger.info("No pending migrations.")
            return

        for path in pending:
            logger.info("Applying %s", path.name)
            try:
                with conn.transaction():
                    conn.execute(path.read_text(encoding="utf-8"))
                    conn.execute(
                        "INSERT INTO schema_migrations (filename) VALUES (%s)",
                        (path.name,),
                    )
            except Exception:
                logger.exception("Migration %s failed; it was rolled back", path.name)
                raise
        logger.info("Applied %d migration(s).", len(pending))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    migrate()
