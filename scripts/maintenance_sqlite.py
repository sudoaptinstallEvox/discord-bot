## By j6hf - maintenance_sqlite.py
## Pas de betises avec mon bot

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _checkpoint(path: Path) -> tuple[Path, str]:
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.commit()
        return path, "ok"
    except sqlite3.Error as exc:
        return path, str(exc)
    finally:
        conn.close()


def main() -> int:
    cibles = [
        ROOT / "save" / "server_store.sqlite3",
        ROOT / "save" / "premium.sqlite3",
    ]
    users_dir = ROOT / "save" / "users"
    if users_dir.is_dir():
        cibles.extend(sorted(users_dir.glob("*.db")))
    erreurs = 0
    for path in cibles:
        if not path.is_file():
            continue
        cible, statut = _checkpoint(path)
        print(f"{cible}: {statut}")
        if statut != "ok":
            erreurs += 1
    return 1 if erreurs else 0


if __name__ == "__main__":
    raise SystemExit(main())
