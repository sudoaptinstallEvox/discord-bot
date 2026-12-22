## By j6hf - server_store.py
## Pas de betises avec mon bot

from __future__ import annotations

import json
import sqlite3
import time
import threading
from pathlib import Path

from core.chemins import ROOT


def _valid_guild_id(value) -> bool:
    text = str(value)
    if not text.isascii() or not text.isdecimal():
        return False
    numeric = int(text)
    return 0 < numeric < 2 ** 64 and str(numeric) == text

DB_PATH = ROOT / "save" / "server_store.sqlite3"
_GLOBAL_KEY = "__global__"
_LOCK = threading.RLock()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS datasets ("
        "scope TEXT NOT NULL, filename TEXT NOT NULL, data TEXT NOT NULL, "
        "updated_at REAL NOT NULL, PRIMARY KEY(scope, filename))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS inactive_guilds (guild_id TEXT PRIMARY KEY)"
    )
    conn.commit()
    return conn


def ensure_database() -> Path:
    with _LOCK:
        conn = _connect()
        try:
            conn.commit()
        finally:
            conn.close()
    return DB_PATH


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _loads(raw) -> object:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def load_dataset(filename: str):
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT scope, data FROM datasets WHERE filename = ?", (filename,)
            ).fetchall()
        finally:
            conn.close()
    if not rows:
        return None
    result = {}
    for row in rows:
        value = _loads(row["data"])
        if value is None:
            continue
        if row["scope"] == _GLOBAL_KEY:
            if isinstance(value, dict):
                result.update(value)
        else:
            result[row["scope"]] = value
    return result


def load_guild_dataset(filename: str, guild_id: str):
    scope = str(guild_id)
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT data FROM datasets WHERE scope = ? AND filename = ?",
                (scope, filename),
            ).fetchone()
            return _loads(row["data"]) if row else None
        finally:
            conn.close()


def save_dataset(filename: str, data, guilds=None) -> bool:
    if not isinstance(data, dict):
        return False
    with _LOCK:
        conn = _connect()
        try:
            if guilds is None:
                conn.execute("DELETE FROM datasets WHERE filename = ?", (filename,))
                global_part = {k: v for k, v in data.items() if not _valid_guild_id(k)}
                conn.execute(
                    "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                    (_GLOBAL_KEY, filename, _dumps(global_part), time.time()),
                )
                for gid, value in data.items():
                    if _valid_guild_id(gid):
                        conn.execute(
                            "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                            (str(int(gid)), filename, _dumps(value), time.time()),
                        )
            else:
                global_part = {k: v for k, v in data.items() if not _valid_guild_id(k)}
                if global_part:
                    conn.execute(
                        "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                        (_GLOBAL_KEY, filename, _dumps(global_part), time.time()),
                    )
                for gid in guilds:
                    if not _valid_guild_id(gid):
                        continue
                    ngid = str(int(gid))
                    value = data.get(ngid)
                    if value is None:
                        conn.execute(
                            "DELETE FROM datasets WHERE scope = ? AND filename = ?",
                            (ngid, filename),
                        )
                    else:
                        conn.execute(
                            "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                            (ngid, filename, _dumps(value), time.time()),
                        )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()


def save_datasets(items: dict, guilds=None) -> bool:
    if not isinstance(items, dict):
        return False
    with _LOCK:
        conn = _connect()
        try:
            for filename, data in items.items():
                if not isinstance(filename, str) or not isinstance(data, dict):
                    continue
                if guilds is None:
                    conn.execute("DELETE FROM datasets WHERE filename = ?", (filename,))
                    global_part = {k: v for k, v in data.items() if not _valid_guild_id(k)}
                    conn.execute(
                        "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                        (_GLOBAL_KEY, filename, _dumps(global_part), time.time()),
                    )
                    for gid, value in data.items():
                        if _valid_guild_id(gid):
                            conn.execute(
                                "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                                (str(int(gid)), filename, _dumps(value), time.time()),
                            )
                else:
                    global_part = {k: v for k, v in data.items() if not _valid_guild_id(k)}
                    if global_part:
                        conn.execute(
                            "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                            (_GLOBAL_KEY, filename, _dumps(global_part), time.time()),
                        )
                    for gid in guilds:
                        if not _valid_guild_id(gid):
                            continue
                        ngid = str(int(gid))
                        value = data.get(ngid)
                        if value is None:
                            conn.execute(
                                "DELETE FROM datasets WHERE scope = ? AND filename = ?",
                                (ngid, filename),
                            )
                        else:
                            conn.execute(
                                "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?, ?, ?, ?)",
                                (ngid, filename, _dumps(value), time.time()),
                            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()


def load_all_guilds(filename: str) -> dict:
    result = {}
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT scope, data FROM datasets WHERE filename = ? AND scope != ?",
                (filename, _GLOBAL_KEY),
            ).fetchall()
            for row in rows:
                value = _loads(row["data"])
                if value is not None:
                    result[row["scope"]] = value
        finally:
            conn.close()
    return result


def mark_inactive(guild_id: int) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO inactive_guilds (guild_id) VALUES (?)",
                (str(int(guild_id)),),
            )
            conn.commit()
        finally:
            conn.close()


def mark_active(guild_id: int) -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM inactive_guilds WHERE guild_id = ?", (str(int(guild_id)),))
            conn.commit()
        finally:
            conn.close()


def is_inactive(guild_id: int) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM inactive_guilds WHERE guild_id = ?", (str(int(guild_id)),)
            ).fetchone()
            return row is not None
        finally:
            conn.close()


def list_inactive() -> set[str]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT guild_id FROM inactive_guilds").fetchall()
            return {r["guild_id"] for r in rows}
        finally:
            conn.close()


def delete_guild(guild_id: int) -> None:
    gid = str(int(guild_id))
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM datasets WHERE scope = ?", (gid,))
            conn.execute("DELETE FROM inactive_guilds WHERE guild_id = ?", (gid,))
            conn.commit()
        finally:
            conn.close()


def checkpoint() -> None:
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()


def list_guilds() -> list[str]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT DISTINCT scope FROM datasets WHERE scope != ?", (_GLOBAL_KEY,)
            ).fetchall()
            return [r["scope"] for r in rows]
        finally:
            conn.close()


def migrate_from_json(root) -> int:
    root = Path(root)
    save = root / "save"
    count = 0
    global_dir = save / "global_v2"
    if global_dir.exists():
        for path in global_dir.rglob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            filename = path.name
            if filename == "premium_data.json":
                continue
            if save_dataset(filename, data if isinstance(data, dict) else {filename: data}):
                count += 1
    db_root = save / "databases_v2"
    if db_root.exists():
        for gdir in db_root.iterdir():
            if not gdir.is_dir() or not _valid_guild_id(gdir.name):
                continue
            gid = str(int(gdir.name))
            for path in gdir.rglob("*.json"):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                filename = path.name
                if filename == "premium_data.json":
                    continue
                with _LOCK:
                    conn = _connect()
                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO datasets (scope, filename, data, updated_at) VALUES (?,?,?,?)",
                            (gid, filename, _dumps(data if isinstance(data, dict) else {"value": data}), time.time()),
                        )
                        conn.commit()
                        count += 1
                    except Exception:
                        conn.rollback()
                    finally:
                        conn.close()
    return count
