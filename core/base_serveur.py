## By j6hf - base_serveur.py
## Pas de betises avec mon bot

from __future__ import annotations

import shutil
import time
from pathlib import Path

from core.chemins import ROOT, asset_path

SCHEMA_VERSION = 1


def _is_link(path: Path) -> bool:
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction and junction())


def purge_orphan_ticket_images(configurations) -> int:
    directory = asset_path("tickets")
    assets = directory.parent
    if _is_link(assets) or _is_link(directory):
        raise ValueError("Dossier d'images ticket actif symbolique refusé.")
    if not directory.exists():
        return 0
    if assets.resolve().parent != ROOT.resolve() or assets.resolve().name != "assets":
        raise ValueError("Dossier d'assets actif invalide.")
    resolved_directory = directory.resolve()
    if (resolved_directory.parent != assets.resolve()
            or resolved_directory.name != "tickets"):
        raise ValueError("Dossier d'images ticket actif invalide.")
    if not isinstance(configurations, (dict, list)):
        raise ValueError("Configuration des tickets invalide.")

    references = set()

    def collect(value):
        if isinstance(value, dict):
            image_path = value.get("image_path")
            if isinstance(image_path, str) and image_path:
                path = Path(image_path)
                if not path.is_absolute():
                    path = ROOT / path
                resolved = path.resolve()
                if resolved.parent == resolved_directory:
                    references.add(resolved.name)
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(configurations)
    removed = 0
    for image in directory.iterdir():
        if (_is_link(image) or not image.is_file()
                or image.resolve().parent != resolved_directory
                or image.name in references):
            continue
        try:
            image.unlink()
            removed += 1
        except OSError as exc:
            print(f"⚠️ Suppression image ticket orpheline {image.name} : {exc}")
    return removed


def migrate_legacy_database_layout() -> int:
    return 0


def _ticket_images(guild_id: int) -> list[Path]:
    prefix = f"{int(guild_id)}_"
    directory = asset_path("tickets")
    assets_root = ROOT / "assets"
    if _is_link(assets_root) or _is_link(directory):
        raise ValueError("Dossier d'images ticket actif symbolique refusé.")
    if (assets_root.resolve().parent != ROOT.resolve()
            or directory.resolve().parent != assets_root.resolve()
            or directory.resolve().name != "tickets"):
        raise ValueError("Dossier d'images ticket actif hors du projet.")
    try:
        return [p for p in directory.iterdir()
                if p.is_file() and not _is_link(p) and p.resolve().parent == directory.resolve()
                and p.name.startswith(prefix)]
    except OSError:
        return []


def checkpoint_server_database(guild_id: int):
    from core import stockage as storage
    from core import server_store

    gid = str(int(guild_id))

    for name, source, mapping in storage._DONNEES_PAR_SERVEUR:
        filename = Path(source).name
        value = mapping.get(gid) if isinstance(mapping, dict) else None
        if name == "smartlog":
            items = mapping.get("items", []) if isinstance(mapping, dict) else []
            value = {"items": [item for item in items
                               if isinstance(item, dict) and str(item.get("guild", "")) == gid]}
        empty_value = [] if name in ("tickets_archives", "ping_vocal") else {}
        server_store.save_dataset(filename, {gid: (value if value is not None else empty_value)}, guilds={gid})

    tickets = {
        key: value for key, value in storage.tickets_data.items()
        if isinstance(value, dict) and str(value.get("guild_id", "")) == gid
    }
    server_store.save_dataset("tickets.json", {gid: tickets}, guilds={gid})

    vocal = storage.charger_json("vocal_bot.json")
    salons = vocal.get("salons") if isinstance(vocal, dict) else None
    vocal_record = {"salons": {gid: salons[gid]} if isinstance(salons, dict) and gid in salons else {}}
    server_store.save_dataset("vocal_bot.json", {gid: vocal_record}, guilds={gid})

    try:
        from cogs import niveaux
        niveaux_record = {
            "config": {gid: niveaux.niveaux_config[gid]} if gid in niveaux.niveaux_config else {},
            "xp": {gid: niveaux.niveaux_xp[gid]} if gid in niveaux.niveaux_xp else {},
        }
    except Exception:
        raw_levels = storage.charger_json("niveaux.json")
        niveaux_record = {
            section: ({gid: raw_levels.get(section, {})[gid]}
                      if gid in raw_levels.get(section, {}) else {})
            for section in ("config", "xp")
        }
    server_store.save_dataset("niveaux.json", {gid: niveaux_record}, guilds={gid})

    try:
        from securite import stockage as security_storage
        security_config = security_storage._config.get(gid, {})
        security_state = security_storage._etat.get("serveurs", {}).get(gid, {})
    except Exception:
        raw_config = storage.charger_json("securite.json")
        raw_state = storage.charger_json("securite_state.json")
        security_config = raw_config.get(gid, {}) if isinstance(raw_config, dict) else {}
        security_state = (raw_state.get("serveurs", {}) if isinstance(raw_state, dict) else {}).get(gid, {})
    server_store.save_dataset("securite.json", {gid: {gid: security_config}}, guilds={gid})
    server_store.save_dataset("securite_state.json", {gid: {"serveurs": {gid: security_state}}}, guilds={gid})

    try:
        from core import stockage_sauvegardes as backup_store
        backups = backup_store._data.get("guilds", {}).get(gid, {})
    except Exception:
        backups = {}
    server_store.save_dataset("backups.json", {gid: {"guilds": {gid: backups}}}, guilds={gid})

    manifeste_precedent = server_store.load_guild_dataset("manifest.json", gid)
    bot_removed = bool(manifeste_precedent.get("bot_removed")) if isinstance(manifeste_precedent, dict) else False
    manifeste = {
        "schema_version": SCHEMA_VERSION,
        "guild_id": int(guild_id),
        "captured_at": int(time.time()),
    }
    if bot_removed:
        manifeste["bot_removed"] = True
    server_store.save_dataset("manifest.json", {gid: manifeste}, guilds={gid})

    return server_store.DB_PATH


def restore_server_database(guild_id: int) -> bool:
    from core.fichiers_serveur import marquer_serveur_actif
    marquer_serveur_actif(guild_id)
    gid = str(int(guild_id))
    from core import server_store

    manifest = server_store.load_guild_dataset("manifest.json", gid)
    if not isinstance(manifest, dict) or str(manifest.get("guild_id")) != gid:
        return False

    from core import stockage as storage

    for name, filename, mapping in storage._DONNEES_PAR_SERVEUR:
        basename = Path(filename).name
        value = server_store.load_guild_dataset(basename, gid)
        if value is None:
            continue
        if name == "smartlog":
            current = mapping.setdefault("items", [])
            kept = [item for item in current
                    if not (isinstance(item, dict) and str(item.get("guild", "")) == gid)]
            current[:] = kept + (value.get("items", []) if isinstance(value, dict) else [])
        elif isinstance(mapping, dict):
            mapping[gid] = value

    tickets = server_store.load_guild_dataset("tickets.json", gid)
    if isinstance(tickets, dict):
        for key, value in list(storage.tickets_data.items()):
            if isinstance(value, dict) and str(value.get("guild_id", "")) == gid:
                del storage.tickets_data[key]
        storage.tickets_data.update(tickets)

    vocal = server_store.load_guild_dataset("vocal_bot.json", gid)
    if isinstance(vocal, dict):
        current = storage.charger_json("vocal_bot.json")
        salons = current.setdefault("salons", {})
        if gid in vocal.get("salons", {}):
            salons[gid] = vocal["salons"][gid]
        else:
            salons.pop(gid, None)
        storage.sauvegarder_json("vocal_bot.json", current)

    niveaux = server_store.load_guild_dataset("niveaux.json", gid)
    if isinstance(niveaux, dict):
        try:
            from cogs import niveaux as levels
            for section, target in (("config", levels.niveaux_config), ("xp", levels.niveaux_xp)):
                values = niveaux.get(section, {})
                if gid in values:
                    target[gid] = values[gid]
                else:
                    target.pop(gid, None)
            levels.sauvegarder_niveaux()
        except Exception as exc:
            print(f"⚠️ Restauration des niveaux du serveur {gid} : {exc}")

    security_config = server_store.load_guild_dataset("securite.json", gid)
    security_state = server_store.load_guild_dataset("securite_state.json", gid)
    if isinstance(security_config, dict) and isinstance(security_state, dict):
        try:
            from securite import stockage as security_storage
            if gid in security_config:
                security_storage._config[gid] = security_config[gid]
            else:
                security_storage._config.pop(gid, None)
            security_storage._etat.setdefault("serveurs", {})
            stored = security_state.get("serveurs", {})
            if gid in stored:
                security_storage._etat["serveurs"][gid] = stored[gid]
            else:
                security_storage._etat["serveurs"].pop(gid, None)
            security_storage.mark_config()
            security_storage.mark_etat()
            security_storage.flush_all()
        except Exception as exc:
            print(f"⚠️ Restauration de la sécurité du serveur {gid} : {exc}")

    backups = server_store.load_guild_dataset("backups.json", gid)
    if isinstance(backups, dict):
        try:
            from core import stockage_sauvegardes as backup_store
            guilds = backups.get("guilds", {})
            backup_store._data.setdefault("guilds", {})
            if gid in guilds:
                backup_store._data["guilds"][gid] = guilds[gid]
            else:
                backup_store._data["guilds"].pop(gid, None)
            backup_store._sauvegarder()
        except Exception as exc:
            print(f"⚠️ Restauration des backups du serveur {gid} : {exc}")

    try:
        legacy_source = ROOT / "save" / "_legacy_json_backup" / "databases_v2" / str(int(guild_id))
        if legacy_source.is_dir():
            _restore_ticket_images(legacy_source, guild_id)
    except Exception as exc:
        print(f"⚠️ Restauration des images ticket du serveur {guild_id} : {exc}")

    storage.flush_maintenant()
    return True


def _restore_ticket_images(database, guild_id: int) -> None:
    source_dir = None
    if isinstance(database, Path):
        candidates = [database / "assets" / "tickets", database / "tickets"]
        for candidate in candidates:
            if candidate.is_dir() and not _is_link(candidate):
                source_dir = candidate
                break
    elif isinstance(database, (str, int)):
        candidate = Path(str(database)) / "assets" / "tickets"
        if candidate.is_dir() and not _is_link(candidate):
            source_dir = candidate
    if source_dir is None:
        return
    target = asset_path("tickets")
    target.mkdir(parents=True, exist_ok=True)
    prefix = f"{int(guild_id)}_"
    try:
        for image in source_dir.iterdir():
            if (_is_link(image) or not image.is_file()
                    or image.resolve().parent != source_dir.resolve()
                    or not image.name.startswith(prefix)):
                continue
            destination = target / image.name
            shutil.copy2(image, destination)
    except OSError as exc:
        print(f"⚠️ Restauration image ticket {guild_id} : {exc}")
    return None


def purge_ticket_images(guild_id: int) -> int:
    removed = 0
    directory = asset_path("tickets")
    if _is_link(directory):
        raise ValueError("Dossier d'images ticket actif symbolique refusé.")
    for image in _ticket_images(guild_id):
        try:
            image.unlink()
            removed += 1
        except OSError as exc:
            print(f"⚠️ Suppression image ticket {image.name} : {exc}")
    return removed


def delete_server_database(guild_id: int) -> bool:
    from core import server_store
    try:
        server_store.delete_guild(guild_id)
    except Exception:
        pass
    return True


def restore_or_create_server_database(guild_id: int) -> bool:
    from core.fichiers_serveur import marquer_serveur_actif, mongodb_enabled
    marquer_serveur_actif(guild_id)
    if mongodb_enabled():
        return True
    if restore_server_database(guild_id):
        return True
    checkpoint_server_database(guild_id)
    return False


def checkpoint_existing_server_databases() -> list[int]:
    from core import stockage as storage

    guild_ids: set[str] = set()
    for name, _filename, mapping in storage._DONNEES_PAR_SERVEUR:
        if name != "smartlog" and isinstance(mapping, dict):
            guild_ids.update(key for key in mapping if isinstance(key, str) and key.isdecimal())
    for ticket in storage.tickets_data.values():
        if isinstance(ticket, dict) and str(ticket.get("guild_id", "")).isdecimal():
            guild_ids.add(str(ticket["guild_id"]))

    def collect(mapping):
        if isinstance(mapping, dict):
            guild_ids.update(key for key in mapping if isinstance(key, str) and key.isdecimal())

    for section in ("salons",):
        collect(storage.charger_json("vocal_bot.json").get(section, {}))
    levels = storage.charger_json("niveaux.json")
    for section in ("config", "xp"):
        collect(levels.get(section, {}))
    security_config = storage.charger_json("securite.json")
    collect(security_config)
    security_state = storage.charger_json("securite_state.json")
    collect(security_state.get("serveurs", {}))
    backups = storage.charger_json("backups.json")
    collect(backups.get("guilds", {}))

    completed = []
    for guild_id in sorted(guild_ids, key=int):
        checkpoint_server_database(int(guild_id))
        completed.append(int(guild_id))
    return completed


migrate_legacy_database_layout()