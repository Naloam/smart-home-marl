"""本地演示数据，不包含用户身份。"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

DB = Path(__file__).resolve().parents[3] / "demo.sqlite3"


def query(sql, args=()):
    with closing(sqlite3.connect(DB)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS events (data TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS prefs (id INTEGER PRIMARY KEY, data TEXT)")
        return con.execute(sql, args).fetchall()


def record(kind, message, source="simulator", room=None):
    data = dict(
        event_id=str(uuid4()),
        timestamp=datetime.now(UTC).isoformat(),
        room_id=room,
        type=kind,
        message=message,
        source=source,
    )
    query("INSERT INTO events VALUES (?)", (json.dumps(data),))


def recent():
    return [
        json.loads(row[0]) for row in query("SELECT data FROM events ORDER BY rowid DESC LIMIT 100")
    ]


def prefs(value=None):
    if value is not None:
        query("INSERT OR REPLACE INTO prefs VALUES (1,?)", (json.dumps(value),))
    rows = query("SELECT data FROM prefs")
    return (
        json.loads(rows[0][0]) if rows else {"living_room": 330, "bedroom": 300, "enabled": False}
    )
