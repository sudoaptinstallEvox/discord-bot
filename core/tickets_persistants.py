## By j6hf - tickets_persistants.py
## Pas de betises avec mon bot

import json
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path

from core.chemins import ROOT

TEMP_ROOT = ROOT / "temp_v2"
LOGGER = logging.getLogger("mybot.tickets.persistence")
_ID_RE = re.compile(r"^[0-9]{1,20}$")
_SESSION_RE = re.compile(r"^[a-f0-9]{32}$")
_MAX_SNAPSHOT_BYTES = 262144


def _mongodb_collection():
    from core.fichiers_serveur import mongodb_collection, mongodb_enabled
    if not mongodb_enabled():
        return None
    return mongodb_collection("open_ticket_snapshots_v2")


def _valid_id(value) -> bool:
    text = str(value)
    if not _ID_RE.fullmatch(text):
        return False
    numeric = int(text)
    return 0 < numeric < 2**64 and str(numeric) == text


def _is_link(path: Path) -> bool:
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction and junction())


def _ticket_dir(guild_id, create=False) -> Path:
    if not _valid_id(guild_id):
        raise ValueError("Identifiant de serveur invalide.")
    if create:
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    if _is_link(TEMP_ROOT):
        raise ValueError(f"Dossier temporaire invalide : {TEMP_ROOT}")
    temp_resolved = TEMP_ROOT.resolve()
    if temp_resolved.parent != ROOT.resolve() or temp_resolved.name != TEMP_ROOT.name:
        raise ValueError(f"Dossier temporaire invalide : {TEMP_ROOT}")
    guild_dir = TEMP_ROOT / str(int(guild_id))
    if _is_link(guild_dir):
        raise ValueError(f"Dossier temporaire symbolique refusé : {guild_dir}")
    if create:
        guild_dir.mkdir(exist_ok=True)
    if guild_dir.exists():
        guild_resolved = guild_dir.resolve()
        if guild_resolved.parent != temp_resolved or guild_resolved.name != guild_dir.name:
            raise ValueError(f"Dossier temporaire hors racine : {guild_dir}")
    ticket_dir = guild_dir / "ticket"
    if _is_link(ticket_dir):
        raise ValueError(f"Dossier de tickets symbolique refusé : {ticket_dir}")
    if create:
        ticket_dir.mkdir(exist_ok=True)
    if ticket_dir.exists():
        ticket_resolved = ticket_dir.resolve()
        if ticket_resolved.parent != guild_dir.resolve() or ticket_resolved.name != ticket_dir.name:
            raise ValueError(f"Dossier de tickets hors du serveur : {ticket_dir}")
    return ticket_dir


def _snapshot_path(guild_id, session_id, create=False) -> Path:
    if not isinstance(session_id, str) or not _SESSION_RE.fullmatch(session_id):
        raise ValueError("Identifiant de ticket temporaire invalide.")
    return _ticket_dir(guild_id, create=create) / f"{session_id}.json"


def _write_json(path: Path, value: dict) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            total = 0
            encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))
            for morceau in encoder.iterencode(value):
                contenu = morceau.encode("utf-8")
                total += len(contenu)
                if total > _MAX_SNAPSHOT_BYTES:
                    raise ValueError("Instantané de ticket trop volumineux.")
                stream.write(contenu)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Nettoyage du fichier temporaire impossible : %s", temporary)
        raise


def synchroniser_tickets_ouverts(tickets: dict) -> None:
    collection = _mongodb_collection()
    mongo_operations = []
    if collection is not None:
        from pymongo import ReplaceOne
    for channel_id, ticket in tickets.items():
        if not isinstance(ticket, dict) or not _valid_id(ticket.get("guild_id")):
            continue
        if not _valid_id(channel_id):
            LOGGER.warning("Instantané ignoré pour un salon de ticket invalide : %s", channel_id)
            continue
        session_id = ticket.get("session_id")
        if not isinstance(session_id, str) or not _SESSION_RE.fullmatch(session_id):
            session_id = uuid.uuid4().hex
            ticket["session_id"] = session_id
        value = dict(ticket)
        value["guild_id"] = int(ticket["guild_id"])
        value["channel_id"] = int(channel_id)
        value["session_id"] = session_id
        if collection is not None:
            serialized_size = len(json.dumps(
                value, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8"))
            if serialized_size > _MAX_SNAPSHOT_BYTES:
                raise ValueError("Instantané de ticket trop volumineux.")
            mongo_operations.append(ReplaceOne(
                {"_id": session_id},
                {
                    "_id": session_id,
                    "guild_id": value["guild_id"],
                    "channel_id": value["channel_id"],
                    "session_id": session_id,
                    "value": value,
                },
                upsert=True,
            ))
            continue
        path = _snapshot_path(ticket["guild_id"], session_id, create=True)
        if path.is_symlink():
            raise ValueError(f"Instantané de ticket symbolique refusé : {path}")
        if path.exists():
            try:
                previous = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                previous = None
            if previous == value:
                continue
        _write_json(path, value)
    if mongo_operations:
        collection.bulk_write(mongo_operations, ordered=True)


def restaurer_tickets_ouverts(tickets: dict, get_channel) -> int:
    collection = _mongodb_collection()
    if collection is not None:
        restaure = 0
        for record in collection.find({}):
            session_id = record.get("session_id")
            guild_id = record.get("guild_id")
            channel_id = record.get("channel_id")
            value = record.get("value")
            if (
                not isinstance(value, dict)
                or not _valid_id(guild_id)
                or not _valid_id(channel_id)
                or not isinstance(session_id, str)
                or not _SESSION_RE.fullmatch(session_id)
                or value.get("session_id") != session_id
                or str(value.get("guild_id")) != str(guild_id)
                or str(value.get("channel_id")) != str(channel_id)
            ):
                LOGGER.warning("Instantané de ticket MongoDB incohérent ignoré.")
                continue
            channel = get_channel(int(channel_id))
            if channel is None or str(getattr(getattr(channel, "guild", None), "id", "")) != str(guild_id):
                continue
            key = str(int(channel_id))
            if key not in tickets:
                restored = dict(value)
                restored.pop("channel_id", None)
                tickets[key] = restored
                restaure += 1
        return restaure
    if not TEMP_ROOT.exists():
        return 0
    if _is_link(TEMP_ROOT):
        raise ValueError(f"Dossier temporaire invalide : {TEMP_ROOT}")
    temp_resolved = TEMP_ROOT.resolve()
    if temp_resolved.parent != ROOT.resolve() or temp_resolved.name != TEMP_ROOT.name:
        raise ValueError(f"Dossier temporaire invalide : {TEMP_ROOT}")
    restaure = 0
    try:
        guild_dirs = list(TEMP_ROOT.iterdir())
    except OSError:
        LOGGER.exception("Lecture du dossier temporaire impossible : %s", TEMP_ROOT)
        return 0
    for guild_dir in guild_dirs:
        if not guild_dir.is_dir() or _is_link(guild_dir) or not _valid_id(guild_dir.name):
            continue
        try:
            resolved_guild = guild_dir.resolve()
        except (OSError, RuntimeError) as exc:
            LOGGER.warning("Dossier temporaire illisible ignoré (%s) : %s", guild_dir, exc)
            continue
        if resolved_guild.parent != temp_resolved or resolved_guild.name != guild_dir.name:
            LOGGER.warning("Dossier temporaire hors racine ignoré : %s", guild_dir)
            continue
        ticket_dir = guild_dir / "ticket"
        if not ticket_dir.exists():
            continue
        if _is_link(ticket_dir):
            LOGGER.warning("Dossier de tickets invalide ignoré : %s", ticket_dir)
            continue
        try:
            resolved_ticket_dir = ticket_dir.resolve()
            if resolved_ticket_dir.parent != resolved_guild or resolved_ticket_dir.name != ticket_dir.name:
                LOGGER.warning("Dossier de tickets hors serveur ignoré : %s", ticket_dir)
                continue
            snapshots = list(ticket_dir.iterdir())
        except (OSError, RuntimeError) as exc:
            LOGGER.warning("Dossier de tickets illisible ignoré (%s) : %s", ticket_dir, exc)
            continue
        for path in snapshots:
            if path.suffix != ".json" or _is_link(path) or not path.is_file():
                continue
            try:
                if path.resolve().parent != resolved_ticket_dir:
                    LOGGER.warning("Instantané hors dossier ignoré : %s", path)
                    continue
                if path.stat().st_size > _MAX_SNAPSHOT_BYTES:
                    LOGGER.warning("Instantané de ticket trop volumineux ignoré : %s", path)
                    continue
            except (OSError, RuntimeError) as exc:
                LOGGER.warning("Instantané illisible ignoré (%s) : %s", path, exc)
                continue
            session_id = path.stem
            if not _SESSION_RE.fullmatch(session_id):
                LOGGER.warning("Instantané de ticket au nom invalide ignoré : %s", path)
                continue
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                LOGGER.error("Instantané de ticket illisible : %s (%s)", path, exc)
                continue
            if (
                not isinstance(value, dict)
                or not _valid_id(value.get("channel_id"))
                or str(value.get("guild_id")) != guild_dir.name
                or value.get("session_id") != session_id
            ):
                LOGGER.warning("Instantané de ticket incohérent ignoré : %s", path)
                continue
            channel_id = int(value["channel_id"])
            channel = get_channel(channel_id)
            if channel is None or str(getattr(getattr(channel, "guild", None), "id", "")) != guild_dir.name:
                continue
            key = str(channel_id)
            if key not in tickets:
                value.pop("channel_id", None)
                tickets[key] = value
                restaure += 1
    return restaure


def supprimer_instantane_ticket(ticket: dict) -> None:
    guild_id = ticket.get("guild_id")
    session_id = ticket.get("session_id")
    if not _valid_id(guild_id) or not isinstance(session_id, str) or not _SESSION_RE.fullmatch(session_id):
        return
    collection = _mongodb_collection()
    if collection is not None:
        collection.delete_one({"_id": session_id})
        return
    path = _snapshot_path(guild_id, session_id)
    if path.is_symlink():
        raise ValueError(f"Instantané de ticket symbolique refusé : {path}")
    try:
        path.unlink(missing_ok=True)
    except OSError:
        LOGGER.exception("Suppression de l'instantané du ticket impossible : %s", path)
        raise


def supprimer_instantanes_serveur(guild_id) -> int:
    collection = _mongodb_collection()
    if collection is not None:
        if not _valid_id(guild_id):
            raise ValueError("Identifiant de serveur invalide.")
        resultat = collection.delete_many({"guild_id": int(guild_id)})
        return resultat.deleted_count
    ticket_dir = _ticket_dir(guild_id)
    if not ticket_dir.exists():
        return 0
    supprimes = 0
    for path in ticket_dir.iterdir():
        if path.suffix != ".json" or not _SESSION_RE.fullmatch(path.stem):
            continue
        if _is_link(path):
            path.unlink(missing_ok=True)
            supprimes += 1
            continue
        if path.is_file():
            path.unlink()
            supprimes += 1
    try:
        ticket_dir.rmdir()
        (TEMP_ROOT / str(int(guild_id))).rmdir()
    except OSError:
        pass
    return supprimes
