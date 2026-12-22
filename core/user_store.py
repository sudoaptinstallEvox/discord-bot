## By j6hf - user_store.py
## Pas de betises avec mon bot

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from contextlib import contextmanager

from core.chemins import ROOT

USERS_DIR = ROOT / "save" / "users"
USERS_DIR.mkdir(parents=True, exist_ok=True)
_INITIALISES: set[str] = set()
_VERROU_INIT = threading.Lock()


def _db_path(user_id: int) -> Path:
    return USERS_DIR / f"{int(user_id)}.db"


def _init_schema(conn: sqlite3.Connection, user_id: int) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS metadata (
            user_id INTEGER PRIMARY KEY,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS server (
            guild_id INTEGER PRIMARY KEY,
            crown INTEGER NOT NULL DEFAULT 0,
            admin INTEGER NOT NULL DEFAULT 0,
            data TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS autres (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )
    now = time.time()
    conn.execute(
        "INSERT OR IGNORE INTO metadata (user_id, created_at, updated_at) VALUES (?, ?, ?)",
        (int(user_id), now, now),
    )
    conn.commit()


@contextmanager
def _connect(user_id: int):
    path = _db_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    cle = str(path)
    nouvelle = not path.exists()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        with _VERROU_INIT:
            a_initialiser = nouvelle or cle not in _INITIALISES
        if a_initialiser:
            _init_schema(conn, user_id)
            with _VERROU_INIT:
                _INITIALISES.add(cle)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def _loads(raw) -> object:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw


def get_metadata(user_id: int) -> dict:
    with _connect(user_id) as conn:
        row = conn.execute("SELECT * FROM metadata WHERE user_id = ?", (int(user_id),)).fetchone()
        return dict(row) if row else {}


def update_metadata(user_id: int) -> None:
    with _connect(user_id) as conn:
        conn.execute("UPDATE metadata SET updated_at = ? WHERE user_id = ?", (time.time(), int(user_id)))


def get_server(user_id: int, guild_id: int) -> dict:
    with _connect(user_id) as conn:
        row = conn.execute("SELECT * FROM server WHERE guild_id = ?", (int(guild_id),)).fetchone()
        if row:
            d = dict(row)
            d["data"] = _loads(d.get("data")) or {}
            d["crown"] = bool(d.get("crown"))
            d["admin"] = bool(d.get("admin"))
            return d
        return {"guild_id": int(guild_id), "crown": False, "admin": False, "data": {}}


def set_server(user_id: int, guild_id: int, crown: bool | None = None, admin: bool | None = None, data: dict | None = None) -> None:
    with _connect(user_id) as conn:
        existing = conn.execute("SELECT crown, admin, data FROM server WHERE guild_id = ?", (int(guild_id),)).fetchone()
        old_crown = False
        old_admin = False
        old_data = {}
        if existing:
            old_crown = bool(existing["crown"])
            old_admin = bool(existing["admin"])
            old_data = _loads(existing["data"]) or {}
            if not isinstance(old_data, dict):
                old_data = {}
        if crown is not None:
            old_crown = bool(crown)
        if admin is not None:
            old_admin = bool(admin)
        if data is not None and isinstance(data, dict):
            old_data.update(data)
        conn.execute(
            "INSERT OR REPLACE INTO server (guild_id, crown, admin, data) VALUES (?, ?, ?, ?)",
            (int(guild_id), int(old_crown), int(old_admin), _dumps(old_data)),
        )
    update_metadata(user_id)


def get_settings(user_id: int) -> dict:
    with _connect(user_id) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: _loads(row["value"]) for row in rows}


def set_setting(user_id: int, key: str, value) -> None:
    with _connect(user_id) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (str(key), _dumps(value)),
        )
    update_metadata(user_id)


def delete_setting(user_id: int, key: str) -> None:
    with _connect(user_id) as conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (str(key),))
    update_metadata(user_id)


def get_autres(user_id: int) -> dict:
    with _connect(user_id) as conn:
        rows = conn.execute("SELECT key, value FROM autres").fetchall()
        return {row["key"]: _loads(row["value"]) for row in rows}


def set_autre(user_id: int, key: str, value) -> None:
    with _connect(user_id) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO autres (key, value) VALUES (?, ?)",
            (str(key), _dumps(value)),
        )
    update_metadata(user_id)


def delete_autre(user_id: int, key: str) -> None:
    with _connect(user_id) as conn:
        conn.execute("DELETE FROM autres WHERE key = ?", (str(key),))
    update_metadata(user_id)


def list_users() -> list[int]:
    if not USERS_DIR.exists():
        return []
    return [int(p.stem) for p in USERS_DIR.glob("*.db") if p.stem.isdigit()]


def user_exists(user_id: int) -> bool:
    return _db_path(user_id).exists()

def delete_user(user_id: int) -> None:
    path = _db_path(user_id)
    for suffixe in ("", "-wal", "-shm", "-journal"):
        cible = path.with_name(path.name + suffixe) if suffixe else path
        try:
            cible.unlink(missing_ok=True)
        except OSError:
            pass
    with _VERROU_INIT:
        _INITIALISES.discard(str(path))
