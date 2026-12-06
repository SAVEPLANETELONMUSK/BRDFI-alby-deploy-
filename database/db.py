import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "database" / "brdfi.sqlite3"
SCHEMA_PATH = ROOT / "database" / "migrations" / "001_initial.sql"

def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        connection.executescript(schema)

        columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(donation_requests)"
            )
        }

        for column in (
            "decision_token_hash",
            "recipient_token_hash"
        ):
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE donation_requests ADD COLUMN {column} TEXT"
                )

    print("BRDFI database initialized.")

if __name__ == "__main__":
    initialize()
