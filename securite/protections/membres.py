## By j6hf - membres.py
## Pas de betises avec mon bot

import time
from collections import deque

from core import stockage as storage
from securite import actions, evenements, incidents, niveaux, stockage

_MEM_VIE = 600


_mem = {}


def _bloc(gid: int) -> dict:
    if gid not in _mem:
        _mem[gid] = {"arrivees": deque(), "partis": deque()}
    return _mem[gid]


def _purger(bloc: dict, now: float) -> None:
    while bloc["arrivees"] and now - bloc["arrivees"][0][0] > _MEM_VIE:
        bloc["arrivees"].popleft()
    while bloc["partis"] and now - bloc["partis"][0][0] > _MEM_VIE:
        bloc["partis"].popleft()


async def traiter_arrivee(bot, member) -> None:
    guild = member.guild
    gid = guild.id
    conf = stockage.config(gid)

    if member.bot:
        from securite.protections import bots
        await bots.traiter_bot_ajoute(bot, member)
        return

    if not conf.get("actif"):
        return

    if actions.est_exempt(conf, member):
        return
    try:
        if storage.est_whiteliste(gid, member.id):
            return
    except Exception:
        pass

    ar = conf.get("anti_raid") or {}
    if not ar.get("actif"):
        return

    now = time.time()
    facteur = niveaux.facteur_seuils(conf)

    age_jours = 0
    try:
        age_jours = (now - member.created_at.timestamp()) / 86400
    except Exception:
        pass

    bloc = _bloc(gid)
    _purger(bloc, now)
    bloc["arrivees"].append((now, member.id, age_jours))

    fen = max(5, int(ar.get("vague_fenetre") or 20))
    vague_m = max(3, round((ar.get("vague_membres") or 8) * facteur))
    dans_fen = [(t, uid, age) for t, uid, age in bloc["arrivees"]
                if now - t <= fen]

    if len(dans_fen) >= vague_m:
        critique = len(dans_fen) >= vague_m * 2
        recents_jours = max(1, int(ar.get("comptes_recents_jours") or 7))
        comptes_min = max(3, round((ar.get("comptes_min") or 3) * facteur))
        nouveaux = [(t, uid) for t, uid, age in dans_fen
                    if age is not None and age <= recents_jours]
        vague_suspecte = (len(nouveaux) >= comptes_min
                          and len(nouveaux) * 2 >= len(dans_fen))
        raid_confirme = critique or vague_suspecte
        detail = (f"{len(dans_fen)} membres arrivés en {fen} s — "
                  f"seuils du niveau {conf.get('niveau', 2)} dépassés")
        if critique:
            detail += (f" (le double du seuil est atteint, "
                       f"{int(vague_m)} attendus)")
        if vague_suspecte:
            detail += (f" ({len(nouveaux)} comptes de moins de "
                       f"{recents_jours} jours)")
        severite = evenements.CRITIQUE if raid_confirme else evenements.SUSPECT

        incident, ouverture = incidents.recenser(
            gid, "raid_membres", auteur_id=None,
            severite=severite, confiable=False,
            fait=detail, ressource=f"{len(dans_fen)} nouvelles arrivées")

        if (raid_confirme
                and niveaux.infos(conf.get("niveau", 2))["renfort_auto"]
                and not conf.get("_renfort")):
            incidents.activer_renfort(gid)
            stockage.ajouter_historique(
                gid, "renfort",
                "Renfort temporaire activé "
                f"({incidents.RENFORT_MINUTES} min) — incident raid critique.")

        try:
            niv = int(conf.get("niveau", 2))
        except (TypeError, ValueError):
            niv = 2
        raison = "MonBot Sécurité : raid détecté (vague d'arrivées massive)"
        deja_traites = set(incident.get("sanctionnes") or [])
        action_permise = (niv < 3 or bool(ar.get("expulser_arrivants")))
        a_traiter = ([(t, uid) for t, uid in nouveaux
                      if uid not in deja_traites][:25]
                     if vague_suspecte and action_permise else [])
        if a_traiter:
            sanctionnes = 0
            for _t, uid in a_traiter:
                cible = guild.get_member(uid)
                if cible is None:
                    continue
                if niv >= 3 and ar.get("expulser_arrivants"):
                    res = await actions.expulser(guild, cible, raison, bot)
                elif niv < 3:
                    res = await actions.retirer_roles_dangereux(
                        guild, cible, raison, bot)
                else:
                    continue
                if res.get("ok"):
                    sanctionnes += 1
                incident.setdefault("sanctionnes", []).append(uid)
                incident.setdefault("actions", []).append(
                    {"fait": bool(res.get("ok")), "ok": bool(res.get("ok")),
                     "detail": res.get("detail", "action raid")})
            if sanctionnes:
                stockage.ajouter_historique(
                    gid, "sanction",
                    f"Raid ({len(dans_fen)} arrivées) : {sanctionnes} "
                    "arrivant(s) "
                    + ("expulsé(s)" if niv >= 3
                       else "avec rôles dangereux retirés"),
                    incident=incident["id"])
            incident["derniere_sanction_vague"] = now
            incident["sanctions_severite"] = severite
            stockage.mark_etat()

        await alertes_flag(bot, incident, ouverture,
                           escalade=bool(incident.get("escalade_recente")))
        return

    mini = max(3, round((ar.get("mini_vague_membres") or 5) * facteur))
    if len(dans_fen) >= mini:
        incident, _ouverture = incidents.recenser(
            gid, "mini_vague", auteur_id=None,
            severite=evenements.INFORMATIF, confiable=False,
            fait=f"{len(dans_fen)} arrivées en {fen} s "
                 f"(sous le seuil de {vague_m})")
        stockage.ajouter_historique(
            gid, "alerte", "Mini-vague notée (sous le seuil) — "
            "pas d'alerte envoyée pour un petit raid.",
            incident=incident["id"])
        return

    recents_jours = int(ar.get("comptes_recents_jours") or 7)
    comptes_min = max(2, round((ar.get("comptes_min") or 3) * facteur))
    n_recent = sum(1 for _t, _uid, age in dans_fen
                   if age is not None and age <= recents_jours)
    if n_recent >= comptes_min:
        incident, _ouverture = incidents.recenser(
            gid, "comptes_recents", auteur_id=None,
            severite=evenements.SUSPECT, confiable=False,
            fait=f"{n_recent} comptes de moins de {recents_jours} jours "
                 f"dans la fenêtre de {fen} s")
        stockage.ajouter_historique(
            gid, "alerte", f"{n_recent} comptes récents détectés — "
            "pas d'alerte envoyée (petit signe, sanctions non applicables "
            "aux arrivées isolées).",
            incident=incident["id"])


async def traiter_depart(bot, member) -> None:
    guild = getattr(member, "guild", None)
    if guild is None:
        return
    gid = guild.id
    conf = stockage.config(gid)
    ar = conf.get("anti_raid") or {}
    if not conf.get("actif") or not ar.get("actif"):
        return

    now = time.time()
    facteur = niveaux.facteur_seuils(conf)
    surveillance = int(ar.get("surveillance_secondes") or 300)

    bloc = _bloc(gid)
    _purger(bloc, now)
    arrive = any(uid == member.id and now - t <= surveillance
                 for t, uid, _age in bloc["arrivees"])
    if not arrive:
        return

    seuil = max(2, round((ar.get("seuil_depart_rapide") or 4) * facteur))
    bloc["partis"].append((now, member.id))

    recent = [t for t, _uid in bloc["partis"] if now - t <= 120]
    if len(recent) >= seuil:
        incident, _ouverture = incidents.recenser(
            gid, "depart_rapide", auteur_id=None,
            severite=evenements.SUSPECT, confiable=False,
            fait=f"{len(recent)} membres arrivés puis repartis "
                 f"en moins de {surveillance} s",
            ressource=f"{len(recent)} départs rapides")
        stockage.ajouter_historique(
            gid, "alerte", f"{len(recent)} départs rapides après arrivée — "
            "pas d'alerte envoyée (petit signe de spreading).",
            incident=incident["id"])


async def alertes_flag(bot, incident: dict, ouverture: bool,
                       escalade: bool = False, alerte: bool = True) -> None:
    from securite import alertes
    await alertes.notifier(bot, incident, ouverture=ouverture,
                           escalation=escalade, alerte=alerte)


def purger_memoire() -> None:
    now = time.time()
    for gid in list(_mem):
        bloc = _mem[gid]
        _purger(bloc, now)
        if not bloc["arrivees"] and not bloc["partis"]:
            del _mem[gid]


def purger_serveur(gid: int) -> None:
    _mem.pop(gid, None)

