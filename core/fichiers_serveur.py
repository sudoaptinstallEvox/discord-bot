## By j6hf - fichiers_serveur.py
## Pas de betises avec mon bot

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
from urllib.parse import unquote, urlsplit
from pathlib import Path

from core.chemins import DATA_FILES, ROOT

DATABASES_ROOT = ROOT / "save" / "databases_v2"
GLOBAL_ROOT = ROOT / "save" / "global_v2"
logger = logging.getLogger("mybot.persistence")
_SERVEURS_INACTIFS = None
_MONGO_CLIENT = None
_MONGO_DATABASE = None
_MONGO_COLLECTION = None
_MONGO_STATUS_COLLECTION = None
_MONGO_CACHE = None
_MONGO_INACTIFS = None
_MONGO_LOCK = threading.RLock()
_WRITE_LOCK = threading.RLock()
_GLOBAL_FILES = {
    "owner_data.json",
    "stats_globales.json",
    "avis_cooldowns.json",
}
_MONGODB_LOCAL_FILES = {"premium_data.json"}
_PREMIUM_SCHEMA_VERSION = 2
_MAX_JSON_BYTES = 256 * 1024 * 1024
_DATABASE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,63}$")


def mongodb_enabled() -> bool:
    return bool(os.environ.get("MONGODB_URI", "").strip())


def mongodb_collection(name: str):
    if name != "open_ticket_snapshots_v2":
        raise ValueError("Collection MongoDB non autorisée.")
    _ensure_mongodb()
    return _MONGO_DATABASE[name]


def close_mongodb() -> None:
    global _MONGO_CLIENT, _MONGO_DATABASE, _MONGO_COLLECTION
    global _MONGO_STATUS_COLLECTION, _MONGO_CACHE, _MONGO_INACTIFS
    with _MONGO_LOCK:
        if _MONGO_CLIENT is not None:
            _MONGO_CLIENT.close()
        _MONGO_CLIENT = None
        _MONGO_DATABASE = None
        _MONGO_COLLECTION = None
        _MONGO_STATUS_COLLECTION = None
        _MONGO_CACHE = None
        _MONGO_INACTIFS = None


def _ensure_mongodb() -> None:
    global _MONGO_CLIENT, _MONGO_DATABASE, _MONGO_COLLECTION
    global _MONGO_STATUS_COLLECTION, _MONGO_CACHE, _MONGO_INACTIFS
    if _MONGO_CACHE is not None:
        return
    with _MONGO_LOCK:
        if _MONGO_CACHE is not None:
            return
        uri = os.environ.get("MONGODB_URI", "").strip()
        if not uri:
            raise RuntimeError("MONGODB_URI est requis pour accéder aux données serveur MongoDB.")
        try:
            from pymongo import MongoClient
        except ImportError:
            raise RuntimeError("Le pilote MongoDB manque; installe les dépendances du bot.") from None

        database_name = os.environ.get("MONGODB_DATABASE", "").strip()
        if not database_name:
            database_name = unquote(urlsplit(uri).path.lstrip("/").split("/", 1)[0]) or "monbot_bot"
        if not _DATABASE_NAME_RE.fullmatch(database_name):
            raise ValueError("MONGODB_DATABASE doit contenir 1 à 63 lettres, chiffres, '_' ou '-'.")

        client = None
        try:
            client = MongoClient(
                uri,
                appname="MonBot",
                connectTimeoutMS=8000,
                serverSelectionTimeoutMS=8000,
            )
            client.admin.command("ping")
            database = client[database_name]
            collection = database["server_datasets_v2"]
            status_collection = database["server_status_v2"]
            cache: dict[str, dict[str, object]] = {}
            for record in collection.find({}, {"filename": 1, "guild_id": 1, "data": 1}):
                filename = record.get("filename")
                guild_id = record.get("guild_id")
                if (not isinstance(filename, str) or filename not in DATA_FILES
                        or filename in _GLOBAL_FILES or filename in _MONGODB_LOCAL_FILES
                        or not _valid_guild_id(guild_id)):
                    continue
                cache.setdefault(filename, {})[str(int(guild_id))] = record.get("data")
            inactive = {
                str(record["_id"])
                for record in status_collection.find({"bot_removed": True}, {"_id": 1})
                if _valid_guild_id(record.get("_id"))
            }
        except Exception as exc:
            if client is not None:
                client.close()
            error_details = ""
            server_details = getattr(exc, "details", None)
            if not isinstance(server_details, dict):
                server_details = {}
            error_code = getattr(exc, "code", None) or server_details.get("code")
            error_name = (getattr(exc, "code_name", None)
                          or server_details.get("codeName"))
            if isinstance(error_code, int):
                error_details += f", code={error_code}"
            if (isinstance(error_name, str)
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", error_name)):
                error_details += f", name={error_name}"
            error_message = server_details.get("errmsg")
            if isinstance(error_message, str):
                error_message = " ".join(error_message.split())[:200]
                if error_message:
                    error_details += f", message={error_message}"
            logger.error(
                "MongoDB initialization failed (%s%s).",
                type(exc).__name__,
                error_details,
            )
            raise RuntimeError(
                "Connexion ou lecture MongoDB impossible "
                f"({type(exc).__name__}{error_details})."
            ) from None

        _MONGO_CLIENT = client
        _MONGO_DATABASE = database
        _MONGO_COLLECTION = collection
        _MONGO_STATUS_COLLECTION = status_collection
        _MONGO_CACHE = cache
        _MONGO_INACTIFS = inactive


def _is_link(path: Path) -> bool:
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction and junction())


def _validate_root(path: Path, parent: Path, create: bool = False) -> Path:
    if _is_link(path):
        raise ValueError(f"Racine de données symbolique refusée : {path}")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    if path.exists() and not path.is_dir():
        raise ValueError(f"Racine de données invalide : {path}")
    resolved = path.resolve()
    if resolved.parent != parent.resolve() or resolved.name != path.name:
        raise ValueError(f"Racine de données hors projet : {path}")
    return path


def _validate_storage_roots(create: bool = False) -> None:
    save_root = _validate_root(ROOT / "save", ROOT, create)
    _validate_root(DATABASES_ROOT, save_root, create)
    _validate_root(GLOBAL_ROOT, save_root, create)


def _folder(filename: str) -> str:
    category = DATA_FILES.get(filename)
    if category == "config":
        return "configuration"
    if category in ("security", "archive/security"):
        return "security"
    if category == "backups":
        return "backups"
    return "state"


def _valid_guild_id(value: object) -> bool:
    text = str(value)
    if not text.isascii() or not text.isdecimal():
        return False
    numeric = int(text)
    return 0 < numeric < 2**64 and str(numeric) == text


def _dataset_path(base: Path, filename: str, *, create: bool = False) -> Path:
    if not isinstance(filename, str) or Path(filename).name != filename or filename not in DATA_FILES:
        raise ValueError("Nom de fichier de données non autorisé.")
    _validate_storage_roots(create)
    if base != GLOBAL_ROOT and not (
        base.parent == DATABASES_ROOT and _valid_guild_id(base.name)
    ):
        raise ValueError(f"Dossier de données non autorisé : {base}")
    if base != GLOBAL_ROOT and _is_link(base):
        raise ValueError(f"Dossier de serveur symbolique refusé : {base}")
    folder = base / _folder(filename)
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    base_resolved = base.resolve()
    folder_resolved = folder.resolve()
    if folder_resolved.parent != base_resolved or folder_resolved.name != folder.name:
        raise ValueError(f"Dossier de données invalide : {folder}")
    target = folder / filename
    if target.is_symlink():
        raise ValueError(f"Fichier de données symbolique refusé : {target}")
    if target.exists() and target.resolve().parent != folder_resolved:
        raise ValueError(f"Fichier de données hors dossier : {target}")
    return target


def _reconstruire_serveurs_premium(data) -> None:
    if not isinstance(data, dict):
        return
    personnes = data.get("personnes")
    if not isinstance(personnes, dict):
        personnes = {}
        data["personnes"] = personnes
    serveurs_existant = data.get("serveurs")
    if not personnes and isinstance(serveurs_existant, dict):
        for gid, info in serveurs_existant.items():
            if isinstance(info, dict):
                uid = str(info.get("personne_id") or info.get("par") or "")
                if uid:
                    personnes.setdefault(uid, {"serveurs": {}})
                    personnes[uid]["serveurs"][str(gid)] = {
                        "actif": bool(info.get("actif", True)),
                        "par": str(info.get("par") or uid),
                        "date": int(info.get("date") or 0),
                    }
    serveurs = {}
    for uid, info in personnes.items():
        if not isinstance(info, dict):
            continue
        ses_serveurs = info.get("serveurs")
        if not isinstance(ses_serveurs, dict):
            continue
        for gid, entree in ses_serveurs.items():
            if not isinstance(entree, dict):
                continue
            serveurs[str(gid)] = {
                "actif": bool(entree.get("actif", True)),
                "personne_id": str(uid),
                "par": str(uid),
                "date": int(entree.get("date") or 0),
            }
    data["serveurs"] = serveurs


def _copie_premium_pour_ecriture(data) -> dict:
    if not isinstance(data, dict):
        return data
    copie = dict(data)
    personnes = copie.get("personnes")
    serveurs = copie.get("serveurs")
    if (not isinstance(personnes, dict) or not personnes) and isinstance(serveurs, dict):
        personnes = {}
        for gid, info in serveurs.items():
            if isinstance(info, dict):
                uid = str(info.get("personne_id") or info.get("par") or "")
                if uid:
                    personnes.setdefault(uid, {"serveurs": {}})
                    personnes[uid]["serveurs"][str(gid)] = {
                        "actif": bool(info.get("actif", True)),
                        "par": str(info.get("par") or uid),
                        "date": int(info.get("date") or 0),
                    }
        copie["personnes"] = personnes
    if isinstance(personnes, dict):
        personnes_copie = {}
        for uid, info in personnes.items():
            if not isinstance(info, dict):
                personnes_copie[uid] = info
                continue
            info_copie = dict(info)
            info_copie.setdefault("serveurs", {})
            personnes_copie[uid] = info_copie
        copie["personnes"] = personnes_copie
    copie.pop("serveurs", None)
    return copie


def _read(path: Path):
    try:
        if _is_link(path):
            raise ValueError("Fichier JSON symbolique refusé.")
        if path.stat().st_size > _MAX_JSON_BYTES:
            raise ValueError("Fichier JSON trop volumineux.")
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, RuntimeError, UnicodeError, ValueError) as exc:
        logger.error("JSON illisible: %s (%s)", path, exc)
        try:
            if not _is_link(path) and path.is_file():
                archive = path.with_name(f"{path.name}.corrompu-{time.time_ns()}")
                os.replace(path, archive)
        except (OSError, RuntimeError) as archive_error:
            logger.error("Mise à l'écart impossible (%s) : %s", path, archive_error)
        return None


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = _read(path) if path.exists() else None
    if previous == value:
        return

    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            total = 0
            encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))
            for morceau in encoder.iterencode(value):
                contenu = morceau.encode("utf-8")
                total += len(contenu)
                if total > _MAX_JSON_BYTES:
                    raise ValueError("Écriture JSON refusée : taille maximale dépassée.")
                stream.write(contenu)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            logger.exception("Nettoyage du fichier temporaire impossible: %s", temporary)
        raise


def _guild_dirs():
    directories = []
    try:
        _validate_storage_roots()
        root = DATABASES_ROOT.resolve()
        entries = DATABASES_ROOT.iterdir()
    except OSError:
        return directories
    for path in entries:
        if not _valid_guild_id(path.name):
            continue
        try:
            resolved = path.resolve()
            if path.is_dir() and resolved.parent == root and resolved.name == path.name:
                directories.append(path)
        except (OSError, RuntimeError) as exc:
            logger.error("Dossier de sauvegarde ignoré (%s) : %s", path.name, exc)
    return directories


def _serveurs_inactifs() -> set[str]:
    if mongodb_enabled():
        _ensure_mongodb()
        return _MONGO_INACTIFS
    global _SERVEURS_INACTIFS
    if _SERVEURS_INACTIFS is None:
        from core import server_store
        _SERVEURS_INACTIFS = server_store.list_inactive()
    return _SERVEURS_INACTIFS


def marquer_serveur_inactif(guild_id: int) -> None:
    if not _valid_guild_id(guild_id):
        raise ValueError("Identifiant de serveur invalide.")
    if mongodb_enabled():
        _ensure_mongodb()
        gid = str(int(guild_id))
        _MONGO_STATUS_COLLECTION.update_one(
            {"_id": gid},
            {"$set": {"bot_removed": True}},
            upsert=True,
        )
        _MONGO_INACTIFS.add(gid)
        return
    from core import server_store
    server_store.mark_inactive(guild_id)
    _serveurs_inactifs().add(str(int(guild_id)))


def marquer_serveur_actif(guild_id: int) -> None:
    if not _valid_guild_id(guild_id):
        raise ValueError("Identifiant de serveur invalide.")
    gid = str(int(guild_id))
    if mongodb_enabled():
        _ensure_mongodb()
        _MONGO_STATUS_COLLECTION.delete_one({"_id": gid})
        _MONGO_INACTIFS.discard(gid)
        return
    from core import server_store
    server_store.mark_active(guild_id)
    _serveurs_inactifs().discard(gid)


def chemin_fichier_serveur(guild_id: int, filename: str) -> Path:
    if not _valid_guild_id(guild_id):
        raise ValueError("Identifiant de serveur invalide.")
    _validate_storage_roots()
    basename = Path(filename).name
    if basename != filename or not basename.endswith(".json"):
        raise ValueError("Nom de fichier JSON invalide.")
    root = DATABASES_ROOT.resolve()
    server_dir = DATABASES_ROOT / str(int(guild_id))
    if server_dir.resolve().parent != root or server_dir.resolve().name != str(int(guild_id)):
        raise ValueError("Le dossier du serveur sort de la base de sauvegardes.")
    return server_dir / _folder(basename) / basename


def server_dataset_exists(guild_id: int, filename: str) -> bool:
    if not _valid_guild_id(guild_id) or filename not in DATA_FILES:
        return False
    if filename in _GLOBAL_FILES or filename in _MONGODB_LOCAL_FILES:
        return False
    if mongodb_enabled():
        _ensure_mongodb()
        return str(int(guild_id)) in _MONGO_CACHE.get(filename, {})
    try:
        return chemin_fichier_serveur(guild_id, filename).is_file()
    except (OSError, RuntimeError, ValueError):
        return False


def _read_mongo_dataset(filename: str):
    _ensure_mongodb()
    server_values = _MONGO_CACHE.get(filename, {})
    if not server_values:
        return None
    result = {}
    if filename == "smartlog.json":
        result = {"items": []}
    elif filename == "vocal_bot.json":
        result = {"salons": {}}
    elif filename == "niveaux.json":
        result = {"config": {}, "xp": {}}
    elif filename == "securite_state.json":
        result = {"serveurs": {}}
    elif filename == "backups.json":
        result = {"guilds": {}}

    for gid, value in server_values.items():
        if filename == "smartlog.json":
            result["items"].extend(value.get("items", []) if isinstance(value, dict) else [])
        elif filename == "tickets.json":
            if isinstance(value, dict):
                result.update(value)
        elif filename == "vocal_bot.json":
            saved = value.get("salons", {}) if isinstance(value, dict) else {}
            if gid in saved:
                result["salons"][gid] = saved[gid]
        elif filename == "niveaux.json":
            for section in ("config", "xp"):
                saved = value.get(section, {}) if isinstance(value, dict) else {}
                if gid in saved:
                    result[section][gid] = saved[gid]
        elif filename == "securite_state.json":
            saved = value.get("serveurs", {}) if isinstance(value, dict) else {}
            if gid in saved:
                result["serveurs"][gid] = saved[gid]
        elif filename == "backups.json":
            saved = value.get("guilds", {}) if isinstance(value, dict) else {}
            if gid in saved:
                result["guilds"][gid] = saved[gid]
        elif filename == "securite.json":
            if isinstance(value, dict) and gid in value:
                result[gid] = value[gid]
        elif isinstance(value, (dict, list)):
            result[gid] = value
    return result


def _read_local_dataset(filename: str):
    from core import server_store
    result = server_store.load_dataset(filename)
    if filename in _GLOBAL_FILES:
        return result if isinstance(result, dict) else {}
    return result


def read_dataset(filename: str):
    if not isinstance(filename, str) or Path(filename).name != filename or filename not in DATA_FILES:
        return None
    if filename == "premium_data.json":
        from core import premium_store
        result = premium_store.load_all()
        if isinstance(result, dict):
            result.setdefault("_schema_version", _PREMIUM_SCHEMA_VERSION)
            _reconstruire_serveurs_premium(result)
        return result
    if mongodb_enabled():
        if filename in _MONGODB_LOCAL_FILES:
            path = _dataset_path(GLOBAL_ROOT, filename)
            local_value = _read(path) if path.is_file() else None
            if isinstance(local_value, dict) and (
                "personnes" in local_value
                or "serveurs" in local_value
                or "activite" in local_value
            ):
                _reconstruire_serveurs_premium(local_value)
                return local_value
            return _read_local_dataset(filename)
        if filename not in _GLOBAL_FILES:
            return _read_mongo_dataset(filename)
    return _read_local_dataset(filename)


def _guild_values(filename: str, data: dict) -> dict[str, object]:
    inactive = _serveurs_inactifs()
    values = {}

    def put(guild_id, value) -> None:
        if not _valid_guild_id(guild_id):
            return
        gid = str(int(guild_id))
        if gid not in inactive:
            values[gid] = value

    if filename == "smartlog.json":
        items = data.get("items", [])
        gids = {
            str(item.get("guild")) for item in items
            if isinstance(item, dict) and _valid_guild_id(item.get("guild", ""))
        }
        for gid in gids:
            put(gid, {"items": [
                item for item in items
                if isinstance(item, dict) and str(item.get("guild")) == gid
            ]})
    elif filename == "tickets.json":
        groups = {}
        for key, item in data.items():
            if isinstance(item, dict) and _valid_guild_id(item.get("guild_id", "")):
                groups.setdefault(str(item["guild_id"]), {})[key] = item
        for gid, value in groups.items():
            put(gid, value)
    elif filename == "vocal_bot.json":
        section_data = data.get("salons", {})
        if isinstance(section_data, dict):
            for gid, value in section_data.items():
                put(gid, {"salons": {str(gid): value}})
    elif filename == "niveaux.json":
        gids = set()
        for section in ("config", "xp"):
            section_data = data.get(section, {})
            if isinstance(section_data, dict):
                gids.update(gid for gid in section_data if _valid_guild_id(gid))
        for gid in gids:
            put(gid, {
                section: ({str(gid): data.get(section, {}).get(str(gid))}
                          if str(gid) in data.get(section, {}) else {})
                for section in ("config", "xp")
            })
    elif filename == "securite_state.json":
        section_data = data.get("serveurs", {})
        if isinstance(section_data, dict):
            for gid, value in section_data.items():
                put(gid, {"serveurs": {str(gid): value}})
    elif filename == "securite.json":
        for gid, value in data.items():
            put(gid, {str(gid): value})
    elif filename == "backups.json":
        section_data = data.get("guilds", {})
        if isinstance(section_data, dict):
            for gid, value in section_data.items():
                put(gid, {"guilds": {str(gid): value}})
    else:
        for gid, value in data.items():
            put(gid, value)
    return values


def _write_mongo_dataset(filename: str, data: dict) -> None:
    if filename in _GLOBAL_FILES or filename in _MONGODB_LOCAL_FILES:
        raise ValueError("Ce fichier ne peut pas être enregistré dans MongoDB.")
    _ensure_mongodb()
    values = _guild_values(filename, data)
    previous = _MONGO_CACHE.get(filename, {})
    inactive = _MONGO_INACTIFS
    operations = []
    try:
        from pymongo import DeleteOne, ReplaceOne
    except ImportError:
        raise RuntimeError("Le pilote MongoDB manque; installe les dépendances du bot.") from None

    for gid, value in values.items():
        document_id = f"{filename}:{gid}"
        operations.append(ReplaceOne(
            {"_id": document_id},
            {"_id": document_id, "filename": filename, "guild_id": gid, "data": value},
            upsert=True,
        ))
    for gid in previous.keys() - values.keys() - inactive:
        operations.append(DeleteOne({"_id": f"{filename}:{gid}"}))

    if operations:
        _MONGO_COLLECTION.bulk_write(operations, ordered=True)

    updated = {gid: value for gid, value in previous.items() if gid in inactive}
    updated.update(values)
    _MONGO_CACHE[filename] = updated


def _write_global_dataset(filename: str, data: dict) -> None:
    save_root = _validate_root(ROOT / "save", ROOT, create=True)
    _validate_root(GLOBAL_ROOT, save_root, create=True)
    _write(_dataset_path(GLOBAL_ROOT, filename), data)


def _write_dataset(filename: str, data, guilds=None) -> bool:
    if (not isinstance(filename, str) or Path(filename).name != filename
            or filename not in DATA_FILES or not isinstance(data, dict)):
        return False
    if filename == "premium_data.json":
        from core import premium_store
        data = _copie_premium_pour_ecriture(data)
        if isinstance(data, dict):
            data["_schema_version"] = _PREMIUM_SCHEMA_VERSION
        return premium_store.save_all(data)
    if mongodb_enabled() and filename in _MONGODB_LOCAL_FILES:
        _write_global_dataset(filename, data)
        return True
    if mongodb_enabled() and filename not in _GLOBAL_FILES:
        _write_mongo_dataset(filename, data)
        return True

    from core import server_store

    if guilds is None:
        return server_store.save_dataset(filename, data, guilds=None)
    return server_store.save_dataset(filename, data, guilds=set(guilds))


def write_dataset(filename: str, data, guilds=None) -> bool:
    with _WRITE_LOCK:
        return _write_dataset(filename, data, guilds)


def dataset_supported(filename: object) -> bool:
    return (isinstance(filename, str)
            and Path(filename).name == filename
            and filename in DATA_FILES)


def guild_partitions(filename: str, data: dict) -> dict:
    if (not isinstance(data, dict) or filename in _GLOBAL_FILES
            or filename in _MONGODB_LOCAL_FILES):
        return {}
    return _guild_values(filename, data)
