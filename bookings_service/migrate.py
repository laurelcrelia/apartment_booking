"""Copy the bookings in the old JSON data file into the bookings database.

    python -m bookings_service.migrate data.json [--db PATH]

Refuses to write into a database that already contains bookings. The
apartments are imported by the apartments service: python -m apartments_service.migrate
"""
from __future__ import annotations

import sys

from common.migrate import MigrationError, read_state, run, set_next_id

from .repos import BookingRepo, enqueue_snapshot


def migrate(json_path: str, db: str) -> int:
    """Returns the number of bookings copied."""
    state = read_state(json_path)
    repo = BookingRepo(db)
    with repo.reading() as table:
        if table.list(include_cancelled=True):
            raise MigrationError(f"{db} already contains bookings")
    bookings = sorted(state["bookings"].values(), key=lambda b: b["id"])
    with repo.db.transaction(immediate=True) as conn:
        conn.executemany(
            "INSERT INTO bookings (id, apartment_id, guest, check_in, check_out, status)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(b["id"], b["apartment_id"], b["guest"], b["check_in"], b["check_out"], b["status"])
             for b in bookings])
        set_next_id(conn, "bookings", state["next_booking_id"])
        # Announce the imported bookings, so the apartments service's replica learns about them.
        enqueue_snapshot(conn)
    return len(bookings)


def main(argv=None) -> int:
    return run(argv, migrate, "python -m bookings_service.migrate", "bookings", "bookings.db")


if __name__ == "__main__":
    sys.exit(main())
