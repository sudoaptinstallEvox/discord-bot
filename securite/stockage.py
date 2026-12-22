## By j6hf - stockage.py
## Pas de betises avec mon bot

import json
import threading
import time
import traceback

FICHIER_CONFIG = "securite.json"
FICHIER_ETAT = "securite_state.json"
ANCIEN_CONFIG = "antiraid.json"
ANCIEN_ETAT = "antiraid_state.json"

_LOCK = threading.Lock()


DEFAULT = {
    "actif": False,
    "niveau": 2,

    "anti_raid": {
        "actif": False,
        "vague_membres": 8,
        "vague_fenetre": 20,
        "mini_vague_membres": 5,
        "comptes_recents_jours": 7,
        "comptes_min": 3,
        "seuil_depart_rapide": 4,
        "surveillance_secondes": 300,
        "expulser_arrivants": False,
    },
    "anti_nuke": {
        "actif": False,
        "combo_actif": True,
        "combo_fenetre": 60,
        "combo_seuil": 10,
        "sanction": "retirer_roles",
        "punir_admins": False,
        "seuils": {
            "salon_supprime":   [3, 10, 4],
            "salon_cree":       [8, 30, 2],
            "salon_modifie":    [6, 30, 2],
            "role_supprime":    [3, 10, 3],
            "role_cree":        [4, 30, 2],
            "role_modifie":     [6, 30, 2],
            "permissions":      [4, 10, 3],
            "serveur":          [3, 60, 2],
            "bannissement":     [2, 10, 3],
            "expulsion":        [3, 10, 3],
            "emoji_supprime":   [5, 30, 2],
        },
    },
    "anti_webhook": {
        "actif": False,
        "seuil_creation": [2, 10, 3],
        "seuil_suppression": [4, 30, 2],
        "supprimer_suspects": True,
    },
    "anti_bot": {
        "actif": False,
        "bypass_only": False,
        "bots_autorises": [],
        "ajouteurs_autorises": [],
        "roles_ajouteurs_autorises": [],
        "actions": [],
    },
    "anti_spam": {
        "actif": False,
        "flood_messages": 6, "flood_fenetres": 5,
        "dup_messages": 3, "dup_fenetres": 30,
        "multi_salon_messages": 4, "multi_salon_fenetres": 20,
        "exempt_roles": [], "exempt_salons": [],
        "actions": ["supprimer", "mute"],
        "mute_minutes": 10,
    },
    "anti_lien": {
        "actif": False,
        "mode_invitation": "propre",
        "invitations_autorisees": [],
        "mode_lien": "autoriser",
        "domaines_autorises": [],
        "domaines_bloques": [],
        "exempt_roles": [], "exempt_salons": [],
        "actions": ["supprimer", "mute"],
        "mute_minutes": 10,
        "raison_sanction": "lien non autorisé",
    },
    "anti_mention": {
        "actif": False,
        "max_utilisateurs": 5, "max_roles": 3,
        "everyone": True,
        "fenetre": 30,
        "fenetre_max": 10,
        "exempt_roles": [], "exempt_salons": [],
        "actions": ["supprimer", "mute"],
        "mute_minutes": 10,
    },

    "exemptions": {
        "utilisateurs": [],
        "roles": [],
        "salons": [],
    },

    "kick_blackliste": True,
}

VERSION_FORMAT = "v2"


def _charger_json(nom: str):
    from core.fichiers_serveur import read_dataset
    data = read_dataset(nom)
    return data if isinstance(data, dict) else {}


def _ecrire_json(nom: str, data) -> None:
    from core.fichiers_serveur import write_dataset
    if write_dataset(nom, data):
        return


def _completer(dict_in: dict, modele: dict) -> None:
    for cle, defaut in modele.items():
        if cle not in dict_in or (isinstance(defaut, dict) and not isinstance(dict_in[cle], dict)):
            dict_in[cle] = json.loads(json.dumps(defaut))
        elif isinstance(defaut, dict):
            _completer(dict_in[cle], defaut)


_config = _charger_json(FICHIER_CONFIG)
_etat = _charger_json(FICHIER_ETAT)
_config_dirty = False
_etat_dirty = False


def config(gid: int) -> dict:
    conf = _config.setdefault(str(gid), {})
    if not isinstance(conf, dict):
        conf = _config[str(gid)] = {}
    _completer(conf, DEFAULT)
    return conf


def get_param(gid: int, chemin: str, defaut=None):
    cur = config(gid)
    for morceau in chemin.split("."):
        if not isinstance(cur, dict) or morceau not in cur:
            return defaut
        cur = cur[morceau]
    return cur


def set_param(gid: int, chemin: str, valeur) -> None:
    cur = _config.setdefault(str(gid), {})
    morceaux = chemin.split(".")
    inter = cur
    for morceau in morceaux:
        if not isinstance(inter, dict):
            return
        if morceau == morceaux[-1]:
            inter[morceau] = valeur
            break
        inter = inter.setdefault(morceau, {})
    global _config_dirty
    _config_dirty = True


_MIG_PRESETS = {"faible": 1, "moyen": 2, "fort": 3}

_MAP_NUKE = {"none": "aucun", "strip_roles": "retirer_roles",
             "kick": "expulser", "ban": "bannir"}
_MAP_BOTS = {"kick_bot": "expulser_bot", "strip_adder": "retirer_roles_ajouteur",
             "kick_adder": "expulser_ajouteur", "ban_adder": "bannir_ajouteur"}
_MAP_MSG = {"delete": "supprimer", "timeout": "mute", "warn": "avertir",
            "kick": "expulser", "ban": "bannir"}
_MAP_INVIT = {"allow_all": "autoriser", "own_only": "propre", "block_all": "bloquer"}
_MAP_LIEN = {"allow_all": "autoriser", "block_all": "bloquer_tous", "whitelist": "liste_blanche"}


def _mapper_actions_msg(actions: list) -> list:
    res = []
    for a in actions or []:
        if a in _MAP_MSG and _MAP_MSG[a] not in res:
            res.append(_MAP_MSG[a])
    return res or ["supprimer"]


def _recopier_ancien(ancien: dict, vers: dict) -> None:
    vers["actif"] = bool(ancien.get("enabled", True))
    preset = ancien.get("preset")
    vers["niveau"] = _MIG_PRESETS.get(preset, 2)

    vers["kick_blackliste"] = bool(ancien.get("blacklist_autokick", True))

    trusted = ancien.get("trusted", {}) or {}
    vers["exemptions"]["utilisateurs"] = list(trusted.get("users") or [])[:100]
    vers["exemptions"]["roles"] = list(trusted.get("roles") or [])[:100]
    vers["exemptions"]["salons"] = list(trusted.get("channels") or [])[:100]

    raid = ancien.get("raid", {}) or {}
    if raid.get("wave_members"):
        vers["anti_raid"]["vague_membres"] = raid["wave_members"]
    if raid.get("wave_window"):
        vers["anti_raid"]["vague_fenetre"] = raid["wave_window"]

    nk = ancien.get("nuke", {}) or {}
    if nk.get("punishment") in _MAP_NUKE:
        vers["anti_nuke"]["sanction"] = _MAP_NUKE[nk["punishment"]]
    if nk.get("punish_admins") is not None:
        vers["anti_nuke"]["punir_admins"] = bool(nk["punish_admins"])

    bots = ancien.get("bots", {}) or {}
    vers["anti_bot"]["bots_autorises"] = list(bots.get("allowed_bots") or [])[:100]
    vers["anti_bot"]["ajouteurs_autorises"] = list(bots.get("authorized_users") or [])[:100]
    vers["anti_bot"]["roles_ajouteurs_autorises"] = list(bots.get("authorized_roles") or [])[:100]
    vers["anti_bot"]["actions"] = [_MAP_BOTS[a] for a in bots.get("unauthorized_actions", [])
                                   if a in _MAP_BOTS][:4]

    sp = ancien.get("spam", {}) or {}
    vers["anti_spam"]["flood_messages"] = int(sp.get("msg_count") or vers["anti_spam"]["flood_messages"])
    vers["anti_spam"]["flood_fenetres"] = int(sp.get("msg_window") or vers["anti_spam"]["flood_fenetres"])
    vers["anti_spam"]["dup_messages"] = int(sp.get("dup_count") or vers["anti_spam"]["dup_messages"])
    vers["anti_spam"]["dup_fenetres"] = int(sp.get("dup_window") or vers["anti_spam"]["dup_fenetres"])
    vers["anti_spam"]["exempt_roles"] = list(sp.get("exempt_roles") or [])[:100]
    vers["anti_spam"]["exempt_salons"] = list(sp.get("exempt_channels") or [])[:100]
    vers["anti_spam"]["actions"] = _mapper_actions_msg(sp.get("actions"))
    vers["anti_spam"]["mute_minutes"] = int(sp.get("timeout_minutes") or 10)

    lk = ancien.get("links", {}) or {}
    vers["anti_lien"]["mode_invitation"] = _MAP_INVIT.get(lk.get("invite_mode"), "propre")
    vers["anti_lien"]["invitations_autorisees"] = list(lk.get("allowed_invites") or [])[:100]
    vers["anti_lien"]["mode_lien"] = _MAP_LIEN.get(lk.get("link_mode"), "autoriser")
    vers["anti_lien"]["domaines_autorises"] = list(lk.get("allowed_domains") or [])[:100]
    vers["anti_lien"]["exempt_salons"] = list(lk.get("allowed_channels") or [])[:100]
    vers["anti_lien"]["exempt_roles"] = list(lk.get("allowed_roles") or [])[:100]
    vers["anti_lien"]["actions"] = _mapper_actions_msg(lk.get("actions"))
    vers["anti_lien"]["mute_minutes"] = int(lk.get("timeout_minutes") or 10)

    mn = ancien.get("mentions", {}) or {}
    vers["anti_mention"]["max_utilisateurs"] = int(mn.get("max_user_mentions") or 5)
    vers["anti_mention"]["max_roles"] = int(mn.get("max_role_mentions") or 3)
    if mn.get("block_everyone") is not None:
        vers["anti_mention"]["everyone"] = bool(mn["block_everyone"])
    vers["anti_mention"]["exempt_salons"] = list(mn.get("allowed_channels") or [])[:100]
    vers["anti_mention"]["exempt_roles"] = list(mn.get("allowed_roles") or [])[:100]
    vers["anti_mention"]["actions"] = _mapper_actions_msg(mn.get("actions"))
    vers["anti_mention"]["mute_minutes"] = int(mn.get("timeout_minutes") or 10)

    if (ancien.get("lockdown", {}) or {}).get("enabled"):
        vers["niveau"] = 3


def migrer() -> int:
    if _config.get("_format") == VERSION_FORMAT:
        return 0

    ancien = _charger_json(ANCIEN_CONFIG)
    migres = 0
    for gid, ancien_conf in ancien.items():
        if not str(gid).isdigit() or not isinstance(ancien_conf, dict):
            continue
        cfg = config(int(gid))
        _recopier_ancien(ancien_conf, cfg)
        migres += 1

    _config["_format"] = VERSION_FORMAT
    global _config_dirty
    _config_dirty = True
    flush_all()
    print(f"🔁 Sécurité : migration terminée — {migres} serveur(s) importé(s).")
    return migres


def bloc_aucun() -> dict:
    return {"incidents": {}, "historique": [], "invitation": {},
            "verrouillage": {}, "derniers_alertes": {}}


def bloc_etat(gid: int) -> dict:
    blocs = _etat.setdefault("serveurs", {})
    bloc = blocs.setdefault(str(gid), json.loads(json.dumps(bloc_aucun())))
    _completer(bloc, bloc_aucun())
    return bloc


def etats() -> dict:
    return _etat


def mark_config():
    global _config_dirty
    _config_dirty = True


def mark_etat():
    global _etat_dirty
    _etat_dirty = True


def flush_config() -> bool:
    global _config_dirty
    with _LOCK:
        if _config_dirty:
            _ecrire_json(FICHIER_CONFIG, _config)
            _config_dirty = False
            return True
    return False


def flush_etat() -> bool:
    global _etat_dirty
    with _LOCK:
        if _etat_dirty:
            _ecrire_json(FICHIER_ETAT, _etat)
            _etat_dirty = False
            return True
    return False


def flush_all() -> list:
    ok = []
    try:
        if flush_config():
            ok.append("config")
    except Exception as e:
        print(f"⚠️ Sécurité : flush config en échec : {e}")
    try:
        if flush_etat():
            ok.append("etat")
    except Exception as e:
        print(f"⚠️ Sécurité : flush état en échec : {e}")
    return ok


def flush_securite() -> None:
    flush_all()


async def boucle_flush():
    import asyncio
    while True:
        await asyncio.sleep(2)
        try:
            flush_all()
        except Exception:
            traceback.print_exc()


def purger_serveur(gid: int) -> int:
    n = 0
    if str(gid) in _config:
        del _config[str(gid)]
        n += 1
    bloc = _etat.get("serveurs", {}).pop(str(gid), None)
    if bloc is not None:
        n += len(bloc.get("incidents", {})) + len(bloc.get("historique", []))
    mark_config()
    mark_etat()
    flush_all()
    return n


def purger_utilisateur(gid: int, uid: int) -> int:
    n = 0
    bloc = bloc_etat(gid)

    for _iid, inc in bloc.get("incidents", {}).items():
        for champ in ("responsable", "resolveur"):
            if inc.get(champ) == uid:
                inc[champ] = None
                n += 1
        if inc.get("auteur") == uid:
            inc["auteur"] = None
            inc["auteur_fiable"] = False
            n += 1

    chemins = ("exemptions.utilisateurs", "anti_bot.ajouteurs_autorises")
    for chemin in chemins:
        cible = get_param(gid, chemin)
        if isinstance(cible, list) and uid in cible:
            cible.remove(uid)
            n += 1
            set_param(gid, chemin, cible)

    mark_etat()
    mark_config()
    flush_all()
    return n


HISTO_MAX = 200


def ajouter_historique(gid: int, type_: str, texte: str, **extra) -> dict:
    entree = {"t": int(time.time()), "type": type_, "texte": texte}
    entree.update(extra)
    hist = bloc_etat(gid).setdefault("historique", [])
    hist.append(entree)
    bloc_etat(gid)["historique"] = hist[-HISTO_MAX:]
    mark_etat()
    return entree


def lire_historique(gid: int, limite: int = 15, type_: str = None) -> list:
    hist = bloc_etat(gid).get("historique", [])
    if type_:
        hist = [e for e in hist if e.get("type") == type_]
    return list(reversed(hist[-limite:]))

