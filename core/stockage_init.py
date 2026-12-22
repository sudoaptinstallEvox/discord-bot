## By j6hf - stockage_init.py
## Pas de betises avec mon bot

from core.chemins import ROOT


def preparer_save() -> dict:
    save = ROOT / "save"
    folders = (
        save,
        save / "users",
        save / "bot_backups",
        save / "logs",
    )
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    from core import premium_store, server_store

    server_store.ensure_database()
    premium_store.ensure_database()
    try:
        server_store.migrate_from_json(ROOT)
    except Exception:
        pass
    try:
        premium_store.migrate_legacy()
    except Exception:
        pass
    return {
        "save": save,
        "server_store": server_store.DB_PATH,
        "premium_store": premium_store.DB_PATH,
        "users": save / "users",
        "backups": save / "bot_backups",
        "logs": save / "logs",
    }
