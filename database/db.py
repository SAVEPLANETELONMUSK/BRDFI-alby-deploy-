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

    print("BRDFI database initialized.")
    print(f"Database: {DB_PATH}")

if __name__ == "__main__":
    initialize()
