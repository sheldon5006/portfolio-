"""One-time migration of a SQLite leaderboard backup to an empty PostgreSQL database."""

import argparse
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import database


def migrate(source):
    if not os.environ.get("DATABASE_URL", "").strip():
        raise ValueError("Set DATABASE_URL to the target PostgreSQL database.")

    source_uri = Path(source).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(source_uri, uri=True)) as sqlite:
        rows = sqlite.execute(
            "SELECT id, username, score, last_comment, created_at FROM scores ORDER BY id"
        ).fetchall()

    # SQLite's CURRENT_TIMESTAMP stores UTC without an offset.
    def convert(row):
        date = datetime.fromisoformat(row[4]) if row[4] else None
        if date is not None and date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return (*row[:4], date)

    with database._connection() as (target, param):
        if param != "%s":
            raise ValueError("The target must be PostgreSQL.")
        target.execute("LOCK TABLE scores IN ACCESS EXCLUSIVE MODE")
        if target.execute("SELECT EXISTS (SELECT 1 FROM scores) AS populated").fetchone()["populated"]:
            raise ValueError("Target scores table is not empty. No records were imported.")

        with target.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO scores (id, username, score, last_comment, created_at)
                VALUES (%s, %s, %s, %s, %s)
            """, (convert(row) for row in rows))
        target.execute("""
            SELECT setval(pg_get_serial_sequence('scores', 'id'),
                          COALESCE(MAX(id), 1), COUNT(*) > 0)
            FROM scores
        """)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Path to a backed-up score.db file")
    args = parser.parse_args()
    try:
        count = migrate(args.source)
    except (ValueError, sqlite3.Error, database.DatabaseUnavailable) as error:
        parser.exit(1, f"Migration failed: {error}\n")
    print(f"Imported {count} scores.")


if __name__ == "__main__":
    main()
