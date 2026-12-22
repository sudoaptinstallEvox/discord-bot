## By j6hf - stockage_sauvegardes.py
## Pas de betises avec mon bot

import base64
import gzip
import json
import logging
import re
import time
import uuid
import zlib
from datetime import datetime, timezone

ID_PREFIX = "BK-"
ID_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ID_LENGTH = 20
ID_LENGTHS_ACCEPTED = {6, ID_LENGTH}
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

NOM_MAX = 100
LIMITE_BACKUPS = 3
LIMITE_BACKUPS_PREMIUM = 6
_BACKUP_DATA_COMPRESSED = "_backup_data_gzip"
_MIGRATION_NECESSAIRE = False
logger = logging.getLogger("mybot.persistence.backups")


class LimiteBackupsAtteinte(Exception):
    def __init__(self, limite: int):
        super().__init__(f"Limite de sauvegardes atteinte ({limite}).")
        self.limite = limite


class BackupEnDouble(Exception):
    pass


def limite_backups(user_id) -> int:
    try:
        from cogs.premium import limite_backups_utilisateur
        return limite_backups_utilisateur(user_id)
    except Exception:
        return LIMITE_BACKUPS


def _charger() -> dict:
    global _MIGRATION_NECESSAIRE

    _MIGRATION_NECESSAIRE = False
    from core.fichiers_serveur import read_dataset
    partage = read_dataset("backups.json")
    if isinstance(partage, dict):
        guilds = partage.get("guilds")
        if not isinstance(guilds, dict):
            partage["guilds"] = {}
            return partage
        for backups in guilds.values():
            if not isinstance(backups, dict):
                continue
            for backup in backups.values():
                if isinstance(backup, dict) and isinstance(backup.get("backup_data"), dict):
                    backup[_BACKUP_DATA_COMPRESSED] = _encoder(backup.pop("backup_data"))
                    _MIGRATION_NECESSAIRE = True
        return partage
    return {"guilds": {}}


def _encoder(data: dict) -> str:
    contenu = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(contenu, compresslevel=9, mtime=0)).decode("ascii")


def _decoder(backup: dict) -> dict:
    if _BACKUP_DATA_COMPRESSED not in backup:
        data = backup.get("backup_data")
        if isinstance(data, dict):
            return data
        raise ValueError("Données de sauvegarde absentes ou invalides.")
    try:
        contenu = gzip.decompress(base64.b64decode(backup[_BACKUP_DATA_COMPRESSED], validate=True))
        data = json.loads(contenu.decode("utf-8"))
    except (ValueError, TypeError, UnicodeError, OSError, EOFError, zlib.error) as exc:
        raise ValueError(f"Données compressées de sauvegarde illisibles : {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Les données compressées de sauvegarde doivent être un objet JSON.")
    return data


_data = _charger()


def _sauvegarder():
    from core.fichiers_serveur import write_dataset
    if write_dataset("backups.json", _data):
        return
    raise RuntimeError("Écriture des sauvegardes par serveur impossible.")


if _MIGRATION_NECESSAIRE:
    try:
        _sauvegarder()
    except Exception:
        logger.exception("Impossible de compresser les sauvegardes serveur déjà enregistrées.")


def _serveur(guild_id: int) -> dict:
    return _data["guilds"].setdefault(str(guild_id), {})


def _lecture(guild_id: int) -> dict:
    return _data["guilds"].get(str(guild_id), {})


def normaliser_id(texte: str) -> str:
    brut = (texte or "").strip()
    minuscule = brut.lower()
    if UUID_RE.fullmatch(minuscule):
        return minuscule
    texte = brut.upper()
    if texte and not texte.startswith(ID_PREFIX):
        texte = ID_PREFIX + texte
    code = texte[len(ID_PREFIX):] if texte.startswith(ID_PREFIX) else ""
    if len(code) not in ID_LENGTHS_ACCEPTED or any(
        caractere not in ID_ALPHABET for caractere in code
    ):
        return ""
    return ID_PREFIX + code


def generer_id() -> str:
    existants = {bid for g in _data["guilds"].values() for bid in g}
    while True:
        bid = str(uuid.uuid4())
        if bid not in existants:
            return bid


def nettoyer_nom(nom: str) -> str:
    return " ".join((nom or "").split())[:NOM_MAX]


def nom_par_defaut() -> str:
    try:
        from zoneinfo import ZoneInfo
        maintenant = datetime.now(ZoneInfo("Europe/Paris"))
    except Exception:
        maintenant = datetime.now(timezone.utc)
    return f"Sauvegarde du {maintenant.strftime('%d/%m/%Y')}"


def _meta(backup: dict) -> dict:
    return {k: v for k, v in backup.items()
            if k not in {"backup_data", _BACKUP_DATA_COMPRESSED}}


def _proprietaire(backup) -> str:
    if not isinstance(backup, dict):
        return ""
    value = backup.get("created_by")
    return "" if value is None else str(value)


def backup_appartient_a(backup, user_id) -> bool:
    return _proprietaire(backup) == str(user_id)


def _tri_created_at(backup):
    created_at = backup.get("created_at", 0) if isinstance(backup, dict) else 0
    if isinstance(created_at, bool) or not isinstance(created_at, (int, float)):
        return 0
    return created_at


def nombre_backups(guild_id: int) -> int:
    return len(_lecture(guild_id))


def nombre_backups_utilisateur(user_id) -> int:
    uid = str(user_id)
    total = 0
    for backups in _data["guilds"].values():
        if not isinstance(backups, dict):
            continue
        for backup in backups.values():
            if _proprietaire(backup) == uid:
                total += 1
    return total


def _est_doublon_utilisateur(user_id, guild_id: int, backup_data: dict) -> bool:
    uid = str(user_id)
    for backup in _lecture(guild_id).values():
        if _proprietaire(backup) != uid:
            continue
        try:
            if _decoder(backup) == backup_data:
                return True
        except ValueError:
            continue
    return False


def creer_backup(guild_id: int, nom: str, created_by: int, backup_data: dict,
                 server_name: str | None = None) -> dict:
    uid = str(created_by)
    limite = limite_backups(uid)
    if nombre_backups_utilisateur(uid) >= limite:
        raise LimiteBackupsAtteinte(limite)
    if _est_doublon_utilisateur(uid, guild_id, backup_data):
        raise BackupEnDouble("Cette sauvegarde existe déjà.")

    maintenant = time.time()
    bid = generer_id()
    proprietaire = int(uid) if uid.isdigit() else uid
    nom_serveur = nettoyer_nom(str(server_name or backup_data.get("guild_name") or ""))

    backup = {
        "backup_id": bid,
        "server_id": guild_id,
        "server_name": nom_serveur,
        "backup_name": nettoyer_nom(nom) or nom_par_defaut(),
        "created_by": proprietaire,
        "created_at": maintenant,
        "updated_at": maintenant,
        _BACKUP_DATA_COMPRESSED: _encoder(backup_data),
    }

    _serveur(guild_id)[bid] = backup
    _sauvegarder()
    return _meta(backup)


def lister_backups(guild_id: int) -> list:
    backups = [_meta(b) for b in _lecture(guild_id).values()]
    backups.sort(key=_tri_created_at, reverse=True)
    return backups


def lister_backups_createur(guild_id: int, user_id) -> list:
    uid = str(user_id)
    backups = [
        _meta(b)
        for b in _lecture(guild_id).values()
        if _proprietaire(b) == uid
    ]
    backups.sort(key=_tri_created_at, reverse=True)
    return backups


def lister_backups_utilisateur(user_id) -> list:
    uid = str(user_id)
    backups = []
    for gid, serveur in _data["guilds"].items():
        if not isinstance(serveur, dict):
            continue
        for backup in serveur.values():
            if _proprietaire(backup) != uid:
                continue
            meta = _meta(backup)
            meta.setdefault("server_id", int(gid) if str(gid).isdigit() else gid)
            backups.append(meta)
    backups.sort(key=_tri_created_at, reverse=True)
    return backups


def obtenir_backup(guild_id: int, backup_id: str):
    backup = _lecture(guild_id).get(normaliser_id(backup_id))
    if backup is None:
        return None
    resultat = dict(backup)
    resultat["backup_data"] = _decoder(backup)
    resultat.pop(_BACKUP_DATA_COMPRESSED, None)
    return resultat


def trouver_backup(backup_id: str):
    bid = normaliser_id(backup_id)
    for backups in _data["guilds"].values():
        if bid in backups:
            resultat = dict(backups[bid])
            resultat["backup_data"] = _decoder(backups[bid])
            resultat.pop(_BACKUP_DATA_COMPRESSED, None)
            return resultat
    return None


def backup_existe_ailleurs(guild_id: int, backup_id: str) -> bool:
    bid = normaliser_id(backup_id)
    for gid, backups in _data["guilds"].items():
        if gid != str(guild_id) and bid in backups:
            return True
    return False


def renommer_backup(guild_id: int, backup_id: str, nouveau_nom: str):
    serveur = _data["guilds"].get(str(guild_id))
    bid = normaliser_id(backup_id)
    nouveau_nom = nettoyer_nom(nouveau_nom)
    if not isinstance(serveur, dict) or bid not in serveur or not nouveau_nom:
        return None
    backup = serveur[bid]
    if not isinstance(backup, dict):
        return None
    ancien = backup.get("backup_name", "")
    backup["backup_name"] = nouveau_nom
    backup["updated_at"] = time.time()
    _sauvegarder()
    return ancien


def supprimer_backup(guild_id: int, backup_id: str) -> bool:
    bid = normaliser_id(backup_id)
    serveur = _data["guilds"].get(str(guild_id))
    if not serveur or bid not in serveur:
        return False
    del serveur[bid]
    _sauvegarder()
    return True


def supprimer_backup_utilisateur(user_id, backup_id: str):
    bid = normaliser_id(backup_id)
    uid = str(user_id)
    if not bid:
        return None
    for gid, serveur in _data["guilds"].items():
        if not isinstance(serveur, dict):
            continue
        backup = serveur.get(bid)
        if backup is None or _proprietaire(backup) != uid:
            continue
        meta = _meta(backup)
        meta.setdefault("server_id", int(gid) if str(gid).isdigit() else gid)
        del serveur[bid]
        _sauvegarder()
        return meta
    return None


def purger_serveur(guild_id: int) -> int:
    gid = str(guild_id)
    supprimes = len(_data["guilds"].get(gid, {}))
    if supprimes:
        _data["guilds"].pop(gid, None)
        _sauvegarder()
    return supprimes


def purger_messages_utilisateur(guild_id: int, user_id: int) -> int:
    gid = str(guild_id)
    uid = str(user_id)
    serveur = _data["guilds"].get(gid)
    if not isinstance(serveur, dict):
        return 0

    total = 0
    for backup in serveur.values():
        if not isinstance(backup, dict):
            continue
        data = _decoder(backup)
        bloc = data.get("messages")
        if not isinstance(bloc, dict) or not bloc.get("salons"):
            continue

        avant = 0
        attribuable = True
        for entree in bloc.get("salons") or []:
            msgs = entree.get("messages") or []
            avant += len(msgs)
            if any(not m.get("i") for m in msgs):
                attribuable = False
                break

        if avant == 0:
            continue

        if not attribuable:
            data.pop("messages", None)
            backup[_BACKUP_DATA_COMPRESSED] = _encoder(data)
            total += avant
            continue

        reste = 0
        for entree in bloc.get("salons") or []:
            msgs = entree.get("messages") or []
            restants = [m for m in msgs if str(m.get("i")) != uid]
            if len(restants) != len(msgs):
                total += len(msgs) - len(restants)
                entree["messages"] = restants
                reste += len(restants)
        if reste == 0:
            data.pop("messages", None)
        if reste != avant:
            backup[_BACKUP_DATA_COMPRESSED] = _encoder(data)

    if total:
        _sauvegarder()
    return total
