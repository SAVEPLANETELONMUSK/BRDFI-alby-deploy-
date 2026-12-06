import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env.local")

def connect_neon():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is missing from .env.local")

    return psycopg.connect(
        url,
        connect_timeout=20,
        row_factory=dict_row
    )

def initialize():
    required = {
        "platform_integrations",
        "donation_requests",
        "request_events",
        "payment_attempts"
    }

    with connect_neon() as db:
        rows = db.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
        """).fetchall()

        existing = {row["table_name"] for row in rows}
        missing = required - existing

        if missing:
            raise RuntimeError(
                "Missing Neon tables: " + ", ".join(sorted(missing))
            )

    print("BRDFI Neon database ready.")
