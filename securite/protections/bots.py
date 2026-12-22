## By j6hf - bots.py
## Pas de betises avec mon bot

import time

import discord
from core import stockage as storage
from securite import actions, evenements, incidents, stockage

from securite.protections.membres import alertes_flag

_TTL_LOG = 30

_SEUIL_RAID_BOTS = 2
_FENETRE_RAID_BOTS = 600.0


async def _trouver_ajouteur(guild: discord.Guild, bot_member) -> tuple:
    try:
        async for entry in guild.audit_logs(
                limit=15, action=discord.AuditLogAction.bot_add):
            if entry.target_id == bot_member.id:
                uid = getattr(entry, "user_id", None)
                auteur = entry.user if isinstance(entry.user, discord.Member) \
                    else (guild.get_member(uid) if uid else None)
                return auteur, int(uid) if uid else None, bool(uid)
    except discord.Forbidden:
        return None, None, False
    except Exception:
        return None, None, False
    return None, None, False


def _ajouteur_autorise(conf: dict, auteur) -> tuple:
    if auteur is None:
        return False, "ajouteur non identifiable"
    ab = conf.get("anti_bot") or {}
    exemp = conf.get("exemptions") or {}

    if auteur.id == getattr(auteur.guild, "owner_id", None):
        return True, "propriétaire"
    if auteur.id in (exemp.get("utilisateurs") or []):
        return True, "exempté"
    roles_ids = {r.id for r in getattr(auteur, "roles", []) if r is not None}
    if roles_ids & set(exemp.get("roles") or []):
        return True, "rôle exempté"
    if auteur.id in (ab.get("ajouteurs_autorises") or []):
        return True, "ajouteur autorisé"
    if roles_ids & set(ab.get("roles_ajouteurs_autorises") or []):
        return True, "rôle ajouteur autorisé"
    try:
        if storage.est_whiteliste(auteur.guild.id, auteur.id):
            return True, "whitelisté du bot"
    except Exception:
        pass

    try:
        perms = getattr(auteur, "guild_permissions", None)
        if perms is not None and perms.administrator:
            return True, "administrateur du serveur"
        moi = getattr(auteur.guild, "me", None)
        if moi is not None and auteur.top_role > moi.top_role:
            return True, "au-dessus du bot en hiérarchie"
    except Exception:
        pass
    return False, "ajouteur hors autorisations configurées"


def _compter_bots_recents(gid: int) -> int:
    etat = stockage.bloc_etat(gid)
    recents = etat.setdefault("bots_recents_non_autorises", [])
    maintenant = time.time()
    try:
        recents[:] = [float(x) for x in recents
                      if maintenant - float(x) <= _FENETRE_RAID_BOTS]
    except Exception:
        recents = etat["bots_recents_non_autorises"] = []
    recents.append(maintenant)
    stockage.mark_etat()
    return len(recents)


async def traiter_bot_ajoute(bot, member) -> None:
    guild = member.guild
    gid = guild.id
    conf = stockage.config(gid)
    anti_bot = conf.get("anti_bot") or {}

    maintenant_autorise = member.id in (anti_bot.get("bots_autorises") or [])
    if maintenant_autorise:
        stockage.ajouter_historique(
            gid, "bot", f"Bot autorisé rejoint : {member}")
        return
    bypass_only = bool(anti_bot.get("bypass_only"))
    if not anti_bot.get("actif"):
        return
    if not conf.get("actif") and not bypass_only:
        return

    auteur, auteur_id, fiable = await _trouver_ajouteur(guild, member)

    if bypass_only:
        bypass = {str(uid) for uid in (anti_bot.get("ajouteurs_autorises") or [])}
        if auteur_id is not None and str(auteur_id) in bypass:
            stockage.ajouter_historique(
                gid, "bot",
                f"{member.name} rejoint par {getattr(auteur, 'name', '?')} "
                "(bypass) — autorisé.")
            return
        detail = f"{member.name} ajouté au serveur"
        if auteur is not None:
            detail += f" par {auteur.name} (hors bypass)"
        else:
            detail += " — ajouteur non identifiable"
        incident, ouverture = incidents.recenser(
            gid, "bot_ajoute",
            auteur_id=auteur_id if (fiable and auteur_id) else None,
            severite=evenements.SUSPECT,
            confiable=bool(fiable and auteur_id),
            fait=detail, ressource=f"bot {member.name} ({member.id})")
        try:
            await member.kick(
                reason="MonBot Anti-Bot : bot non autorisé ajouté au serveur"
            )
            resultat = {
                "fait": True, "ok": True,
                "detail": f"bot {member.name} expulsé",
            }
        except discord.Forbidden:
            resultat = {
                "fait": True, "ok": False,
                "detail": "expulsion du bot refusée (permissions ou hiérarchie)",
            }
        except discord.HTTPException as exc:
            resultat = {
                "fait": True, "ok": False,
                "detail": f"expulsion du bot en échec ({exc.status})",
            }
        incident["actions"] = (incident.get("actions") or []) + [resultat]
        stockage.mark_etat()
        stockage.ajouter_historique(
            gid, "bot", f"{member.name} : {resultat['detail']} (hors bypass).")
        await alertes_flag(bot, incident, ouverture)
        return

    realise, raison = _ajouteur_autorise(conf, auteur)
    if realise:
        stockage.ajouter_historique(
            gid, "bot",
            f"{member.name} rejoint par {getattr(auteur, 'name', '?')} "
            f"({raison}) — jamais alerté.")
        return

    detail = f"{member.name} ajouté au serveur"
    if auteur is not None:
        detail += f" par {auteur.name} ({raison})"
    elif fiable:
        detail += " par un membre parti (ajouteur dans les logs)"
    else:
        detail += " — ajouteur non identifiable (log d'audit absent)"

    critique = auteur is None
    incident, ouverture = incidents.recenser(
        gid, "bot_ajoute",
        auteur_id=auteur_id if (fiable and auteur_id) else None,
        severite=evenements.CRITIQUE if critique else evenements.SUSPECT,
        confiable=bool(fiable and auteur_id),
        fait=detail, ressource=f"bot {member.name} ({member.id})")

    cascade = []
    listes_actions = (anti_bot.get("actions") or [])
    for acte in listes_actions:
        raison_acte = "MonBot Sécurité : bot non autorisé ajouté au serveur"
        if acte == "expulser_bot":
            res = await actions.expulser_bot(guild, member, raison_acte, bot)
        elif acte == "retirer_roles_ajouteur":
            if auteur is None:
                res = {"fait": False, "ok": False,
                       "detail": "ajouteur inexistant — rôle non retiré"}
            else:
                res = await actions.retirer_roles_dangereux(
                    guild, auteur,
                    "MonBot Sécurité : bot non autorisé ajouté", bot)
        elif acte == "expulser_ajouteur":
            if auteur is None:
                res = {"fait": False, "ok": False,
                       "detail": "aucune expulsion — ajouteur non identifié"}
            else:
                res = await actions.expulser(
                    guild, auteur, "MonBot Sécurité : bot non autorisé ajouté",
                    bot)
        elif acte == "bannir_ajouteur":
            if auteur is None:
                res = {"fait": False, "ok": False,
                       "detail": "aucun bannissement — ajouteur non identifié"}
            else:
                res = await actions.bannir(
                    guild, auteur, "MonBot Sécurité : bot non autorisé ajouté",
                    bot)
        else:
            continue
        cascade.append(res)

    if cascade:
        incident["actions"] = (incident.get("actions") or []) + cascade[-8:]
        stockage.mark_etat()

    nb_recents = _compter_bots_recents(gid)
    raid = nb_recents >= _SEUIL_RAID_BOTS

    if raid and incident.get("severite") != evenements.CRITIQUE:
        incident["severite"] = evenements.CRITIQUE
        stockage.mark_etat()

    if not raid:
        stockage.ajouter_historique(
            gid, "bot",
            f"{member.name} : ajouts sous le seuil d'alerte "
            f"({nb_recents}/{_SEUIL_RAID_BOTS} dans la fenêtre — "
            "pas d'alerte anti-raid).")
        await alertes_flag(bot, incident, ouverture, alerte=False)
        return

    await alertes_flag(bot, incident, ouverture,
                       escalade=bool(incident.get("escalade_recente")))

