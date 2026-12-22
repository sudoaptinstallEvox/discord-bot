## By j6hf - incidents.py
## Pas de betises avec mon bot

import time
import uuid

from securite import evenements, stockage

FENETRES = {
    "destruction_serveur": 60,
    "creation_massive": 60,
    "modifications_repetees": 60,
    "raid_membres": 60,
    "depart_rapide": 60,
    "spam_flood": 30,
    "spam_dupliques": 30,
    "spam_salons": 30,
    "mention_massive": 30,
    "webhook_suspect": 60,
    "bot_ajoute": 30,
}

_MAX_FITS = 60
MAX_INCIDENTS_VIVANTS = 300
VIE_MAX = 7 * 24 * 3600

ORDRE_SEVERITE = {evenements.INFORMATIF: 0, evenements.SUSPECT: 1, evenements.CRITIQUE: 2}


def fenetre_type(type_incident: str) -> float:
    return float(FENETRES.get(type_incident, evenements.FENETRE_DEFAUT))


def recenser(gid: int, type_incident: str, *, auteur_id: int = None,
             severite: str = evenements.SUSPECT, confiable: bool = False,
             fait: str = "", t: float = None, ressource: str = "",
             cle_extra: str = "") -> tuple:
    now = t if t is not None else time.time()
    bloc = stockage.bloc_etat(gid)
    incidents = bloc.setdefault("incidents", {})
    index = incidents.setdefault("index", {})

    cle = f"{type_incident}:{auteur_id or 0}:{cle_extra}"
    iid = index.get(cle)
    inc = incidents.get(iid) if iid else None
    encore_frais = (inc is not None and inc.get("etat") != "resolu"
                    and now - inc.get("maj_a", 0) <= fenetre_type(type_incident))
    est_ouverture = inc is None or not encore_frais

    if est_ouverture:
        iid = "inc_" + uuid.uuid4().hex[:12]
        inc = {
            "id": iid,
            "serveur": int(gid),
            "type": type_incident,
            "faits": [],
            "auteur": auteur_id if (confiable and auteur_id) else None,
            "auteur_fiable": bool(confiable and auteur_id),
            "auteur_probable": auteur_id if (auteur_id and not confiable) else None,
            "severite": severite,
            "confiance": "haute" if confiable else "probable",
            "etat": "ouvert",
            "responsable": None,
            "pris_a": None,
            "resolu_admin": False,
            "resolveur": None,
            "resolu_a": None,
            "ouvert_a": int(now),
            "maj_a": int(now),
            "messages": {},
            "actions": [],
            "fenetre": fenetre_type(type_incident),
        }
        index[cle] = iid
        incidents[iid] = inc
    elif confiable and auteur_id and not inc.get("auteur_fiable"):
        inc["auteur"] = auteur_id
        inc["auteur_fiable"] = True
        inc["confiance"] = "haute"
        inc["auteur_probable"] = None

    inc["faits"].append({
        "t": int(now),
        "detail": fait or type_incident,
        "cible": (ressource or "")[:100],
    })
    inc["faits"] = inc["faits"][-_MAX_FITS:]
    inc["maj_a"] = int(now)

    avant = inc["severite"]
    if ORDRE_SEVERITE.get(severite, 1) > ORDRE_SEVERITE.get(avant, 1):
        inc["severite"] = severite
    inc["escalade_recente"] = (not est_ouverture
                               and inc["severite"] != avant)

    stockage.mark_etat()
    return inc, est_ouverture


def incident(gid: int, iid: str):
    return stockage.bloc_etat(gid).get("incidents", {}).get(iid)


def _incidents_reels(gid: int) -> list:
    incidents = stockage.bloc_etat(gid).get("incidents", {})
    return [i for k, i in incidents.items() if k != "index"]


def par_guild(gid: int) -> list:
    return [i for i in _incidents_reels(gid) if i.get("etat") != "resolu"]


def par_message(gid: int, mid: int):
    for inc in _incidents_reels(gid):
        if str(mid) in inc.get("messages", {}):
            return inc
    return None


def recents(gid: int, limite: int = 10, resolu_inclu: bool = False) -> list:
    items = _incidents_reels(gid)
    if not resolu_inclu:
        items = [i for i in items if i.get("etat") != "resolu"]
    items.sort(key=lambda x: -x.get("maj_a", 0))
    return items[:limite]


def prendre_en_charge(gid: int, iid: str, uid: int) -> tuple:
    bloc = stockage.bloc_etat(gid)
    inc = bloc.get("incidents", {}).get(iid)

    if inc is None:
        return False, "Cet incident n'est plus suivi par le bot (état introuvable)."

    if inc.get("etat") == "resolu":
        qui = f" par <@{inc['resolveur']}>" if inc.get("resolveur") else ""
        return False, f"Cet incident est déjà résolu{qui}."

    if inc.get("etat") == "pris_en_charge":
        resp = inc.get("responsable")
        qui = f"<@{resp}>" if resp else "quelqu'un"
        return False, f"Cet incident est déjà pris en charge par {qui}."

    inc["etat"] = "pris_en_charge"
    inc["responsable"] = int(uid)
    inc["pris_a"] = int(time.time())
    stockage.mark_etat()
    stockage.flush_etat()
    stockage.ajouter_historique(
        gid, "claim", "Incident pris en charge par un membre du staff.",
        incident=iid, user_id=int(uid))
    return True, "Prise en charge enregistrée."


def resoudre(gid: int, iid: str, uid: int, admin: bool = False) -> tuple:
    bloc = stockage.bloc_etat(gid)
    inc = bloc.get("incidents", {}).get(iid)

    if inc is None:
        return False, "Cet incident n'est plus suivi par le bot (état introuvable)."

    if inc.get("etat") == "resolu":
        return False, "Cet incident est déjà résolu."

    responsable = inc.get("responsable")

    if responsable is not None and int(uid) != int(responsable) and not admin:
        return False, (f"Seul <@{responsable}> qui a pris cet incident en charge "
                       f"peut le résoudre.")

    inc["etat"] = "resolu"
    inc["resolveur"] = int(uid)
    inc["resolu_a"] = int(time.time())
    exception = bool(admin and responsable is not None and int(uid) != int(responsable))
    inc["resolu_admin"] = exception

    stockage.mark_etat()
    stockage.flush_etat()

    if exception:
        stockage.ajouter_historique(
            gid, "resolve",
            f"Résolution par un administrateur (<@{uid}>) alors que le responsable "
            f"initial était <@{responsable}> (exception administrative tracée).",
            incident=iid, user_id=int(uid))
    else:
        stockage.ajouter_historique(gid, "resolve", "Incident résolu.",
                                    incident=iid, user_id=int(uid))

    return True, "Résolution enregistrée."


RENFORT_MINUTES = 15


def activer_renfort(gid: int, minutes: int = None) -> int:
    conf = stockage.config(gid)
    minutes = minutes or RENFORT_MINUTES
    now = time.time()
    base = conf.get("_renfort_fin", 0)
    if base < now:
        base = now
    conf["_renfort"] = True
    conf["_renfort_fin"] = base + minutes * 60
    stockage.mark_config()
    stockage.flush_config()
    return int(conf["_renfort_fin"] - now)


def stop_renfort(gid: int) -> bool:
    conf = stockage.config(gid)
    etait = bool(conf.get("_renfort"))
    conf["_renfort"] = False
    conf["_renfort_fin"] = 0
    stockage.mark_config()
    stockage.flush_config()
    return etait


def tick_renfort(gid: int, now: float = None) -> bool:
    conf = stockage.config(gid)
    now = now if now is not None else time.time()
    if conf.get("_renfort") and now >= conf.get("_renfort_fin", 0):
        stop_renfort(gid)
        return True
    return False


def entretien(now: float = None) -> int:
    now = now if now is not None else time.time()
    purges = 0
    blocs = stockage.etats().get("serveurs", {})

    for gid, bloc in list(blocs.items()):
        incidents = bloc.get("incidents", {})
        vivants = {}

        for iid, inc in list(incidents.items()):
            if iid == "index":
                continue
            fermé_et_vieux = (inc.get("etat") == "resolu"
                              and now - inc.get("resolu_a", 0) > VIE_MAX)
            trop_ancien = now - inc.get("ouvert_a", 0) > VIE_MAX
            if fermé_et_vieux or trop_ancien:
                purges += 1
                continue
            vivants[iid] = inc

        ids_triés = sorted(vivants.keys(), key=lambda k: vivants[k].get("ouvert_a", 0))
        excess = max(0, len(ids_triés) - MAX_INCIDENTS_VIVANTS)
        for iid in ids_triés[:excess]:
            del vivants[iid]
            purges += 1

        index = incidents.get("index") or {}
        index = {cle: iid for cle, iid in index.items()
                 if iid in vivants}
        incidents.clear()
        if index:
            vivants["index"] = index
        incidents.update(vivants)

    if purges:
        stockage.mark_etat()
        stockage.flush_etat()

    return purges

