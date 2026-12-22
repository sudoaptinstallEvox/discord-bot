## By j6hf - manager_store.py
## Pas de betises avec mon bot

import json
import sqlite3
import time
from contextlib import contextmanager

from core.chemins import ROOT

DATABASE = ROOT / "Manager Bot" / "log" / "manager.sqlite3"
PREMIUM_DURATION_SECONDS = 30 * 24 * 60 * 60


@contextmanager
def _database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 15000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS blacklist_users ("
            "user_id TEXT PRIMARY KEY, reason TEXT NOT NULL, "
            "added_by TEXT NOT NULL, created_at INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS manager_actions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, "
            "payload TEXT NOT NULL, requested_by TEXT NOT NULL, "
            "requested_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', "
            "result TEXT)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS manager_updates ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, details TEXT NOT NULL, "
            "created_by TEXT NOT NULL, created_at INTEGER NOT NULL, "
            "devlog_message_id TEXT)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS manager_state ("
            "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _valid_id(value):
    text = str(value or "")
    if len(text) > 22 or not text.isascii() or not text.isdecimal():
        return None
    number = int(text)
    return str(number) if 0 < number < 2**64 else None


def _legacy_expiry(entry):
    if not isinstance(entry, dict):
        return 0
    for key in ("RemoveTime", "expire_at"):
        value = entry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return int(value)
        if isinstance(value, str) and value.strip():
            try:
                return int(float(value))
            except ValueError:
                pass
    date = entry.get("date")
    if isinstance(date, (int, float)) and not isinstance(date, bool):
        return int(date) + PREMIUM_DURATION_SECONDS
    return 0


def migrate_legacy_premium(personnes):
    if not isinstance(personnes, dict):
        return 0
    from core import premium_store

    migrated = 0
    now = int(time.time())
    default_expiry = now + 365 * 24 * 60 * 60
    for key, entry in personnes.items():
        if not isinstance(entry, dict):
            continue
        user_id = _valid_id(entry.get("Userid") or key)
        if user_id is None:
            continue
        expires_at = _legacy_expiry(entry)
        if expires_at <= now:
            if expires_at == 0 and premium_store.get_premium(user_id) is None:
                expires_at = default_expiry
            else:
                continue
        added_by = _valid_id(entry.get("AddedBy", entry.get("par", user_id))) or user_id
        premium_store.add_premium(user_id, expires_at, added_by)
        migrated += 1
    return migrated


def get_premium(user_id):
    from core import premium_store

    return premium_store.get_premium(_valid_id(user_id))


def add_premium(user_id, expires_at, added_by):
    from core import premium_store

    return premium_store.add_premium(user_id, expires_at, added_by)


def extend_premium(user_id, days, added_by):
    from core import premium_store

    return premium_store.extend_premium(user_id, days, added_by)


def remove_premium(user_id):
    from core import premium_store

    return premium_store.remove_premium(user_id)


def list_premium():
    from core import premium_store

    return premium_store.list_premium()


def expire_premium(conserver=()):
    from core import premium_store

    return premium_store.expire_premium(conserver)


def migrate_legacy_blacklist(entries):
    if not isinstance(entries, dict):
        return 0
    migrated = 0
    now = int(time.time())
    with _database() as connection:
        for key, entry in entries.items():
            user_id = _valid_id(key)
            if user_id is None:
                continue
            entry = entry if isinstance(entry, dict) else {}
            reason = str(entry.get("raison") or "Blacklist MonBot")[:500]
            added_by = _valid_id(entry.get("owner_id")) or "0"
            created_at = entry.get("date")
            if not isinstance(created_at, (int, float)) or isinstance(created_at, bool):
                created_at = now
            cursor = connection.execute(
                "INSERT OR IGNORE INTO blacklist_users "
                "(user_id, reason, added_by, created_at) VALUES (?, ?, ?, ?)",
                (user_id, reason, added_by, int(created_at)),
            )
            migrated += cursor.rowcount
    return migrated


def get_blacklist(user_id):
    user_id = _valid_id(user_id)
    if user_id is None:
        return None
    with _database() as connection:
        row = connection.execute(
            "SELECT user_id, reason, added_by, created_at FROM blacklist_users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def add_blacklist(user_id, reason, added_by):
    user_id = _valid_id(user_id)
    added_by = _valid_id(added_by)
    if user_id is None or added_by is None:
        raise ValueError("Identifiant de blacklist invalide.")
    reason = " ".join(str(reason or "Blacklist MonBot").split())[:500]
    with _database() as connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO blacklist_users "
            "(user_id, reason, added_by, created_at) VALUES (?, ?, ?, ?)",
            (user_id, reason, added_by, int(time.time())),
        )
    return cursor.rowcount > 0


def remove_blacklist(user_id):
    user_id = _valid_id(user_id)
    if user_id is None:
        return False
    with _database() as connection:
        cursor = connection.execute("DELETE FROM blacklist_users WHERE user_id = ?", (user_id,))
    return cursor.rowcount > 0


def list_blacklist():
    with _database() as connection:
        rows = connection.execute(
            "SELECT user_id, reason, added_by, created_at FROM blacklist_users "
            "ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def queue_manager_action(action, payload, requested_by):
    with _database() as connection:
        cursor = connection.execute(
            "INSERT INTO manager_actions (action, payload, requested_by, requested_at) "
            "VALUES (?, ?, ?, ?)",
            (str(action)[:50], json.dumps(payload, ensure_ascii=False),
             str(requested_by), int(time.time())),
        )
        return cursor.lastrowid


def claim_manager_actions(limit=5):
    now = int(time.time())
    with _database() as connection:
        connection.execute(
            "UPDATE manager_actions SET status = 'pending' "
            "WHERE status = 'processing' AND requested_at < ?",
            (now - 300,),
        )
        rows = connection.execute(
            "SELECT id, action, payload, requested_by, requested_at "
            "FROM manager_actions WHERE status = 'pending' ORDER BY id LIMIT ?",
            (max(1, min(int(limit), 20)),),
        ).fetchall()
        for row in rows:
            connection.execute(
                "UPDATE manager_actions SET status = 'processing' WHERE id = ?",
                (row["id"],),
            )
    actions = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item["payload"])
        except (TypeError, json.JSONDecodeError):
            item["payload"] = {}
        actions.append(item)
    return actions


def finish_manager_action(action_id, status, result):
    with _database() as connection:
        connection.execute(
            "UPDATE manager_actions SET status = ?, result = ? WHERE id = ?",
            (str(status)[:20], str(result)[:2000], int(action_id)),
        )


def get_manager_action(action_id):
    with _database() as connection:
        row = connection.execute(
            "SELECT id, action, requested_at, status, result "
            "FROM manager_actions WHERE id = ?",
            (int(action_id),),
        ).fetchone()
    return dict(row) if row else None


def add_update(details, created_by):
    details = str(details or "").strip()[:6000]
    if not details:
        raise ValueError("La note de mise à jour est vide.")
    with _database() as connection:
        cursor = connection.execute(
            "INSERT INTO manager_updates (details, created_by, created_at) "
            "VALUES (?, ?, ?)",
            (details, str(created_by), int(time.time())),
        )
        row = connection.execute(
            "SELECT id, details, created_by, created_at FROM manager_updates WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)


def set_update_devlog_message(update_id, message_id):
    with _database() as connection:
        connection.execute(
            "UPDATE manager_updates SET devlog_message_id = ? WHERE id = ?",
            (str(message_id), int(update_id)),
        )


def latest_update():
    with _database() as connection:
        row = connection.execute(
            "SELECT id, details, created_by, created_at, devlog_message_id "
            "FROM manager_updates ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def list_updates(limit=10):
    with _database() as connection:
        rows = connection.execute(
            "SELECT id, details, created_by, created_at FROM manager_updates "
            "ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 25)),),
        ).fetchall()
    return [dict(row) for row in rows]


def get_manager_state(key, default=None):
    with _database() as connection:
        row = connection.execute(
            "SELECT value FROM manager_state WHERE key = ?", (str(key),)
        ).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except (TypeError, json.JSONDecodeError):
        return default


def set_manager_state(key, value):
    with _database() as connection:
        connection.execute(
            "INSERT INTO manager_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(key), json.dumps(value, ensure_ascii=False)),
        )
