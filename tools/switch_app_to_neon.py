from pathlib import Path

path = Path("gateway/app.py")
source = path.read_text()

source = source.replace(
    "import sqlite3\n", ""
)
source = source.replace(
    'DB_PATH = ROOT / "database" / "brdfi.sqlite3"\n', ""
)
source = source.replace(
    "from database.db import initialize",
    "from database.db import initialize, connect_neon"
)

old = '''def connect_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db'''

new = '''def connect_db():
    return connect_neon()'''

if old not in source:
    raise SystemExit("Could not find original SQLite connection function. No app changes saved.")

source = source.replace(old, new)

if source.count("cursor.lastrowid") != 2:
    raise SystemExit("Unexpected lastrowid count. No app changes saved.")

source = source.replace(
    "VALUES (?, ?, ?, ?)",
    "VALUES (%s, %s, %s, %s) RETURNING id",
    1
)

source = source.replace(
    "VALUES (?, ?, 'BTC', ?)",
    "VALUES (%s, %s, 'BTC', %s) RETURNING id",
    1
)

source = source.replace("cursor.lastrowid", 'cursor.fetchone()["id"]')

# Convert SQL placeholders, preserving the recipient URL query string.
source = source.replace("?", "%s")
source = source.replace('"%st="', '"?t="')

if "sqlite3" in source or "lastrowid" in source:
    raise SystemExit("SQLite references remain. No app changes saved.")

path.write_text(source)
print("BRDFI application switched to Neon.")
