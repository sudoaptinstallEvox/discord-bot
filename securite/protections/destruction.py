## By j6hf - destruction.py
## Pas de betises avec mon bot

import time

import discord
from core import stockage as storage
from securite import actions, evenements, incidents, niveaux, stockage

from securite.protections.membres import alertes_flag


ACTION_MAP = {
    "channel_delete": "salon_supprime",
    "channel_create": "salon_cree",
    "channel_update": "salon_modifie",
    "overwrite_create": "permissions",
    "overwrite_update": "permissions",
    "overwrite_delete": "permissions",
    "role_delete": "role_supprime",
    "role_create": "role_cree",
    "role_update": "role_modifie",
    "webhook_create": "webhook",
    "webhook_delete": "webhook",
    "emoji_delete": "emoji_supprime",
    "guild_update": "serveur",
    "ban": "bannissement",
    "kick": "expulsion",
}

FAMILIE_POIDS = {
    "salon_supprime": 2, "role_supprime": 2, "emoji_supprime": 2,
    "webhook": 2, "bannissement": 2,
    "expulsion": 1, "salon_cree": 1, "salon_modifie": 1,
    "role_cree": 1, "role_modifie": 1, "permissions": 1, "serveur": 1,
}

FAMILIE_TYPE = {
    "salon_supprime": "destruction_serveur",
    "role_supprime": "destruction_serveur",
    "emoji_supprime": "destruction_serveur",
    "bannissement": "destruction_serveur",
    "expulsion": "destruction_serveur",
    "salon_cree": "creation_massive",
    "role_cree": "creation_massive",
    "salon_modifie": "modifications_repetees",
    "role_modifie": "modifications_repetees",
    "permissions": "modifications_repetees",
    "serveur": "modifications_repetees",
}

_TAILLE_MEM = 240


_mem = {}
_SANCTIONS_RECENTES = {}


def _bloc(gid: int) -> list:
    return _mem.setdefault(gid, [])


def _purger(gid: int, now: float) -> list:
    vivants = [x for x in _bloc(gid) if now - x[0] <= 300]
    if len(vivants) > _TAILLE_MEM:
        vivants = vivants[-_TAILLE_MEM:]
    _mem[gid] = vivants
    return vivants


def _couleur_severite(grav: int) -> str:
    if grav >= 3:
        return evenements.CRITIQUE
    if grav <= 1:
        return evenements.INFORMATIF
    return evenements.SUSPECT


async def traiter_audit_log(bot, entry) -> None:
    guild = getattr(entry, "guild", None)
    if guild is None:
        return
    conf = stockage.config(guild.id)
    if not conf.get("actif"):
        return

    action_nom = getattr(entry.action, "name", "")
    famille = ACTION_MAP.get(action_nom)
    if famille is None:
        return

    anti_nuke = conf.get("anti_nuke") or {}
    anti_webhook = conf.get("anti_webhook") or {}
    raid = conf.get("anti_raid") or {}
    if famille == "webhook":
        if not anti_webhook.get("actif"):
            return
    elif not raid.get("actif", True):
        return

    auteur_id = getattr(entry, "user_id", None)
    auteur_id = int(auteur_id) if auteur_id else None
    auteur_membre = entry.user if isinstance(entry.user, discord.Member) \
        else (guild.get_member(auteur_id) if auteur_id else None)

    if auteur_id and bot.user and auteur_id == bot.user.id:
        return
    if auteur_membre is not None:
        if actions.est_exempt(conf, auteur_membre):
            return
        try:
            if storage.est_whiteliste(guild.id, auteur_id):
                return
        except Exception:
            pass

    now = time.time()
    facteur = niveaux.facteur_seuils(conf)

    cible = getattr(entry, "target", None)
    nom_cible = getattr(cible, "name", None) if cible is not None else None
    if nom_cible is None:
        tgt_id = getattr(entry, "target_id", None)
        nom_cible = f"id {tgt_id}" if tgt_id else "inconnue"
    ressource = str(nom_cible)[:100]

    if famille == "webhook":
        if action_nom == "webhook_create":
            tol, fen, grav = anti_webhook.get("seuil_creation") or (2, 10, 3)
            tol = anti_webhook.get("seuil_creation_tol", tol)
            fen = anti_webhook.get("seuil_creation_fen", fen)
        else:
            tol, fen, grav = anti_webhook.get("seuil_suppression") or (4, 30, 2)
            tol = anti_webhook.get("seuil_suppression_tol", tol)
    else:
        grille = anti_nuke.get("seuils") or {}
        if famille not in grille:
            return
        tol, fen, grav = grille[famille]
    try:
        tol, fen, grav = int(tol), int(fen), int(grav)
    except Exception:
        return
    tol = max(1, int(round(tol * facteur)))
    if famille == "salon_cree":
        tol = max(8, tol)
    fen = max(3, fen)

    bloc = _purger(guild.id, now)
    n_famille = sum(1 for t, a_id, fam, _p, _r in bloc
                    if a_id == (auteur_id or 0) and fam == famille
                    and now - t <= fen)

    poid = FAMILIE_POIDS.get(famille, 1)

    combo_fen = max(10, int((anti_nuke.get("combo_fenetre") or 60)))
    combo_poids = sum(p for t, a_id, _f, p, _r in bloc
                      if a_id == (auteur_id or 0) and now - t <= combo_fen)
    combo = bool(anti_nuke.get("combo_actif")) and auteur_id is not None \
        and (combo_poids + poid) >= int(anti_nuke.get("combo_seuil") or 10)

    alerte_envoyee = False
    if n_famille + 1 > tol or combo:
        if famille == "webhook":
            type_incident = ("webhook_suspect" if action_nom == "webhook_create"
                             else "destruction_serveur")
        else:
            type_incident = FAMILIE_TYPE.get(famille, "modifications_repetees")

        detail = f"{n_famille + 1} {famille.replace('_', ' ')} en {fen} s"
        if combo:
            detail += (f" — combo destructif : poids total "
                       f"{combo_poids + poid} en {combo_fen} s")

        severite = evenements.CRITIQUE if combo else _couleur_severite(grav)
        incident, ouverture = incidents.recenser(
            guild.id, type_incident,
            auteur_id=auteur_id if auteur_id else None,
            severite=severite, confiable=bool(auteur_id),
            fait=detail, ressource=ressource)

        ressources = incident.get("ressources") or []
        if ressource not in ressources:
            incident["ressources"] = (ressources + [ressource])[-12:]

        if combo or incident.get("severite") == evenements.CRITIQUE:
            await _sanctionner(bot, guild, conf, auteur_id, auteur_membre,
                               incident)
            if combo and niveaux.infos(conf.get("niveau", 2))["renfort_auto"] \
                    and not conf.get("_renfort"):
                incidents.activer_renfort(guild.id)
                stockage.ajouter_historique(
                    guild.id, "renfort",
                    "Renfort temporaire activé "
                    f"({incidents.RENFORT_MINUTES} min) — combo destructif.")

        if famille == "webhook" and action_nom == "webhook_create" \
                and (anti_webhook.get("supprimer_suspects")
                     or anti_webhook.get("surveillance")) \
                and int(conf.get("niveau", 2)) >= 2:
            await _webhooks_suspects(
                guild, auteur_id, now, fen,
                supprimer=bool(anti_webhook.get("supprimer_suspects")))

        await alertes_flag(bot, incident, ouverture,
                           escalade=bool(incident.get("escalade_recente")))
        alerte_envoyee = True

    bloc.append((now, auteur_id or 0, famille, poid, ressource))
    if alerte_envoyee:
        stockage.flush_etat()


async def _webhooks_suspects(guild: discord.Guild, auteur_id: int,
                             now: float, fen: int,
                             supprimer: bool = True) -> None:
    if not auteur_id:
        return
    moi = guild.me
    if moi is None or not moi.guild_permissions.manage_webhooks:
        return
    try:
        webhooks = await guild.webhooks()
    except Exception:
        return
    for wb in webhooks:
        if getattr(wb, "user_id", None) != auteur_id:
            continue
        try:
            cree_a = discord.utils.snowflake_time(wb.id).timestamp()
        except Exception:
            continue
        if now - cree_a <= min(fen, 300):
            if supprimer:
                res = await actions.supprimer_webhook(
                    wb, "MonBot Sécurité : webhook suspect dans un incident")
                stockage.ajouter_historique(
                    guild.id, "webhook",
                    f"Webhook suspect supprimé : {getattr(wb, 'name', wb.id)}"
                    f" → {res['detail']}", ok=res["ok"])
            else:
                stockage.ajouter_historique(
                    guild.id, "webhook",
                    f"Webhook suspect SIGNALÉ (surveillance, non supprimé) : "
                    f"{getattr(wb, 'name', wb.id)}")


def _deja_sanctionne(gid: int, uid: int, now: float, fen: int) -> bool:
    dernier = _SANCTIONS_RECENTES.get((gid, uid), 0)
    if now - dernier < fen:
        return True
    _SANCTIONS_RECENTES[(gid, uid)] = now
    return False


def purger_memoire() -> None:
    now = time.time()
    for gid in list(_mem):
        vivants = [x for x in _mem[gid] if now - x[0] <= 300]
        if vivants:
            _mem[gid] = vivants
        else:
            del _mem[gid]
    for cle in list(_SANCTIONS_RECENTES):
        if now - _SANCTIONS_RECENTES[cle] > 300:
            del _SANCTIONS_RECENTES[cle]


def purger_serveur(gid: int) -> None:
    _mem.pop(gid, None)
    for cle in list(_SANCTIONS_RECENTES):
        if cle[0] == gid:
            del _SANCTIONS_RECENTES[cle]


async def _sanctionner(bot, guild: discord.Guild, conf: dict,
                       auteur_id: int, auteur_membre, incident: dict) -> None:
    ar = conf.get("anti_raid") or {}
    nuke = conf.get("anti_nuke") or {}
    try:
        niveau_n = int(conf.get("niveau", 2))
    except (TypeError, ValueError):
        niveau_n = 2
    sanction = (nuke.get("sanction") or ar.get("sanction")
                or ("expulser" if niveau_n >= 3 else "retirer_roles"))
    if sanction in ("", "aucun", None):
        return

    if auteur_id is None or _deja_sanctionne(
            guild.id, auteur_id, time.time(),
            max(10, int(nuke.get("combo_fenetre") or 60))):
        return

    if auteur_membre is None:
        incident.setdefault("actions", []).append(
            {"fait": False, "ok": False,
             "detail": "auteur absent du serveur — sanction impossible"
                       " (identification restée fiable : voir logs)"})
        stockage.mark_etat()
        return

    if not nuke.get("punir_admins") \
            and auteur_membre.guild_permissions.administrator:
        incident.setdefault("actions", []).append(
            {"fait": False, "ok": False,
             "detail": "auteur administrateur — sanction désactivée "
                       "par la configuration (punir_admins)"})
        stockage.mark_etat()
        return

    raison = "MonBot Sécurité : comportement destructif envers le serveur"
    if sanction == "retirer_roles":
        res = await actions.retirer_roles_dangereux(guild, auteur_membre,
                                                    raison, bot)
    elif sanction == "expulser":
        res = await actions.expulser(guild, auteur_membre, raison, bot)
    elif sanction == "bannir":
        res = await actions.bannir(guild, auteur_membre, raison, bot)
    else:
        return

    incident["actions"] = (incident.get("actions") or []) + [res]
    stockage.mark_etat()
    stockage.ajouter_historique(
        guild.id, "sanction",
        f"Sanction anti-nuke ({sanction}) pour <@{auteur_id}> : {res['detail']}",
        user_id=auteur_id, ok=res["ok"])

