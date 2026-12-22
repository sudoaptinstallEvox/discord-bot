## By j6hf - premium_store.py
## Pas de betises avec mon bot

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
from pathlib import Path

from core.chemins import ROOT

DEFAULT_DB_PATH = ROOT / "save" / "premium.sqlite3"
DB_PATH = DEFAULT_DB_PATH
PREMIUM_DURATION_SECONDS = 30 * 24 * 60 * 60
_LOCK = threading.RLock()
_INITIALISED: set[str] = set()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    key = str(DB_PATH)
    with _LOCK:
        needed = key not in _INITIALISED
    if needed:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS premium_users (
                user_id TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL DEFAULT 0,
                added_by TEXT NOT NULL DEFAULT '',
                added_at INTEGER NOT NULL DEFAULT 0,
                serveurs TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS premium_activite (
                guild_id TEXT NOT NULL,
                jour TEXT NOT NULL,
                genre TEXT NOT NULL,
                user_id TEXT NOT NULL,
                PRIMARY KEY (guild_id, jour, genre, user_id)
            );
            CREATE TABLE IF NOT EXISTS premium_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        conn.commit()
        with _LOCK:
            _INITIALISED.add(key)
    return conn


def ensure_database() -> Path:
    conn = _connect()
    try:
        conn.commit()
    finally:
        conn.close()
    return DB_PATH


def _valid_uid(value) -> str | None:
    text = str(value or "")
    if not text.isascii() or not text.isdecimal():
        return None
    number = int(text)
    if not 0 < number < 2**64:
        return None
    return str(number)


def _expiration(entry) -> float:
    if not isinstance(entry, dict):
        return 0
    for key in ("RemoveTime", "expire_at"):
        value = entry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        if isinstance(value, str) and value.strip():
            try:
                return float(value)
            except ValueError:
                continue
    date = entry.get("date")
    if isinstance(date, (int, float)) and not isinstance(date, bool):
        return float(date) + PREMIUM_DURATION_SECONDS
    return 0


def _merge_legacy(target: dict, data) -> None:
    if not isinstance(data, dict):
        return
    personnes = data.get("personnes")
    if isinstance(personnes, dict):
        for uid, entry in personnes.items():
            if not isinstance(entry, dict):
                continue
            key = _valid_uid(entry.get("Userid") or uid)
            if key is None:
                continue
            current = target["personnes"].setdefault(key, {})
            for name, value in entry.items():
                existing = current.get(name)
                if name == "RemoveTime" or name == "expire_at":
                    try:
                        if float(value or 0) > float(existing or 0):
                            current[name] = value
                    except (TypeError, ValueError):
                        current.setdefault(name, value)
                elif existing in (None, "", {}, []):
                    if value not in (None, "", {}, []):
                        current[name] = value
            current["Userid"] = key
            serveurs = entry.get("serveurs")
            if isinstance(serveurs, dict):
                saved = current.setdefault("serveurs", {})
                if isinstance(saved, dict):
                    for gid, serveur in serveurs.items():
                        saved.setdefault(str(gid), serveur)
    activite = data.get("activite")
    if isinstance(activite, dict):
        for gid, jours in activite.items():
            if not isinstance(jours, dict):
                continue
            saved_guild = target["activite"].setdefault(str(gid), {})
            for jour, genres in jours.items():
                if not isinstance(genres, dict):
                    continue
                saved_day = saved_guild.setdefault(str(jour), {})
                for genre, ids in genres.items():
                    if not isinstance(ids, list):
                        continue
                    saved_ids = saved_day.setdefault(genre, [])
                    for user_id in ids:
                        text = str(user_id)
                        if text not in saved_ids:
                            saved_ids.append(text)


def _read_json_file(path: Path):
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _legacy_from_sources() -> dict:
    merged = {"personnes": {}, "activite": {}}
    from core.chemins import data_path

    sources = [
        ROOT / "db" / "_legacy" / "premium.json",
        data_path("premium_data.json"),
        ROOT / "db" / "premium.json",
    ]
    for path in sources:
        _merge_legacy(merged, _read_json_file(path))
    server_db = ROOT / "save" / "server_store.sqlite3"
    try:
        if not server_db.is_file():
            raise sqlite3.OperationalError("absent")
        conn = sqlite3.connect(str(server_db))
        try:
            rows = conn.execute(
                "SELECT scope, data FROM datasets WHERE filename = 'premium_data.json'"
            ).fetchall()
        finally:
            conn.close()
        for scope, raw in rows:
            try:
                value = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if str(scope) == "__global__":
                _merge_legacy(merged, value)
            elif isinstance(value, dict):
                for section in ("personnes", "activite"):
                    if isinstance(value.get(section), dict):
                        _merge_legacy(merged, {section: value[section]})
    except sqlite3.Error:
        pass
    manager_db = ROOT / "Manager Bot" / "log" / "manager.sqlite3"
    try:
        if not manager_db.is_file():
            raise sqlite3.OperationalError("absent")
        conn = sqlite3.connect(str(manager_db))
        try:
            rows = conn.execute(
                "SELECT user_id, expires_at, added_by, added_at FROM premium_users"
            ).fetchall()
        finally:
            conn.close()
        for user_id, expires_at, added_by, added_at in rows:
            uid = _valid_uid(user_id)
            if uid is None:
                continue
            _merge_legacy(merged, {"personnes": {uid: {
                "Userid": uid,
                "RemoveTime": int(expires_at or 0),
                "AddedBy": str(added_by or ""),
                "serveurs": {},
                "added_at": int(added_at or 0),
            }}})
    except sqlite3.Error:
        pass
    users_dir = ROOT / "save" / "users"
    if users_dir.is_dir():
        for path in sorted(users_dir.glob("*.db")):
            try:
                conn = sqlite3.connect(str(path))
                try:
                    tables = {
                        row[0] for row in conn.execute(
                            "SELECT name FROM sqlite_master WHERE type = 'table'"
                        )
                    }
                    rows = []
                    if "premium" in tables:
                        rows = conn.execute(
                            "SELECT status, expires_at, added_by, added_at FROM premium"
                        ).fetchall()
                        conn.execute("DROP TABLE IF EXISTS premium")
                        conn.commit()
                finally:
                    conn.close()
            except sqlite3.Error:
                continue
            for status, expires_at, added_by, added_at in rows:
                if not status:
                    continue
                uid = _valid_uid(path.stem)
                if uid is None:
                    continue
                _merge_legacy(merged, {"personnes": {uid: {
                    "Userid": uid,
                    "RemoveTime": int(expires_at or 0),
                    "AddedBy": str(added_by or ""),
                    "serveurs": {},
                    "added_at": int(added_at or 0),
                }}})
    return merged


def migrate_legacy() -> bool:
    if Path(DB_PATH).resolve() != Path(DEFAULT_DB_PATH).resolve():
        return False
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT value FROM premium_meta WHERE key = 'legacy_migrated'"
        ).fetchone()
        if row is not None:
            return False
    finally:
        conn.close()
    current = _load_all_rows()
    if current.get("personnes") or current.get("activite"):
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO premium_meta (key, value) VALUES ('legacy_migrated', '1')"
            )
            conn.commit()
        finally:
            conn.close()
        return False
    merged = _legacy_from_sources()
    save_all(merged)
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO premium_meta (key, value) VALUES ('legacy_migrated', '1')"
        )
        conn.commit()
    finally:
        conn.close()
    server_db = ROOT / "save" / "server_store.sqlite3"
    if server_db.is_file():
        try:
            conn = sqlite3.connect(str(server_db))
            try:
                conn.execute("DELETE FROM datasets WHERE filename = 'premium_data.json'")
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error:
            pass
    return True


def _maybe_migrate() -> None:
    if Path(DB_PATH).resolve() != Path(DEFAULT_DB_PATH).resolve():
        return
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT value FROM premium_meta WHERE key = 'legacy_migrated'"
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        migrate_legacy()


def _load_all_rows() -> dict:
    with _LOCK:
        conn = _connect()
        try:
            users = conn.execute(
                "SELECT user_id, expires_at, added_by, added_at, serveurs "
                "FROM premium_users ORDER BY user_id"
            ).fetchall()
            activite_rows = conn.execute(
                "SELECT guild_id, jour, genre, user_id FROM premium_activite "
                "ORDER BY guild_id, jour, genre, user_id"
            ).fetchall()
        finally:
            conn.close()
    personnes = {}
    for row in users:
        try:
            serveurs = json.loads(row["serveurs"] or "{}")
        except (TypeError, ValueError):
            serveurs = {}
        if not isinstance(serveurs, dict):
            serveurs = {}
        personnes[row["user_id"]] = {
            "Userid": row["user_id"],
            "RemoveTime": int(row["expires_at"] or 0),
            "AddedBy": str(row["added_by"] or ""),
            "serveurs": serveurs,
            "added_at": int(row["added_at"] or 0),
        }
    activite = {}
    for row in activite_rows:
        jour = activite.setdefault(row["guild_id"], {}).setdefault(row["jour"], {})
        jour.setdefault(row["genre"], []).append(row["user_id"])
    result = {
        "personnes": personnes,
        "activite": activite,
        "_schema_version": 2,
    }
    from core.fichiers_serveur import _reconstruire_serveurs_premium

    _reconstruire_serveurs_premium(result)
    return result


def load_all() -> dict:
    _maybe_migrate()
    return _load_all_rows()


def save_all(data) -> bool:
    if not isinstance(data, dict):
        return False
    personnes = data.get("personnes")
    if not isinstance(personnes, dict):
        personnes = {}
    if not personnes and isinstance(data.get("serveurs"), dict):
        personnes = {}
        for gid, info in data["serveurs"].items():
            if not isinstance(info, dict):
                continue
            uid = _valid_uid(info.get("personne_id") or info.get("par"))
            if uid is None:
                continue
            entry = personnes.setdefault(uid, {"Userid": uid, "serveurs": {}})
            entry["serveurs"][str(gid)] = {
                "actif": bool(info.get("actif", True)),
                "date": int(info.get("date") or 0),
            }
    activite = data.get("activite")
    if not isinstance(activite, dict):
        activite = {}
    now = int(time.time())
    user_rows = []
    for key, entry in personnes.items():
        if not isinstance(entry, dict):
            continue
        uid = _valid_uid(entry.get("Userid") or key)
        if uid is None:
            continue
        serveurs = entry.get("serveurs")
        if not isinstance(serveurs, dict):
            serveurs = {}
        added_at = entry.get("added_at")
        if not isinstance(added_at, (int, float)) or isinstance(added_at, bool):
            added_at = now
        user_rows.append((
            uid,
            int(_expiration(entry)),
            str(entry.get("AddedBy", entry.get("par", "")) or ""),
            int(added_at),
            json.dumps(serveurs, ensure_ascii=False, separators=(",", ":")),
        ))
    activity_rows = []
    for gid, jours in activite.items():
        if not isinstance(jours, dict):
            continue
        for jour, genres in jours.items():
            if not isinstance(genres, dict):
                continue
            for genre, ids in genres.items():
                if not isinstance(ids, list):
                    continue
                for user_id in ids:
                    uid = _valid_uid(user_id)
                    if uid is not None:
                        activity_rows.append((str(gid), str(jour), str(genre), uid))
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM premium_users")
            conn.executemany(
                "INSERT OR REPLACE INTO premium_users "
                "(user_id, expires_at, added_by, added_at, serveurs) "
                "VALUES (?, ?, ?, ?, ?)",
                user_rows,
            )
            conn.execute("DELETE FROM premium_activite")
            conn.executemany(
                "INSERT OR IGNORE INTO premium_activite "
                "(guild_id, jour, genre, user_id) VALUES (?, ?, ?, ?)",
                activity_rows,
            )
            conn.execute(
                "INSERT OR REPLACE INTO premium_meta (key, value) VALUES ('schema_version', '2')"
            )
            conn.commit()
            return True
        except sqlite3.Error:
            conn.rollback()
            return False
        finally:
            conn.close()


def _sync_stockage() -> None:
    module = sys.modules.get("core.stockage")
    if module is None:
        return
    data = getattr(module, "premium_data", None)
    if not isinstance(data, dict):
        return
    fresh = load_all()
    data.clear()
    data.update(fresh)


def get_premium(user_id):
    uid = _valid_uid(user_id)
    if uid is None:
        return None
    now = int(time.time())
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT user_id, expires_at, added_by, added_at FROM premium_users "
                "WHERE user_id = ? AND expires_at > ?",
                (uid, now),
            ).fetchone()
        finally:
            conn.close()
    return dict(row) if row else None


def add_premium(user_id, expires_at, added_by):
    uid = _valid_uid(user_id)
    author = _valid_uid(added_by)
    if uid is None:
        raise ValueError("Identifiant Premium invalide.")
    now = int(time.time())
    with _LOCK:
        conn = _connect()
        try:
            existing = conn.execute(
                "SELECT serveurs FROM premium_users WHERE user_id = ?", (uid,)
            ).fetchone()
            serveurs = existing["serveurs"] if existing else "{}"
            conn.execute(
                "INSERT INTO premium_users (user_id, expires_at, added_by, added_at, serveurs) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET "
                "expires_at = excluded.expires_at, added_by = excluded.added_by, "
                "added_at = excluded.added_at",
                (uid, int(expires_at), str(author or ""), now, serveurs),
            )
            conn.commit()
        finally:
            conn.close()
    _sync_stockage()
    return True


def extend_premium(user_id, days, added_by):
    days = int(days)
    if not 1 <= days <= 365:
        raise ValueError("La durée doit être comprise entre 1 et 365 jours.")
    uid = _valid_uid(user_id)
    if uid is None:
        raise ValueError("Identifiant Premium invalide.")
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT expires_at FROM premium_users WHERE user_id = ?", (uid,)
            ).fetchone()
        finally:
            conn.close()
    base = max(int(time.time()), int(row["expires_at"]) if row else 0)
    expires_at = base + days * 24 * 60 * 60
    add_premium(uid, expires_at, added_by)
    return expires_at


def remove_premium(user_id):
    uid = _valid_uid(user_id)
    if uid is None:
        return False
    with _LOCK:
        conn = _connect()
        try:
            cursor = conn.execute(
                "DELETE FROM premium_users WHERE user_id = ?", (uid,)
            )
            conn.commit()
        finally:
            conn.close()
    if cursor.rowcount > 0:
        _sync_stockage()
        return True
    return False


def list_premium():
    now = int(time.time())
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT user_id, expires_at, added_by, added_at FROM premium_users "
                "WHERE expires_at > ? ORDER BY expires_at ASC",
                (now,),
            ).fetchall()
        finally:
            conn.close()
    return [dict(row) for row in rows]


def expire_premium(conserver=()):
    now = int(time.time())
    gardes = {str(user_id) for user_id in conserver}
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT user_id FROM premium_users WHERE expires_at <= ?", (now,)
            ).fetchall()
            expired = [str(row["user_id"]) for row in rows if str(row["user_id"]) not in gardes]
            conn.executemany(
                "DELETE FROM premium_users WHERE user_id = ?", [(uid,) for uid in expired]
            )
            conn.commit()
        finally:
            conn.close()
    if expired:
        _sync_stockage()
    return expired
