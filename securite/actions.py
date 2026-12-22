## By j6hf - actions.py
## Pas de betises avec mon bot

import datetime

import discord
from core.erreurs import message_erreur


_PERMISSIONS_DANGEREUSES = (
    discord.Permissions(administrator=True)
    | discord.Permissions(manage_guild=True, manage_channels=True)
    | discord.Permissions(manage_roles=True, manage_webhooks=True)
    | discord.Permissions(ban_members=True, kick_members=True)
)


def est_exempt(conf: dict, member) -> bool:
    if member is None:
        return False
    try:
        gb = (conf.get("anti_bot") or {}).get("bots_autorises") or []
        if getattr(member, "bot", False) and member.id in gb:
            return True
        exemp = conf.get("exemptions") or {}
        if member.id in (exemp.get("utilisateurs") or []):
            return True
        roles_ids = {r.id for r in getattr(member, "roles", []) if r is not None}
        if roles_ids & set(exemp.get("roles") or []):
            return True
    except Exception:
        pass
    return False


_PERMISSIONS_PAR_ACTION = {
    "mute": discord.Permissions(moderate_members=True),
    "expulser": discord.Permissions(kick_members=True),
    "expulser_bot": discord.Permissions(kick_members=True),
    "bannir": discord.Permissions(ban_members=True),
    "strip_roles": discord.Permissions(manage_roles=True),
    "supprimer": discord.Permissions(manage_messages=True),
}
_LIBELLES_PAR_ACTION = {
    "mute": "Modérer les membres",
    "expulser": "Expulser des membres",
    "expulser_bot": "Expulser des membres",
    "bannir": "Bannir des membres",
    "strip_roles": "Gérer les rôles",
    "supprimer": "Gérer les messages",
}
_PERM_DEFAUT = discord.Permissions(moderate_members=True)
_LIBELLE_DEFAUT = "Modérer les membres"


def peut_agir(bot, cible, action: str = "") -> tuple:
    g = getattr(cible, "guild", None)
    if g is None:
        return False, "cible hors serveur"
    try:
        if isinstance(cible, discord.Member) and cible.id == g.owner_id:
            return False, "propriétaire du serveur"
        if getattr(bot, "user", None) is not None and cible.id == bot.user.id:
            return False, "le bot lui-même"

        moi = g.me
        if isinstance(cible, discord.Member):
            perm = _PERMISSIONS_PAR_ACTION.get(action, _PERM_DEFAUT)
            libelle = _LIBELLES_PAR_ACTION.get(action, _LIBELLE_DEFAUT)
            if moi is None or not (moi.guild_permissions & perm):
                return False, f"permission « {libelle} » manquante"
            if moi.top_role <= cible.top_role:
                return False, "hiérarchie : rôle de la cible égal ou supérieur"
    except Exception as e:
        return False, f"vérification hiérarchie en échec : {message_erreur(e)}"
    return True, ""


def autorisation_auto(conf: dict, action: str) -> tuple:
    from securite import niveaux
    if niveaux.action_auto_permise(conf, action):
        return True, ""
    return False, f"action « {action} » non permise au niveau {conf.get('niveau', 2)}"


def _verifier(bot, conf, cible, action: str) -> tuple:
    if est_exempt(conf, cible):
        return False, "cible exemptée"
    ok, raison = autorisation_auto(conf, action)
    if not ok:
        return False, raison
    ok, raison = peut_agir(bot, cible, action)
    if not ok:
        return False, raison
    return True, ""


def _resultat(fait: bool, ok: bool, detail: str) -> dict:
    return {"fait": fait, "ok": ok, "detail": detail}


async def appliquer_message_actions(bot, conf: dict, message: discord.Message,
                                    liste_actions: list, *, raison: str,
                                    mute_minutes: int = 10,
                                    cascade: list = None) -> list:
    results = cascade if cascade is not None else []

    member = message.author if isinstance(message.author, discord.Member) else None

    for action in liste_actions or []:
        if action == "supprimer":
            ok, refus = peut_agir(bot, member, "supprimer")
            if not ok:
                results.append(_resultat(False, False, refus))
                continue
            results.append(await supprimer_message(message, raison))

        elif action == "mute":
            if member is None:
                continue
            results.append(await timeout_serv(
                message.guild, member, mute_minutes, raison, bot))

        elif action == "avertir":
            results.append(_resultat(True, True, "auteur signalé à l'incident"))

    return results


async def supprimer_message(message: discord.Message, raison: str) -> dict:
    try:
        await message.delete()
        return _resultat(True, True, "message supprimé")
    except discord.NotFound:
        return _resultat(True, True, "message déjà supprimé")
    except discord.Forbidden:
        return _resultat(True, False, "suppression refusée (permissions du salon)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"suppression en échec ({e.status})")


async def timeout_serv(guild: discord.Guild, member: discord.Member,
                       minutes: int, raison: str, bot) -> dict:
    ok, refus = _verifier(bot, conf_de(guild), member, "mute")
    if not ok:
        return _resultat(False, False, refus)
    minutes = max(1, min(int(minutes or 10), 40320))
    try:
        await member.timeout(
            datetime.timedelta(minutes=minutes), reason=raison)
        return _resultat(True, True, f"mute {minutes} min appliqué")
    except discord.Forbidden:
        return _resultat(True, False, "mute refusé (permissions)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"mute en échec ({e.status})")


async def expulser(guild: discord.Guild, member: discord.Member,
                   raison: str, bot) -> dict:
    ok, refus = _verifier(bot, conf_de(guild), member, "expulser")
    if not ok:
        return _resultat(False, False, refus)
    try:
        await member.kick(reason=raison)
        return _resultat(True, True, f"auteur expulsé ({member.name})")
    except discord.Forbidden:
        return _resultat(True, False, "expulsion refusée (permissions ou hiérarchie)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"expulsion en échec ({e.status})")


async def bannir(guild: discord.Guild, member: discord.Member,
                 raison: str, bot) -> dict:
    ok, refus = _verifier(bot, conf_de(guild), member, "bannir")
    if not ok:
        return _resultat(False, False, refus)
    try:
        await member.ban(reason=raison, delete_message_seconds=0)
        return _resultat(True, True, f"auteur banni ({member.name})")
    except discord.Forbidden:
        return _resultat(True, False, "bannissement refusé (permissions ou hiérarchie)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"bannissement en échec ({e.status})")


async def retirer_roles_dangereux(guild: discord.Guild, member: discord.Member,
                                  raison: str, bot) -> dict:
    ok, refus = _verifier(bot, conf_de(guild), member, "strip_roles")
    if not ok:
        return _resultat(False, False, refus)

    moi = guild.me
    retires, echecs = [], []
    for role in list(member.roles):
        if role.is_default() or role.managed or role >= moi.top_role:
            continue
        if role.permissions & _PERMISSIONS_DANGEREUSES:
            try:
                await member.remove_roles(role, reason=raison)
                retires.append(role.name)
            except (discord.Forbidden, discord.HTTPException):
                echecs.append(role.name)

    if retires:
        detail = "rôles dangereux retirés : " + ", ".join(retires)
        if echecs:
            detail += f" (échecs : {', '.join(echecs)})"
        return _resultat(True, True, detail)
    if echecs:
        return _resultat(True, False, "retrait de rôles refusé (permissions)")
    return _resultat(True, True, "aucun rôle dangereux à retirer")


async def supprimer_webhook(webhook, raison: str) -> dict:
    try:
        await webhook.delete(reason=raison)
        return _resultat(True, True, f"webhook supprimé ({getattr(webhook, 'name', '?')})")
    except discord.NotFound:
        return _resultat(True, True, "webhook déjà supprimé")
    except discord.Forbidden:
        return _resultat(True, False, "suppression de webhook refusée (permissions)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"suppression de webhook en échec ({e.status})")


async def expulser_bot(guild: discord.Guild, bot_membre: discord.Member,
                       raison: str, bot) -> dict:
    ok, refus = _verifier(bot, conf_de(guild), bot_membre, "expulser_bot")
    if not ok:
        return _resultat(False, False, refus)
    try:
        await bot_membre.kick(reason=raison)
        return _resultat(True, True, f"bot {bot_membre.name} expulsé")
    except discord.Forbidden:
        return _resultat(True, False, "expulsion du bot refusée (permissions)")
    except discord.HTTPException as e:
        return _resultat(True, False, f"expulsion du bot en échec ({e.status})")


def conf_de(guild: discord.Guild) -> dict:
    from securite import stockage
    return stockage.config(guild.id)


def resume_actions(results: list) -> list:
    lignes = []
    for r in results or []:
        if not isinstance(r, dict) or not r.get("fait"):
            continue
        signe = "✓" if r.get("ok") else "✗"
        lignes.append(f"{signe} {r.get('detail', 'action')}")
    return lignes

