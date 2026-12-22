## By j6hf - smartlog.py
## Pas de betises avec mon bot

import hashlib
import time

from core.stockage import smartlogs, sauvegarder_json, SMARTLOG_FILE

CAPACITE = 300
FENETRE_DOUBLON_S = 60

_derniers = {}


def _cle(categorie: str, guild_id, action: str, resultat: str) -> str:
    brut = f"{categorie}|{guild_id}|{action}|{resultat}"
    return hashlib.sha256(brut.encode("utf-8", "replace")).hexdigest()[:32]


def noter(guild_id, categorie: str, acteur_id, action: str,
          resultat: str = "ok", details: str = "") -> bool:
    try:
        agora = time.time()
        cle = _cle(str(categorie or "?"), guild_id, str(action or "?"), str(resultat or "?"))
        if agora - _derniers.get(cle, 0) < FENETRE_DOUBLON_S:
            return False
        _derniers[cle] = agora
        items = smartlogs.setdefault("items", [])
        if not isinstance(items, list):
            items = []
            smartlogs["items"] = items
        try:
            gid = int(guild_id) if guild_id is not None else None
        except (TypeError, ValueError):
            gid = None
        try:
            aid = int(acteur_id) if acteur_id is not None else None
        except (TypeError, ValueError):
            aid = None
        items.append({
            "id": cle[:16] + f"{int(agora * 1000) % 100000:05d}",
            "ts": agora,
            "guild": gid,
            "cat": str(categorie or "?")[:30],
            "acteur": aid,
            "action": str(action or "?")[:120],
            "resultat": str(resultat or "?")[:120],
            "details": str(details or "")[:500],
        })
        del items[:-CAPACITE]
        sauvegarder_json(SMARTLOG_FILE, smartlogs)
        return True
    except Exception:
        return False


def recentes(guild_id=None, categorie: str | None = None, limite: int = 10) -> list:
    try:
        items = smartlogs.get("items") or []
        if guild_id is not None:
            try:
                gid = int(guild_id)
            except (TypeError, ValueError):
                gid = None
            items = [e for e in items if isinstance(e, dict) and e.get("guild") == gid]
        if categorie:
            items = [e for e in items if isinstance(e, dict) and e.get("cat") == categorie]
        return list(reversed(items[-max(1, limite):]))
    except Exception:
        return []


def compter(categorie: str | None = None) -> int:
    try:
        items = smartlogs.get("items") or []
        if categorie:
            return sum(1 for e in items if isinstance(e, dict) and e.get("cat") == categorie)
        return len(items)
    except Exception:
        return 0
