"""Shared parts of the import from the old JSON data file.

Each service imports its own data into its own database, with its own command
(apartments_service/migrate.py and bookings_service/migrate.py); neither
touches the other service's database. IDs are kept, so bookings still point at
the right apartments, and new IDs continue where the JSON file left off.
"""
from __future__ import annotations

import argparse
import json
import os
import sys


class MigrationError(Exception):
    pass


def read_state(json_path: str) -> dict:
    with open(json_path, encoding="utf-8") as f:
        return json.load(f)


def set_next_id(conn, table: str, next_id: int) -> None:
    # sqlite_sequence holds the last ID handed out by AUTOINCREMENT.
    if conn.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = ?", (next_id - 1, table)).rowcount == 0:
        conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, next_id - 1))


def run(argv, migrate, prog: str, what: str, db_default: str) -> int:
    """The command line of one service's import; migrate(json_path, db) returns how many rows it copied."""
    p = argparse.ArgumentParser(prog=prog, description=f"Copy the {what} in a JSON data file into {db_default}.")
    p.add_argument("json_file")
    p.add_argument("--db", default=os.environ.get(f"{what.upper()}_DB", db_default))
    args = p.parse_args(argv)
    try:
        count = migrate(args.json_file, args.db)
    except (OSError, ValueError, KeyError, MigrationError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Migrated {count} {what} to {args.db}")
    return 0
