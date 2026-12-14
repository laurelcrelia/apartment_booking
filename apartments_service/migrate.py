"""Copy the apartments in the old JSON data file into the apartments database.

    python -m apartments_service.migrate data.json [--db PATH]

Refuses to write into a database that already contains apartments. The
bookings are imported by the booking service: python -m bookings_service.migrate
"""
from __future__ import annotations

import sys

from common.migrate import MigrationError, read_state, run, set_next_id

from .repo import ApartmentRepo, enqueue_snapshot


def migrate(json_path: str, db: str) -> int:
    """Returns the number of apartments copied."""
    state = read_state(json_path)
    repo = ApartmentRepo(db)
    if repo.list():
        raise MigrationError(f"{db} already contains apartments")
    apartments = sorted(state["apartments"].values(), key=lambda a: a["id"])
    with repo.db.transaction(immediate=True) as conn:
        conn.executemany(
            "INSERT INTO apartments (id, name, address, rooms, price) VALUES (?, ?, ?, ?, ?)",
            [(a["id"], a["name"], a["address"], a["rooms"], a["price"]) for a in apartments])
        set_next_id(conn, "apartments", state["next_apartment_id"])
        # Announce the imported apartments, so the booking side's replica learns about them.
        enqueue_snapshot(conn)
    return len(apartments)


def main(argv=None) -> int:
    return run(argv, migrate, "python -m apartments_service.migrate", "apartments", "apartments.db")


if __name__ == "__main__":
    sys.exit(main())
