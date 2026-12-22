## By j6hf - proprietaire_bot.py
## Pas de betises avec mon bot

import asyncio
import logging
import os
import re
import unicodedata

import discord
from core import ui
from core.configuration_globale import ACTIVITY_CONFIG, FOUNDER_CONFIG
from discord.ext import commands, tasks

from core.stockage import owner_data, sauvegarder_json, OWNER_DATA_FILE


def _env_int(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom) or defaut)
    except Exception:
        return defaut

_FONDATEURS = FOUNDER_CONFIG["userid"]
OWNERS_PRINCIPAUX = _FONDATEURS[:1]
AUTRES_OWNERS = _FONDATEURS[1:]
LOGGER = logging.getLogger("mybot.owner")

BLACKLIST_USERS_CHANNEL_ID = _env_int("BLACKLIST_USERS_CHANNEL_ID", 0)
BLACKLIST_SERVERS_CHANNEL_ID = _env_int("BLACKLIST_SERVERS_CHANNEL_ID", 0)

OWNER_LOGS_CHANNEL_ID = _env_int("OWNER_LOGS_CHANNEL_ID", 0)

MAINTENANCE_CHANNEL_ID = _env_int("MAINTENANCE_CHANNEL_ID", 0)
RESTART_LOG_CHANNEL_ID = _env_int("RESTART_LOG_CHANNEL_ID", 0)
GUILD_LOG_CHANNEL_ID = _env_int("GUILD_LOG_CHANNEL_ID", 0)

SUPPORT_SERVER_LINK = ACTIVITY_CONFIG["support_server"]

SUPPORT_GUILD_ID = int(ACTIVITY_CONFIG["support_guild_id"])

owner_data.setdefault("blacklist_users", {})
owner_data.setdefault("blacklist_servers", {})
owner_data.setdefault("maintenance", False)
owner_data.setdefault("historique_utilisateurs", {})
owner_data.setdefault("historique_serveurs", {})


def sauvegarder_owner_data():
    sauvegarder_json(OWNER_DATA_FILE, owner_data)


NOM_ROLE_OWNER = "Owner MonBot"
NOM_ROLE_OWNER_PRECEDENT = "Owner MyBot"

_locks_roles = {}


def _lock_role(guild_id: int):
    lock = _locks_roles.get(guild_id)
    if lock is None:
        lock = _locks_roles[guild_id] = asyncio.Lock()
    return lock


def _set_role_owner(guild_id: int, role_id) -> None:
    try:
        from cogs.permissions import set_role_owner
        set_role_owner(guild_id, role_id)
    except Exception:
        pass


async def _resoudre_role_owner(guild):
    try:
        from cogs.permissions import get_role_owner
    except Exception:
        return None

    rid = None
    try:
        rid = get_role_owner(guild.id)
    except Exception:
        rid = None

    if rid:
        try:
            role = guild.get_role(int(rid))
        except Exception:
            role = None
        if role is not None:
            return role
        _set_role_owner(guild.id, None)

    correspondants = [
        r for r in getattr(guild, "roles", []) or []
        if getattr(r, "name", None) in (
                NOM_ROLE_OWNER, NOM_ROLE_OWNER_PRECEDENT)
        and not r.is_default()
        and not getattr(r, "managed", False)
    ]

    if not correspondants:
        return None

    correspondants.sort(
        key=lambda r: (bool(getattr(getattr(r, "permissions", None), "administrator", False)),
                        getattr(r, "position", 0)),
        reverse=True)
    return correspondants[0]


def est_owner_bot(user_id: int) -> bool:
    try:
        return int(user_id) in _FONDATEURS
    except (TypeError, ValueError):
        return False


def _groupes_proprietaires(guilds) -> dict:
    proprietaires = {}
    for guild in guilds:
        try:
            owner_id = int(guild.owner_id)
        except (AttributeError, TypeError, ValueError):
            continue
        entree = proprietaires.setdefault(owner_id, [])
        entree.append(guild.name)
    return proprietaires


async def _diffuser_aux_proprietaires(bot, embed, *, mention: bool = False) -> tuple:
    proprietaires = _groupes_proprietaires(bot.guilds)
    envoyes = 0
    echecs = 0
    for index, (owner_id, serveurs) in enumerate(proprietaires.items()):
        if index:
            await asyncio.sleep(1.0)
        destinataire = bot.get_user(owner_id)
        try:
            if destinataire is None:
                destinataire = await bot.fetch_user(owner_id)
            contenu = (
                f"{destinataire.mention}\n"
                f"MonBot est présent sur {len(serveurs)} de vos serveurs."
                if mention else None
            )
            autorisations = (
                discord.AllowedMentions(users=[destinataire], roles=False,
                                        everyone=False, replied_user=False)
                if mention else discord.AllowedMentions.none()
            )
            await destinataire.send(
                content=contenu, embed=embed, allowed_mentions=autorisations
            )
            envoyes += 1
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            echecs += 1
            LOGGER.warning("MP d'annonce impossible pour le propriétaire %s", owner_id)
        except Exception:
            echecs += 1
            LOGGER.exception("Erreur lors de l'envoi au propriétaire %s", owner_id)
    return envoyes, echecs


def ajouter_historique_utilisateur(user_id: int, action: str, detail, owner_id: int):
    owner_data["historique_utilisateurs"].setdefault(str(user_id), []).append({
        "action": action,
        "detail": detail,
        "owner_id": owner_id,
        "date": discord.utils.utcnow().timestamp()
    })


def ajouter_historique_serveur(guild_id: int, action: str, detail, owner_id: int):
    owner_data["historique_serveurs"].setdefault(str(guild_id), []).append({
        "action": action,
        "detail": detail,
        "owner_id": owner_id,
        "date": discord.utils.utcnow().timestamp()
    })


def build_historique_embed(titre: str, entrees: list):

    if not entrees:
        return None

    lignes = []

    for e in entrees[-25:]:
        ligne = f"• <t:{int(e['date'])}:f> — **{e['action']}** par <@{e['owner_id']}>"
        if e.get("detail"):
            ligne += f" — {e['detail']}"
        lignes.append(ligne)

    return ui.embed(titre, "\n".join(lignes))


def autokick_blacklist_actif(guild_id: int) -> bool:
    try:
        from securite.stockage import get_param
        return bool(get_param(guild_id, "kick_blackliste", True))
    except Exception:
        return False


async def log_blacklist(bot: commands.Bot, embed: discord.Embed, serveur: bool = False):
    salon = bot.get_channel(BLACKLIST_SERVERS_CHANNEL_ID if serveur else BLACKLIST_USERS_CHANNEL_ID)

    if salon is None:
        return

    try:
        await salon.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        pass


async def log_owner(bot: commands.Bot, embed: discord.Embed):
    salon = bot.get_channel(OWNER_LOGS_CHANNEL_ID)

    if salon is None:
        return

    try:
        await salon.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        pass


MOTS_PIEGE = (
    "honey", "pot de miel", "potdemiel", "pot-de-miel", "piege", "trap", "bait",
    "leurre", "appat", "ne pas", "ne-pas", "ne_pas", "nepas", "ecrire", "do not",
    "do-not", "donot", "dont", "don't", "interdit", "forbidden", "banni", "autoban",
    "auto-ban", "auto ban", "ban auto", "ban automatique", "ne rien", "ne-rien",
    "ne parlez", "ne parle", "no talk", "no-talk", "no write", "no-write", "nowrite",
    "fake", "test", "secret", "scam", "bot trap", "anti-bot", "anti bot", "antibot",
    "anti-raid", "anti raid", "antiraid", "sanction", "kick auto", "danger",
)

SALONS_PREFERES = (
    "general", "chat", "discussion", "discu", "bienvenue", "welcome", "accueil",
    "annonce", "annonces", "staff", "admin", "moderation", "mod", "bot", "commande",
)


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return texte.lower()


def texte_suspect(texte: str) -> bool:
    texte = normaliser(texte)
    return any(mot in texte for mot in MOTS_PIEGE)


def salon_suspect(salon: discord.TextChannel) -> bool:
    if texte_suspect(salon.name) or texte_suspect(salon.topic or ""):
        return True
    if salon.category is not None and texte_suspect(salon.category.name):
        return True
    return False


async def historique_suspect(salon: discord.TextChannel) -> bool:
    try:
        async for msg in salon.history(limit=8):
            morceaux = [msg.content or ""]
            for e in msg.embeds:
                morceaux += [e.title or "", e.description or ""]
            if texte_suspect(" ".join(morceaux)):
                return True
    except (discord.Forbidden, discord.HTTPException):
        return True
    return False


async def trouver_salon_sur(guild: discord.Guild):
    candidats = []

    for salon in guild.text_channels:
        perms = salon.permissions_for(guild.me)
        if not (perms.view_channel and perms.send_messages and perms.embed_links):
            continue
        if salon_suspect(salon):
            continue
        candidats.append(salon)

    def priorite(salon):
        nom = normaliser(salon.name)
        if salon == guild.system_channel:
            rang = 0
        elif any(h in nom for h in SALONS_PREFERES):
            rang = 1
        else:
            rang = 2
        return (rang, salon.position)

    candidats.sort(key=priorite)

    for salon in candidats[:10]:
        if not await historique_suspect(salon):
            return salon

    return None


def embed_message_serveur_blackliste() -> discord.Embed:
    texte = (
        "Votre serveur a été **blacklisté** de **MonBot**.\n\n"
        "Si vous souhaitez pouvoir réutiliser le bot, merci de rejoindre le "
        "**serveur support**"
    )
    texte += f" : {SUPPORT_SERVER_LINK}" if SUPPORT_SERVER_LINK else "."

    return ui.embed(
        title="🚫 Serveur blacklisté",
        description=texte,
        color=0xE03B3B,
        timestamp=discord.utils.utcnow()
    )


async def notifier_serveur_blackliste(guild: discord.Guild) -> str:
    embed = embed_message_serveur_blackliste()
    kwargs = {"embed": embed}

    if SUPPORT_SERVER_LINK:
        vue = discord.ui.View()
        vue.add_item(discord.ui.Button(label="Serveur support", emoji=ui.icone("link"), url=SUPPORT_SERVER_LINK))
        kwargs["view"] = vue

    salon = await trouver_salon_sur(guild)

    if salon is not None:
        try:
            await salon.send(**kwargs)
            return f"Message envoyé dans #{salon.name}"
        except (discord.Forbidden, discord.HTTPException):
            pass

    try:
        proprio = guild.owner or await guild.fetch_member(guild.owner_id)
        await proprio.send(**kwargs)
        return "Aucun salon sûr trouvé → MP envoyé au propriétaire"
    except (discord.Forbidden, discord.HTTPException, AttributeError):
        return "Aucun salon sûr trouvé et MP au propriétaire impossible → aucun message envoyé"


async def obtenir_lien_support(bot: commands.Bot):
    guild = bot.get_guild(SUPPORT_GUILD_ID)
    if guild is None:
        return None

    code = owner_data.get("support_invite_code")
    if code:
        try:
            invites = await guild.invites()
            if any(i.code == code for i in invites):
                return f"https://discord.gg/{code}"
        except (discord.Forbidden, discord.HTTPException):
            return f"https://discord.gg/{code}"

    salons = [guild.system_channel] if guild.system_channel else []
    salons += [c for c in guild.text_channels if c not in salons]

    for salon in salons:
        if not salon.permissions_for(guild.me).create_instant_invite:
            continue
        try:
            invite = await salon.create_invite(
                max_age=0, max_uses=0, unique=False,
                reason="Invitation permanente pour les utilisateurs blacklistés"
            )
        except (discord.Forbidden, discord.HTTPException):
            continue
        owner_data["support_invite_code"] = invite.code
        sauvegarder_owner_data()
        return invite.url

    return None


async def prevenir_utilisateur_blackliste(bot: commands.Bot, user, raison: str) -> bool:
    lien = await obtenir_lien_support(bot)

    texte = (
        "Tu as été **blacklisté** de **MonBot**.\n"
        f"**Raison :** {raison}\n\n"
        "Si tu souhaites être **unblacklist**, tu peux rejoindre le serveur support"
    )
    texte += f" avec ce lien : {lien}" if lien else "."

    embed = ui.embed(
        title="🚫 Tu es blacklisté",
        description=texte,
        color=0xE03B3B,
        timestamp=discord.utils.utcnow()
    )
    kwargs = {"embed": embed}
    if lien:
        vue = discord.ui.View()
        vue.add_item(discord.ui.Button(label="Serveur support", emoji=ui.icone("link"), url=lien))
        kwargs["view"] = vue

    try:
        await user.send(**kwargs)
        return True
    except (discord.Forbidden, discord.HTTPException):
        return False


def embed_blacklist_user(cible, owner, raison: str, serveurs_expulse: list, preuves: list = None) -> discord.Embed:
    embed = ui.embed(
        title="🚫 BLACKLIST — Utilisateur ajouté",
        description="Ce compte a été ajouté à la blacklist et ne pourra plus utiliser le bot.",
        color=0xE03B3B,
        timestamp=discord.utils.utcnow()
    )
    embed.set_thumbnail(url=cible.display_avatar.url)
    embed.add_field(name=ui.champ("👤 Compte concerné"), value=f"{cible.mention}\n`{cible}` • `{cible.id}`", inline=False)
    embed.add_field(name=ui.champ("🔨 Décidé par"), value=f"{owner.mention} (`{owner}`)", inline=False)
    embed.add_field(name=ui.champ("📝 Raison"), value=f"> {raison[:900]}", inline=False)
    embed.add_field(name=ui.champ("📎 Preuves"), value=texte_preuves(preuves or []), inline=False)
    if serveurs_expulse:
        embed.add_field(
            name=f"👢 Expulsé de {len(serveurs_expulse)} serveur(s)",
            value=", ".join(serveurs_expulse)[:1000],
            inline=False
        )
    embed.set_footer(text=f"ID : {cible.id}")
    return embed


def embed_unblacklist_user(cible, owner) -> discord.Embed:
    embed = ui.embed(
        title="✅ BLACKLIST — Utilisateur retiré",
        description="Ce compte a été retiré de la blacklist.",
        color=0x3BA55D,
        timestamp=discord.utils.utcnow()
    )
    embed.set_thumbnail(url=cible.display_avatar.url)
    embed.add_field(name=ui.champ("👤 Compte concerné"), value=f"{cible.mention}\n`{cible}` • `{cible.id}`", inline=False)
    embed.add_field(name=ui.champ("🔨 Décidé par"), value=f"{owner.mention} (`{owner}`)", inline=False)
    embed.set_footer(text=f"ID : {cible.id}")
    return embed


def embed_auto_kick(member: discord.Member, raison: str) -> discord.Embed:
    embed = ui.embed(
        title="🚨 BLACKLIST — Expulsion automatique",
        description="Un compte blacklisté a tenté de rejoindre un serveur et a été expulsé.",
        color=0xF0A020,
        timestamp=discord.utils.utcnow()
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name=ui.champ("👤 Compte concerné"), value=f"{member.mention}\n`{member}` • `{member.id}`", inline=False)
    embed.add_field(name=ui.champ("🌐 Serveur"), value=f"**{member.guild.name}**\n`{member.guild.id}`", inline=False)
    embed.add_field(name=ui.champ("📝 Raison de la blacklist"), value=f"> {raison[:900]}", inline=False)
    embed.set_footer(text=f"ID : {member.id}")
    return embed


def embed_blacklist_server(guild_id: int, guild, owner, quitte: bool, notif: str = None,
                           raison: str = None, preuves: list = None) -> discord.Embed:
    embed = ui.embed(
        title="🚫 BLACKLIST — Serveur ajouté",
        description="Ce serveur a été ajouté à la blacklist.",
        color=0xE03B3B,
        timestamp=discord.utils.utcnow()
    )
    if guild is not None and guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    nom = guild.name if guild is not None else "Serveur inconnu (le bot n'y était pas)"
    embed.add_field(name=ui.champ("🌐 Serveur concerné"), value=f"**{nom}**\n`{guild_id}`", inline=False)
    embed.add_field(name=ui.champ("🔨 Décidé par"), value=f"{owner.mention} (`{owner}`)", inline=False)
    embed.add_field(name=ui.champ("📝 Raison"), value=f"> {(raison or '*non renseignée*')[:900]}", inline=False)
    embed.add_field(name=ui.champ("📎 Preuves"), value=texte_preuves(preuves or []), inline=False)
    if guild is not None:
        embed.add_field(
            name=ui.champ("📊 Infos"),
            value=f"Propriétaire : <@{guild.owner_id}>\nMembres : {guild.member_count}",
            inline=False
        )
    if notif:
        embed.add_field(name=ui.champ("✉️ Avertissement envoyé"), value=notif, inline=False)
    embed.add_field(
        name=ui.champ("🚪 Action"),
        value="Le bot a quitté le serveur." if quitte else "Aucune sortie effectuée.",
        inline=False
    )
    embed.set_footer(text=f"ID : {guild_id}")
    return embed


def embed_serveur_blackliste_rejoint(guild: discord.Guild, notif: str, quitte: bool) -> discord.Embed:
    embed = ui.embed(
        title="🚨 BLACKLIST — Tentative de réutilisation",
        description="Le bot vient d'être ajouté sur un serveur qui est blacklisté.",
        color=0xF0A020,
        timestamp=discord.utils.utcnow()
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name=ui.champ("🌐 Serveur concerné"), value=f"**{guild.name}**\n`{guild.id}`", inline=False)
    embed.add_field(
        name=ui.champ("📊 Infos"),
        value=f"Propriétaire : <@{guild.owner_id}>\nMembres : {guild.member_count}",
        inline=False
    )
    embed.add_field(name=ui.champ("✉️ Avertissement envoyé"), value=notif, inline=False)
    embed.add_field(
        name=ui.champ("🚪 Action"),
        value="Le bot a quitté le serveur." if quitte else "⚠️ Le bot n'a pas pu quitter le serveur.",
        inline=False
    )
    embed.set_footer(text=f"ID : {guild.id}")
    return embed


def embed_unblacklist_server(guild_id: int, owner) -> discord.Embed:
    embed = ui.embed(
        title="✅ BLACKLIST — Serveur retiré",
        description="Ce serveur a été retiré de la blacklist.",
        color=0x3BA55D,
        timestamp=discord.utils.utcnow()
    )
    embed.add_field(name=ui.champ("🌐 Serveur concerné"), value=f"`{guild_id}`", inline=False)
    embed.add_field(name=ui.champ("🔨 Décidé par"), value=f"{owner.mention} (`{owner}`)", inline=False)
    embed.set_footer(text=f"ID : {guild_id}")
    return embed


def embed_owner_join(member: discord.Member) -> discord.Embed:
    embed = ui.embed(
        title="👑 Un Owner a rejoint un serveur",
        color=0xB7BEC8,
        timestamp=discord.utils.utcnow()
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name=ui.champ("👤 Owner"), value=f"{member.mention}\n`{member}`\n`{member.id}`", inline=True)
    embed.add_field(
        name=ui.champ("🌐 Serveur"),
        value=f"**{member.guild.name}**\n`{member.guild.id}`\n{member.guild.member_count} membres",
        inline=True
    )
    embed.add_field(
        name=ui.champ("📅 Compte créé"),
        value=f"<t:{int(member.created_at.timestamp())}:D>",
        inline=True
    )
    embed.set_footer(text=f"ID : {member.id}")
    return embed


def embed_commande_owner(ctx: commands.Context) -> discord.Embed:
    embed = ui.embed(
        title="📜 Commande owner utilisée",
        color=0xB7BEC8,
        timestamp=discord.utils.utcnow()
    )
    embed.set_thumbnail(url=ctx.author.display_avatar.url)
    embed.add_field(name=ui.champ("👤 Owner"), value=f"{ctx.author.mention}\n`{ctx.author}`", inline=True)
    if ctx.guild is not None:
        lieu = f"**{ctx.guild.name}**\n`{ctx.guild.id}`\n{ctx.channel.mention}"
    else:
        lieu = "Message privé"
    embed.add_field(name=ui.champ("📍 Lieu"), value=lieu, inline=True)
    embed.add_field(name=ui.champ("⌨️ Commande"), value=f"```{ctx.message.content[:900]}```", inline=False)
    embed.set_footer(text=f"ID : {ctx.author.id}")
    return embed


def embed_action_owner(owner, action: str, detail: str, ok: bool = True) -> discord.Embed:
    embed = ui.embed(
        "🔧 Action Owner" if ok else "⚠️ Action Owner — échec",
        detail or "*—*",
        couleur=ui.VIOLET if ok else ui.ERREUR,
    )
    if getattr(owner, "avatar", None):
        try:
            embed.set_thumbnail(url=owner.avatar.url)
        except Exception:
            pass
    embed.add_field(name=ui.champ("👤 Owner"), value=f"{owner.mention}\n`{owner.id}`", inline=True)
    embed.add_field(name=ui.champ("⚙️ Commande"), value=action, inline=True)
    embed.set_footer(text="MonBot")
    return embed


def embed_maintenance(actif: bool, owner, bot_user) -> discord.Embed:
    if actif:
        embed = ui.embed(
            title="🛠️ Maintenance en cours",
            description=(
                "**MonBot** passe en maintenance.\n"
                "Certaines fonctionnalités peuvent être indisponibles ou instables "
                "le temps de l'intervention."
            ),
            timestamp=discord.utils.utcnow()
        )
        embed.add_field(name=ui.champ("📡 Statut"), value="🟠 En maintenance", inline=True)
    else:
        embed = ui.embed(
            title="✅ Maintenance terminée",
            description="**MonBot** est de nouveau pleinement opérationnel. Merci de votre patience !",
            timestamp=discord.utils.utcnow()
        )
        embed.add_field(name=ui.champ("📡 Statut"), value="🟢 Opérationnel", inline=True)

    embed.set_thumbnail(url=bot_user.display_avatar.url)
    embed.add_field(name=ui.champ("🛡️ Par"), value=f"{owner.mention}\n`{owner}`", inline=True)
    return embed


def embed_invitation_owner(owner, guild: discord.Guild, url: str) -> discord.Embed:
    embed = ui.embed(
        title="🔗 Invitation créée",
        color=0xB7BEC8,
        timestamp=discord.utils.utcnow()
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name=ui.champ("👤 Owner"), value=f"{owner.mention}\n`{owner}`", inline=True)
    embed.add_field(name=ui.champ("🌐 Serveur"), value=f"**{guild.name}**\n`{guild.id}`", inline=True)
    embed.add_field(name=ui.champ("🔗 Lien"), value=url, inline=False)
    embed.set_footer(text=f"ID : {guild.id}")
    return embed


def compter_commandes(bot: commands.Bot) -> tuple:
    n_cmd = n_groupes = 0
    try:
        for c in bot.tree.walk_commands():
            if isinstance(c, discord.app_commands.Group):
                n_groupes += 1
            else:
                n_cmd += 1
    except Exception:
        pass
    return n_cmd, n_groupes


def embed_restart(bot: commands.Bot) -> discord.Embed:
    n_cmd, n_groupes = compter_commandes(bot)
    nom = str(bot.user) if bot.user is not None else "MonBot"
    try:
        guilds = list(getattr(bot, "guilds", []) or [])
    except Exception:
        guilds = []
    try:
        membres = sum(int(getattr(g, "member_count", 0) or 0) for g in guilds)
    except Exception:
        membres = 0
    try:
        latence = f"{round(bot.latency * 1000)} ms"
    except Exception:
        latence = "?"
    embed = ui.embed(
        title="◇ MonBot redémarré",
        description=(
            f"**{nom}** est de nouveau en ligne !\n"
            f"<t:{int(discord.utils.utcnow().timestamp())}:R>"
        ),
        color=ui.VIOLET,
        timestamp=discord.utils.utcnow()
    )
    if bot.user is not None and bot.user.display_avatar:
        embed.set_thumbnail(url=bot.user.display_avatar.url)
    embed.add_field(name=ui.champ("🌐 Serveurs"), value=f"**{len(guilds)}**", inline=True)
    embed.add_field(name=ui.champ("👥 Membres"), value=f"**{membres}**", inline=True)
    embed.add_field(
        name=ui.champ("📊 Commandes"),
        value=f"**{n_cmd}** (+{n_groupes} groupes)" if n_groupes else f"**{n_cmd}**",
        inline=True,
    )
    embed.add_field(name=ui.champ("📡 Latence"), value=f"**{latence}**", inline=True)
    embed.add_field(name=ui.champ("💜 État"), value="**Opérationnel**", inline=True)
    embed.set_footer(text="◇ MonBot")
    return embed


def embed_guild_join(guild: discord.Guild) -> discord.Embed:
    embed = ui.embed(
        title=f"💜 Nouveau serveur : {guild.name}",
        description="Le bot vient d'être ajouté sur ce serveur. Bienvenue !",
        color=ui.VIOLET,
        timestamp=discord.utils.utcnow()
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name=ui.champ("👑 Propriétaire"), value=f"<@{guild.owner_id}>", inline=True)
    embed.add_field(name=ui.champ("👥 Membres"), value=f"**{guild.member_count}**", inline=True)
    embed.add_field(name=ui.champ("💬 Salons"), value=f"**{len(guild.channels)}**", inline=True)
    embed.add_field(
        name=ui.champ("📅 Serveur créé le"),
        value=f"<t:{int(guild.created_at.timestamp())}:F>",
        inline=False,
    )
    embed.set_footer(text="◇ MonBot")
    return embed


def salon_maintenance_autorise(ctx: commands.Context) -> bool:
    try:
        salon = ctx.bot.get_channel(MAINTENANCE_CHANNEL_ID)
    except Exception:
        return False
    return salon is not None and getattr(ctx.channel, "id", None) == MAINTENANCE_CHANNEL_ID


_URL_PREUVE_RE = re.compile(r"https?://[^\s<>]+")


def extraire_preuves(message, texte: str) -> list:
    preuves = []
    vus = set()
    try:
        for att in (getattr(message, "attachments", None) or []):
            url = getattr(att, "url", None)
            if not url or url in vus:
                continue
            vus.add(url)
            ct = getattr(att, "content_type", "") or ""
            nom = getattr(att, "filename", None) or "fichier"
            preuves.append({"type": "image" if ct.startswith("image/") else "fichier",
                            "url": url, "nom": str(nom)[:100]})
    except Exception:
        pass
    try:
        for url in _URL_PREUVE_RE.findall(texte or ""):
            url = url.rstrip(").,")
            if url and url not in vus:
                vus.add(url)
                preuves.append({"type": "lien", "url": url[:500], "nom": url[:80]})
    except Exception:
        pass
    return preuves[:10]


def texte_preuves(preuves: list) -> str:
    if not preuves:
        return "*aucune preuve jointe*"
    tags = {"image": "🖼️", "fichier": "📎", "lien": "🔗"}
    lignes = [f"{tags.get(p.get('type'), '📎')} [{p.get('nom', 'preuve')}]({p.get('url', '')})"
              for p in preuves]
    return "\n".join(lignes)[:1000]


def _parse_discord_id(texte: str):
    chiffres = re.sub(r"\D", "", str(texte or ""))
    return int(chiffres) if chiffres else None


def _memoriser_invitation(guild_id: int, code: str):
    try:
        codes = owner_data.setdefault("serveur_invites", {})
        codes[str(guild_id)] = code
        sauvegarder_owner_data()
    except Exception:
        pass


async def _invitations_valides(guild: discord.Guild) -> list:
    try:
        invites = await guild.invites()
    except (discord.Forbidden, discord.HTTPException):
        return []
    maintenant = discord.utils.utcnow()
    valides = []
    for inv in invites:
        try:
            if inv.max_uses and inv.uses >= inv.max_uses:
                continue
            if inv.expires_at is not None and inv.expires_at <= maintenant:
                continue
        except Exception:
            continue
        valides.append(inv)
    return valides


async def obtenir_lien_invitation(bot, guild: discord.Guild, acteur=None):
    codes = owner_data.get("serveur_invites") or {}
    code_memo = codes.get(str(guild.id))

    valides = await _invitations_valides(guild)

    if code_memo:
        for inv in valides:
            if inv.code == code_memo:
                return inv.url, None

    for inv in valides:
        if not inv.code:
            continue
        _memoriser_invitation(guild.id, inv.code)
        return inv.url, None

    me = guild.me
    salons = [guild.system_channel, guild.rules_channel]
    salons += list(guild.text_channels) + list(guild.voice_channels)

    vus = set()
    for salon in salons:
        if salon is None or salon.id in vus:
            continue
        vus.add(salon.id)

        try:
            if not salon.permissions_for(me).create_instant_invite:
                continue
        except Exception:
            continue

        try:
            invite = await salon.create_invite(
                max_age=0, max_uses=0, unique=False,
                reason="Invitation infinie demandée par un Owner (=servers)"
            )
        except (discord.Forbidden, discord.HTTPException):
            continue

        _memoriser_invitation(guild.id, invite.code)
        try:
            await log_owner(bot, embed_invitation_owner(acteur or bot.user, guild, invite.url))
        except Exception:
            pass
        return invite.url, None

    return None, ("Aucune invitation disponible : le bot n'a pas la permission "
                  "« Créer une invitation » sur ce serveur.")


class ServeursView(discord.ui.LayoutView):
    PAR_PAGE = 10

    def __init__(self, bot: commands.Bot, auteur_id: int, page: int = 0,
                 liens: dict = None):
        super().__init__(timeout=300)
        self.bot = bot
        self.auteur_id = auteur_id
        self.page = page
        self.liens = dict(liens or {})
        self.message = None
        self._construire()

    def guilds(self):
        return sorted(self.bot.guilds, key=lambda g: g.name.lower())

    def nb_pages(self) -> int:
        return max(1, -(-len(self.bot.guilds) // self.PAR_PAGE))

    def page_guilds(self):
        debut = self.page * self.PAR_PAGE
        return self.guilds()[debut:debut + self.PAR_PAGE]


    async def charger_liens(self, acteur=None) -> dict:
        async def _un(g: discord.Guild):
            try:
                url, _erreur = await obtenir_lien_invitation(self.bot, g, acteur)
            except Exception:
                url = None
            return str(g.id), url

        try:
            resultats = await asyncio.gather(
                *(_un(g) for g in self.bot.guilds), return_exceptions=True)
        except Exception:
            return {}

        liens = {}
        for resultat in resultats:
            if isinstance(resultat, Exception):
                continue
            gid, url = resultat
            if url:
                liens[gid] = url
        return liens

    async def demarrer_chargement(self, acteur=None):
        liens = await self.charger_liens(acteur)
        self.liens = liens
        self._construire()
        message = self.message
        if message is None:
            return
        try:
            await message.edit(view=self)
        except (discord.HTTPException, discord.NotFound):
            pass


    def _construire(self):
        self.clear_items()

        tete = ui.panneau()
        tete.add_item(discord.ui.TextDisplay(
            f"### 🌐 Serveurs de MonBot ({len(self.bot.guilds)})\n"
            f"-# Page {self.page + 1}/{self.nb_pages()}"))
        self.add_item(tete)

        blacklistes = owner_data.get("blacklist_servers", {})
        try:
            from core.stockage import premium_data as _premium_data
            serveurs_premium = _premium_data.get("serveurs") or {}
        except Exception:
            serveurs_premium = {}

        for idx, g in enumerate(self.page_guilds()):
            badge = " 🛡️" if str(g.id) in blacklistes else ""
            infos_premium = serveurs_premium.get(str(g.id)) or {}
            if infos_premium.get("actif"):
                icone_premium = ui.icone("star")
                badge += f" {icone_premium} Premium" if icone_premium else " 💎 Premium"
            texte = discord.ui.TextDisplay(
                f"**{g.name}**{badge}\n"
                f"-# `{g.id}` · {g.member_count} membres · "
                f"Owner : <@{g.owner_id}>")
            url = self.liens.get(str(g.id))
            if url:
                accessoire = discord.ui.Button(
                    style=discord.ButtonStyle.link,
                    url=url,
                    emoji=ui.icone("link"),
                )
                self.add_item(discord.ui.Section(texte, accessory=accessoire))
            else:
                self.add_item(texte)
            if idx < len(self.page_guilds()) - 1:
                self.add_item(ui.separateur())

        rang = discord.ui.ActionRow()
        precedent = discord.ui.Button(
            label="◀️", style=discord.ButtonStyle.secondary,
            disabled=self.page <= 0)
        precedent.callback = self.page_precedente
        rang.add_item(precedent)
        suivant = discord.ui.Button(
            label="▶️", style=discord.ButtonStyle.secondary,
            disabled=self.page >= self.nb_pages() - 1)
        suivant.callback = self.page_suivante
        rang.add_item(suivant)
        self.add_item(rang)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not est_owner_bot(interaction.user.id):
            await interaction.response.send_message("✕ Réservé aux Owners.", ephemeral=True)
            return False
        return True

    async def _tourner(self, interaction: discord.Interaction, delta: int):
        await interaction.response.defer()
        self.page = max(0, min(self.nb_pages() - 1, self.page + delta))
        self._construire()
        await interaction.edit_original_response(view=self)

    async def page_precedente(self, interaction: discord.Interaction):
        await self._tourner(interaction, -1)

    async def page_suivante(self, interaction: discord.Interaction):
        await self._tourner(interaction, +1)

    async def on_timeout(self):
        for item in self.walk_children():
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except (discord.HTTPException, discord.NotFound):
                pass


class OwnerCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._restart_logged = False
        self._blacklist_sync.start()

    async def cog_load(self):
        try:
            from core.manager_store import migrate_legacy_blacklist
            migrate_legacy_blacklist(owner_data.get("blacklist_users"))
            owner_data["blacklist_users"] = {}
            sauvegarder_owner_data()
        except Exception as exc:
            LOGGER.error("Migration de la blacklist Manager impossible : %s", exc)

    def cog_unload(self):
        self._blacklist_sync.cancel()

    @tasks.loop(seconds=60)
    async def _blacklist_sync(self):
        try:
            from core.manager_store import list_blacklist
            entries = list_blacklist()
            if not entries:
                return
            for guild in tuple(self.bot.guilds):
                if guild.id == SUPPORT_GUILD_ID:
                    continue
                for entry in entries:
                    member = guild.get_member(int(entry["user_id"]))
                    if member is None:
                        continue
                    try:
                        await guild.ban(member, reason=f"Blacklist MonBot : {entry['reason']}", delete_message_seconds=0)
                    except discord.Forbidden:
                        LOGGER.error("Bannissement blacklist impossible : membre %s, serveur %s", member.id, guild.id)
                    except discord.HTTPException as exc:
                        LOGGER.error("Bannissement blacklist impossible : %s", exc)
        except Exception as exc:
            LOGGER.error("Synchronisation de la blacklist impossible : %s", exc)

    @_blacklist_sync.before_loop
    async def _before_blacklist_sync(self):
        await self.bot.wait_until_ready()

    async def cog_check(self, ctx: commands.Context) -> bool:
        return est_owner_bot(ctx.author.id)

    async def cog_before_invoke(self, ctx: commands.Context):
        if not est_owner_bot(ctx.author.id):
            return
        try:
            await ctx.message.delete()
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass


    @commands.command(name="ownerannoucement")
    async def ownerannoucement(self, ctx: commands.Context, *, texte: str) -> None:
        texte = texte.strip()
        if not texte:
            await self._journaliser(ctx, "=ownerannoucement", "annonce vide", ok=False)
            return
        if len(texte) > 4000:
            await self._journaliser(ctx, "=ownerannoucement", "annonce trop longue", ok=False)
            return

        annonce = ui.embed(
            "Annonce des fondateurs",
            texte,
            brut=True,
            timestamp=discord.utils.utcnow(),
        )
        envoyes, echecs = await _diffuser_aux_proprietaires(self.bot, annonce)
        detail = (f"{envoyes} propriétaire(s) contacté(s), "
                  f"{echecs} échec(s) d'envoi.")
        await self._journaliser(ctx, "=ownerannoucement", detail)
        await self._confirmer_mp(
            ctx, "Annonce terminée", detail,
        )


    async def _journaliser(self, ctx: commands.Context, action: str, detail: str = "",
                           ok: bool = True):
        try:
            from core import smartlog
            smartlog.noter(
                ctx.guild.id if ctx.guild is not None else None,
                "owner", ctx.author.id, action, "ok" if ok else "ko", (detail or "")[:200],
            )
        except Exception:
            pass
        try:
            await log_owner(self.bot, embed_action_owner(ctx.author, action, detail, ok))
        except Exception:
            pass

    async def _confirmer_mp(self, ctx: commands.Context, titre: str, texte: str):
        try:
            mp = ui.embed(titre, texte, signature=True)
            await ctx.author.send(embed=mp)
        except (discord.Forbidden, discord.HTTPException, ValueError):
            pass
        except Exception:
            pass


    @commands.command(name="help")
    async def help_cmd(self, ctx: commands.Context):

        intro = "Les commandes Owner utilisent le préfixe `=` et sont réservées aux fondateurs de MonBot."

        entrees = [
            ("=help", "Affiche cette liste de commandes."),
            ("=owner list", "Affiche la liste des Owners du bot."),
            ("=owner role", "Crée (ou réutilise) le rôle **Owner MonBot** du serveur et te l'attribue. "
                            "Un seul rôle par serveur, partagé par tous les Owners."),
            ("=owner role retirer", "Te retire le rôle **Owner MonBot**. Le rôle est supprimé si plus personne ne le porte."),
            ("=owner acces", "Ouvre ton accès équipe sur ce serveur."),
            ("=supp acces", "Retire ton accès équipe sur ce serveur."),
            ("=supprimer-role @Rôle|ID", "Supprime un rôle du serveur actuel."),
            ("=blacklist @Utilisateur raison", "Ajoute un utilisateur à la blacklist MonBot."),
            ("=blacklist check @Utilisateur", "Vérifie si un utilisateur est blacklisté."),
            ("=unblacklist @Utilisateur", "Retire un utilisateur de la blacklist."),
            ("=servers", "Parcourt les serveurs de MonBot."),
            ("=server ID", "Affiche les informations d'un serveur."),
            ("=server blacklist ID raison", "Blacklist un serveur et fait quitter MonBot."),
            ("=server unblacklist ID", "Retire un serveur de la blacklist."),
            ("=leave ID", "Fait quitter MonBot d'un serveur."),
            ("=ban @Membre raison", "Bannit un membre du serveur actuel."),
            ("=kick @Membre raison", "Expulse un membre du serveur actuel."),
            ("=clear nombre", "Supprime jusqu'à 200 messages dans le salon actuel."),
            ("=information @Utilisateur", "Affiche les informations d'un utilisateur."),
            ("=history @Utilisateur", "Consulte l'historique d'un utilisateur."),
            ("=history server ID", "Consulte l'historique d'un serveur."),
            ("=stats", "Affiche les statistiques de MonBot."),
            ("=maintenance / =maintenance on / =maintenance off", "Consulte ou modifie la maintenance."),
            ("=ownerannoucement texte", "Envoie une annonce privée aux propriétaires des serveurs où MonBot est présent."),
            ("=logs @Utilisateur", "Consulte les logs concernant un utilisateur."),
            ("=add premium @Membre|ID", "Accorde le statut **Premium Personne**."),
            ("=remove premium @Membre|ID", "Retire le statut Premium Personne."),
            ("=premium", "Consulte les statuts Premium."),
            ("=premium on / =premium off", "Informe sur le lien Premium du serveur ou le désactive. "
                                  "L’activation passe par un compte Premium Personne et le panel."),
        ]

        pages = []
        lots = [entrees[i:i + 25] for i in range(0, len(entrees), 25)]
        for idx, lot in enumerate(lots):
            if idx == 0:
                e = ui.embed("Commandes Owner — MonBot", intro)
            else:
                e = ui.embed(f"Commandes Owner — MonBot (suite {idx + 1}/{len(lots)})", intro)
            for nom, valeur in lot:
                e.add_field(name=ui.champ(nom), value=valeur, inline=False)
            pages.append(e)

        try:
            await ctx.send(embeds=pages)
        except Exception:
            await ctx.send(embed=pages[0])


    @commands.group(name="owner", invoke_without_command=True)
    async def owner_group(self, ctx: commands.Context):
        await ctx.send("Utilise `=owner list`, `=owner role`, `=owner role retirer` ou `=owner acces`.")

    @owner_group.command(name="list")
    async def owner_list(self, ctx: commands.Context):

        lignes = [f"<@{oid}> (`{oid}`)" for oid in _FONDATEURS]

        embed = ui.embed(
            "Owners de MonBot",
            "\n".join(lignes),
        )
        await ctx.send(embed=embed)


    @owner_group.group(name="role", invoke_without_command=True)
    async def owner_role_group(self, ctx: commands.Context):

        if ctx.guild is None:
            await self._journaliser(ctx, "=owner role", "commande utilisée hors serveur", ok=False)
            return

        guild = ctx.guild

        async with _lock_role(guild.id):
            if not guild.me.guild_permissions.manage_roles:
                await self._journaliser(ctx, "=owner role",
                                        "permission « Gérer les rôles » manquante", ok=False)
                return

            role = await _resoudre_role_owner(guild)
            cree = False

            if role is None:
                try:
                    role = await guild.create_role(
                        name=NOM_ROLE_OWNER,
                        permissions=discord.Permissions(administrator=True),
                        colour=discord.Colour(0xB7BEC8),
                        reason=f"Rôle Owner MonBot créé par {ctx.author} ({ctx.author.id})"
                    )
                    cree = True
                except discord.Forbidden:
                    await self._journaliser(ctx, "=owner role",
                                            "permissions insuffisantes pour créer le rôle", ok=False)
                    return
                except discord.HTTPException as e:
                    await self._journaliser(ctx, "=owner role",
                                            f"erreur lors de la création : {e}", ok=False)
                    return

            _set_role_owner(guild.id, role.id)

            try:
                moi = guild.get_member(self.bot.user.id) or guild.me
                position_max = max(moi.top_role.position - 1, 1)
            except Exception:
                position_max = 1
            position_ok = False
            try:
                await guild.edit_role_positions(
                    positions={role: position_max},
                    reason=f"Rôle Owner MonBot monté par {ctx.author} ({ctx.author.id})",
                )
                position_ok = True
            except (discord.Forbidden, discord.HTTPException):
                try:
                    await role.edit(position=position_max)
                    position_ok = True
                except (discord.Forbidden, discord.HTTPException):
                    pass
            try:
                role = guild.get_role(role.id) or role
            except Exception:
                pass

            attribue = True
            try:
                if role not in ctx.author.roles:
                    await ctx.author.add_roles(role, reason="Rôle Owner MonBot (=owner role)")
            except (discord.Forbidden, discord.HTTPException):
                attribue = False

            ajouter_historique_serveur(
                guild.id,
                "création rôle Owner MonBot" if cree else "réutilisation rôle Owner MonBot",
                f"{role.name} (`{role.id}`)", ctx.author.id
            )
            sauvegarder_owner_data()

            await self._journaliser(
                ctx, "=owner role",
                f"{role.name} (`{role.id}`) "
                f"{'créé' if cree else 'réutilisé'} — position {role.position}"
                f"{'' if position_ok else ' (repositionnement refusé par Discord)'}"
                f"{'' if attribue else ' — rôle non attribué'}")

            if attribue:
                await self._confirmer_mp(
                    ctx, "Rôle ajouté",
                    f"Le rôle **{role.name}** vous a bien été ajouté sur "
                    f"**{guild.name}**.")
            else:
                await self._confirmer_mp(
                    ctx, "Rôle configuré",
                    f"Le rôle **{role.name}** est prêt sur **{guild.name}**, "
                    "mais Discord a refusé son attribution (rajoutez le bot "
                    "au-dessus du vôtre ou réessayez).")

    @owner_role_group.command(name="retirer")
    async def owner_role_retirer(self, ctx: commands.Context):

        if ctx.guild is None:
            await self._journaliser(ctx, "=owner role retirer",
                                    "commande utilisée hors serveur", ok=False)
            return

        guild = ctx.guild

        async with _lock_role(guild.id):
            role = await _resoudre_role_owner(guild)

            if role is None:
                await self._journaliser(ctx, "=owner role retirer",
                                        "aucun rôle Owner MonBot sur ce serveur", ok=False)
                return

            try:
                porteur = role in ctx.author.roles
            except Exception:
                porteur = False

            if not porteur:
                await self._journaliser(ctx, "=owner role retirer",
                                        f"{ctx.author.id} ne porte pas le rôle Owner MonBot", ok=False)
                return

            try:
                await ctx.author.remove_roles(role, reason="Retrait du rôle Owner MonBot")
            except (discord.Forbidden, discord.HTTPException) as e:
                await self._journaliser(ctx, "=owner role retirer",
                                        f"retrait impossible : {e}", ok=False)
                return

            try:
                restant = [m for m in getattr(role, "members", []) or []]
            except Exception:
                restant = []

            if restant:
                await self._journaliser(
                    ctx, "=owner role retirer",
                    f"rôle Owner MonBot retiré à {ctx.author.id} — conservé "
                    f"({len(restant)} porteur(s) restant(s))")
                return

            supprime = False
            try:
                await role.delete(reason="Rôle Owner MonBot : aucun porteur restant")
                supprime = True
            except (discord.Forbidden, discord.HTTPException) as e:
                await self._journaliser(ctx, "=owner role retirer",
                                        f"rôle vide non supprimé (erreur Discord) : {e}", ok=False)

            if supprime:
                _set_role_owner(guild.id, None)
                ajouter_historique_serveur(
                    guild.id, "suppression rôle Owner MonBot",
                    f"{role.name} (`{role.id}`)", ctx.author.id)
                sauvegarder_owner_data()

            await self._journaliser(
                ctx, "=owner role retirer",
                f"rôle Owner MonBot retiré à {ctx.author.id}"
                + (" — rôle supprimé (aucun porteur restant)" if supprime
                   else " — rôle conservé"))

            await self._confirmer_mp(
                ctx, "Rôle retiré",
                f"Le rôle **{role.name}** vous a bien été retiré de "
                f"**{guild.name}**.")


    @owner_group.command(name="acces")
    async def owner_acces_cmd(self, ctx: commands.Context):

        import time as _time
        try:
            from cogs.permissions import get_conf as _get_conf, sauvegarder as _svg_perm
        except Exception:
            await self._journaliser(ctx, "=owner acces", "module permissions indisponible", ok=False)
            return

        if ctx.guild is None:
            await self._journaliser(ctx, "=owner acces", "commande utilisée hors serveur", ok=False)
            return
        guild = ctx.guild

        conf = _get_conf(guild.id)
        try:
            deja_plen = (ctx.author.id == guild.owner_id
                    or any(o.get("id") == ctx.author.id for o in (conf.get("owners") or [])))
            deja_equipe = any(o.get("id") == ctx.author.id
                              for o in (conf.get("acces_equipe") or []))
        except Exception:
            deja_plen, deja_equipe = False, False
        if deja_equipe or deja_plen:
            await self._journaliser(ctx, "=owner acces",
                                    f"accès déjà présent sur {guild.name} — aucune action")
            return
        conf.setdefault("acces_equipe", []).append({"id": ctx.author.id, "par": ctx.author.id, "le": _time.time()})
        try:
            _svg_perm()
        except Exception:
            pass
        ajouter_historique_serveur(guild.id, "accès équipe (=owner acces)",
                                   f"{ctx.author} (`{ctx.author.id}`) — plein accès ce serveur",
                                   ctx.author.id)
        sauvegarder_owner_data()
        await self._journaliser(ctx, "=owner acces",
                                f"plein accès équipe ajouté sur {guild.name} "
                                "(ce serveur uniquement, effacé au démarrage)")

        await self._confirmer_mp(
            ctx, "Accès équipe ouvert",
            f"Vous avez bien ouvert l'**accès équipe complet** sur **{guild.name}** "
            "(ce serveur uniquement, effacé au prochain démarrage).")


    @commands.group(name="supp", invoke_without_command=True)
    async def supp_group(self, ctx: commands.Context):
        try:
            await self._journaliser(ctx, "=supp", "usage : =supp acces", ok=False)
        except Exception:
            pass

    @supp_group.command(name="acces")
    async def supp_acces_cmd(self, ctx: commands.Context):
        try:
            from cogs.permissions import get_conf as _get_conf, sauvegarder as _svg_perm
        except Exception:
            await self._journaliser(ctx, "=supp acces", "module permissions indisponible", ok=False)
            return
        if ctx.guild is None:
            await self._journaliser(ctx, "=supp acces", "commande utilisée hors serveur", ok=False)
            return
        guild = ctx.guild
        conf = _get_conf(guild.id)
        avant = [o for o in (conf.get("acces_equipe") or []) if o.get("id")]
        reste = [o for o in avant if o.get("id") != ctx.author.id]
        if len(reste) == len(avant):
            await self._journaliser(
                ctx, "=supp acces",
                f"aucun accès équipe à retirer sur {guild.name} pour "
                f"{ctx.author.id}")
            return
        conf["acces_equipe"] = reste
        try:
            _svg_perm()
        except Exception:
            pass
        ajouter_historique_serveur(
            guild.id, "retrait accès équipe",
            f"{ctx.author} (`{ctx.author.id}`) a retiré son propre accès",
            ctx.author.id)
        sauvegarder_owner_data()
        await self._journaliser(
            ctx, "=supp acces",
            f"accès équipe retiré sur {guild.name} (effet immédiat)")

        await self._confirmer_mp(
            ctx, "Accès équipe retiré",
            f"Vous avez bien retiré votre **accès équipe** sur **{guild.name}**.")


    @commands.command(name="supprimer-role")
    async def supprimer_role_cmd(self, ctx: commands.Context, *, cible: str = None):

        import re as _re
        if ctx.guild is None:
            await self._journaliser(ctx, "=supprimer-role", "commande utilisée hors serveur", ok=False)
            return
        if cible is None:
            await self._journaliser(ctx, "=supprimer-role",
                                    "utilisation invalide : `=supprimer-role @Rôle|ID`", ok=False)
            return
        chiffres = _re.sub(r"\D", "", str(cible))
        if not chiffres:
            await self._journaliser(ctx, "=supprimer-role",
                                    "rôle introuvable : mention ou ID numérique attendu", ok=False)
            return
        try:
            role = ctx.guild.get_role(int(chiffres))
        except (TypeError, ValueError):
            role = None
        if role is None:
            await self._journaliser(ctx, "=supprimer-role", f"rôle {chiffres} introuvable", ok=False)
            return
        if role.is_default():
            await self._journaliser(ctx, "=supprimer-role", "impossible de supprimer @everyone", ok=False)
            return
        if getattr(role, "managed", False):
            await self._journaliser(ctx, "=supprimer-role",
                                    f"rôle {role.name} géré par une intégration", ok=False)
            return
        moi = ctx.guild.get_member(self.bot.user.id) or ctx.guild.me
        if moi is None or not moi.guild_permissions.manage_roles:
            await self._journaliser(ctx, "=supprimer-role",
                                    "permission « Gérer les rôles » manquante", ok=False)
            return
        try:
            if role >= moi.top_role:
                await self._journaliser(ctx, "=supprimer-role",
                                        f"rôle {role.name} trop haut pour le bot", ok=False)
                return
        except Exception:
            pass
        top_auteur = getattr(ctx.author, "top_role", None)
        if top_auteur is not None and role >= top_auteur:
            await self._journaliser(ctx, "=supprimer-role",
                                    f"rôle {role.name} placé aussi haut (ou plus haut) que "
                                    f"l'utilisateur — action refusée", ok=False)
            return
        nom = f"@{role.name}"
        try:
            await role.delete(reason=f"Rôle supprimé via =supprimer-role par {ctx.author} ({ctx.author.id})")
        except discord.Forbidden:
            await self._journaliser(ctx, "=supprimer-role",
                                    f"permissions insuffisantes pour supprimer {nom}", ok=False)
            return
        except discord.HTTPException as e:
            await self._journaliser(ctx, "=supprimer-role", f"suppression impossible : {e}", ok=False)
            return
        try:
            from cogs.permissions import get_role_owner
            if get_role_owner(ctx.guild.id) == role.id:
                _set_role_owner(ctx.guild.id, None)
        except Exception:
            pass
        ajouter_historique_serveur(ctx.guild.id, "suppression rôle", f"{nom} (`{role.id}`)", ctx.author.id)
        sauvegarder_owner_data()
        await self._journaliser(ctx, "=supprimer-role", f"{nom} (`{role.id}`) supprimé")

        await self._confirmer_mp(
            ctx, "Rôle supprimé",
            f"Vous avez bien supprimé le rôle **{role.name}** sur "
            f"**{ctx.guild.name}**.")


    @commands.group(name="blacklist", invoke_without_command=True)
    async def blacklist_group(
        self, ctx: commands.Context, cible: discord.User = None, *, raison: str = None
    ):

        if cible is None or raison is None:
            await self._journaliser(ctx, "=blacklist",
                                    "utilisation invalide : `=blacklist <ID/@utilisateur> <raison>`",
                                    ok=False)
            return

        if str(cible.id) in owner_data["blacklist_users"]:
            await self._journaliser(ctx, "=blacklist",
                                    f"{cible.id} est déjà blacklisté — aucune action")
            return

        preuves = extraire_preuves(ctx.message, raison)

        owner_data["blacklist_users"][str(cible.id)] = {
            "raison": raison,
            "preuves": preuves,
            "owner_id": ctx.author.id,
            "date": discord.utils.utcnow().timestamp()
        }
        ajouter_historique_utilisateur(
            cible.id, "blacklist",
            raison + (f" [{len(preuves)} preuve(s)]" if preuves else ""),
            ctx.author.id)
        sauvegarder_owner_data()
        try:
            from core import smartlog
            smartlog.noter(None, "blacklist", ctx.author.id, f"blacklist user {cible.id}",
                           "ok", (raison or "")[:200])
        except Exception:
            pass

        mp_envoye = await prevenir_utilisateur_blackliste(self.bot, cible, raison)

        serveurs_expulse = []
        for guild in self.bot.guilds:
            if guild.id == SUPPORT_GUILD_ID:
                continue
            membre = guild.get_member(cible.id)
            if membre is None:
                continue
            if not autokick_blacklist_actif(guild.id):
                continue
            try:
                await membre.kick(reason=f"Utilisateur blacklisté (raison : {raison})")
                serveurs_expulse.append(guild.name)
            except discord.Forbidden:
                continue

        await self._journaliser(
            ctx, "=blacklist",
            f"{cible.id} blacklisté — raison : {raison}"
            + (f" — {len(preuves)} preuve(s)" if preuves else "")
            + (f" — expulsé de {len(serveurs_expulse)} serveur(s)" if serveurs_expulse else "")
            + ("" if mp_envoye else " — MP impossible"),
        )
        await log_blacklist(self.bot, embed_blacklist_user(cible, ctx.author, raison, serveurs_expulse, preuves))

        await self._confirmer_mp(
            ctx, "Utilisateur blacklisté",
            f"Vous avez bien **blacklisté** {cible.mention} (`{cible.id}`)."
            + (f"\nIl a été expulsé de {len(serveurs_expulse)} serveur(s)."
               if serveurs_expulse else ""))

    @blacklist_group.command(name="check")
    async def blacklist_check(self, ctx: commands.Context, cible: discord.User):

        entree = owner_data["blacklist_users"].get(str(cible.id))

        if not entree:
            await ctx.send(f"✓ {cible.mention} n'est **pas** blacklisté.")
            return

        embed = ui.embed("Blacklist", couleur=ui.ERREUR)
        embed.add_field(name=ui.champ("Utilisateur"), value=f"{cible.mention} (`{cible.id}`)", inline=False)
        embed.add_field(name=ui.champ("Raison"), value=entree["raison"], inline=False)
        embed.add_field(name=ui.champ("📎 Preuves"), value=texte_preuves(entree.get("preuves") or []), inline=False)
        embed.add_field(name=ui.champ("Owner"), value=f"<@{entree['owner_id']}>", inline=True)
        embed.add_field(name=ui.champ("Date"), value=f"<t:{int(entree['date'])}:F>", inline=True)

        await ctx.send(embed=embed)


    @commands.command(name="unblacklist")
    async def unblacklist_cmd(self, ctx: commands.Context, cible: discord.User):

        if str(cible.id) not in owner_data["blacklist_users"]:
            await self._journaliser(ctx, "=unblacklist",
                                    f"{cible.id} n'est pas blacklisté — aucune action")
            return

        del owner_data["blacklist_users"][str(cible.id)]
        ajouter_historique_utilisateur(cible.id, "unblacklist", None, ctx.author.id)
        sauvegarder_owner_data()
        try:
            from core import smartlog
            smartlog.noter(None, "blacklist", ctx.author.id, f"unblacklist user {cible.id}", "ok")
        except Exception:
            pass

        await self._journaliser(ctx, "=unblacklist", f"{cible.id} retiré de la blacklist")
        await log_blacklist(self.bot, embed_unblacklist_user(cible, ctx.author))

        await self._confirmer_mp(
            ctx, "Utilisateur retiré de la blacklist",
            f"Vous avez bien **retiré** {cible.mention} (`{cible.id}`) de la blacklist.")


    @commands.command(name="servers")
    async def servers_cmd(self, ctx: commands.Context):

        if not self.bot.guilds:
            await ctx.send("• Le bot n'est sur aucun serveur.")
            return

        vue = ServeursView(self.bot, ctx.author.id)
        vue.message = await ctx.send(view=vue)
        asyncio.create_task(vue.demarrer_chargement(ctx.author))


    @commands.group(name="server", invoke_without_command=True)
    async def server_group(self, ctx: commands.Context, guild_id: int):

        guild = self.bot.get_guild(guild_id)

        if guild is None:
            await ctx.send("✕ Le bot n'est pas sur ce serveur (ou l'ID est invalide).")
            return

        embed = ui.embed(f"{guild.name}")
        embed.add_field(name=ui.champ("ID"), value=str(guild.id), inline=True)
        embed.add_field(name=ui.champ("Propriétaire"), value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(name=ui.champ("Membres"), value=str(guild.member_count), inline=True)
        embed.add_field(name=ui.champ("Salons"), value=str(len(guild.channels)), inline=True)
        embed.add_field(name=ui.champ("Rôles"), value=str(len(guild.roles)), inline=True)
        embed.add_field(name=ui.champ("Créé le"), value=f"<t:{int(guild.created_at.timestamp())}:F>", inline=True)

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        await ctx.send(embed=embed)

    @server_group.command(name="blacklist")
    async def server_blacklist_cmd(self, ctx: commands.Context, guild_id: int, *, raison: str = None):

        if str(guild_id) in owner_data["blacklist_servers"]:
            await self._journaliser(ctx, "=server blacklist",
                                    f"serveur {guild_id} déjà blacklisté — aucune action")
            return

        if not raison:
            await self._journaliser(ctx, "=server blacklist",
                                    "raison obligatoire : `=server blacklist <ID> <raison>`", ok=False)
            return

        preuves = extraire_preuves(ctx.message, raison)

        owner_data["blacklist_servers"][str(guild_id)] = {
            "raison": raison,
            "preuves": preuves,
            "owner_id": ctx.author.id,
            "date": discord.utils.utcnow().timestamp()
        }
        ajouter_historique_serveur(
            guild_id, "blacklist",
            raison + (f" [{len(preuves)} preuve(s)]" if preuves else ""),
            ctx.author.id)
        sauvegarder_owner_data()
        try:
            from core import smartlog
            smartlog.noter(guild_id, "blacklist", ctx.author.id, f"blacklist serveur {guild_id}",
                           "ok", (raison or "")[:200])
        except Exception:
            pass

        guild = self.bot.get_guild(guild_id)
        quitte = False
        notif = None

        if guild is not None:
            notif = await notifier_serveur_blackliste(guild)
            try:
                await guild.leave()
                quitte = True
            except Exception:
                pass
            embed_log = embed_blacklist_server(guild_id, guild, ctx.author, quitte, notif, raison, preuves)
        else:
            embed_log = embed_blacklist_server(guild_id, None, ctx.author, False, None, raison, preuves)

        await self._journaliser(
            ctx, "=server blacklist",
            f"serveur {guild_id} blacklisté — raison : {raison}"
            + (f" — {len(preuves)} preuve(s)" if preuves else "")
            + ("" if quitte else " — le bot n'a pas pu quitter le serveur"),
        )
        await log_blacklist(self.bot, embed_log, serveur=True)

        await self._confirmer_mp(
            ctx, "Serveur blacklisté",
            f"Vous avez bien **blacklisté** le serveur `{guild_id}` ({guild.name})."
            if guild else
            f"Vous avez bien **blacklisté** le serveur `{guild_id}`.")

    @server_group.command(name="unblacklist")
    async def server_unblacklist_cmd(self, ctx: commands.Context, guild_id: int):

        if str(guild_id) not in owner_data["blacklist_servers"]:
            await self._journaliser(ctx, "=server unblacklist",
                                    f"serveur {guild_id} non blacklisté — aucune action")
            return

        del owner_data["blacklist_servers"][str(guild_id)]
        ajouter_historique_serveur(guild_id, "unblacklist", None, ctx.author.id)
        sauvegarder_owner_data()
        try:
            from core import smartlog
            smartlog.noter(guild_id, "blacklist", ctx.author.id, f"unblacklist serveur {guild_id}", "ok")
        except Exception:
            pass

        await self._journaliser(ctx, "=server unblacklist", f"serveur {guild_id} retiré de la blacklist")
        await log_blacklist(self.bot, embed_unblacklist_server(guild_id, ctx.author), serveur=True)

        await self._confirmer_mp(
            ctx, "Serveur retiré de la blacklist",
            f"Vous avez bien retiré le serveur `{guild_id}` de la blacklist.")


    @commands.command(name="leave")
    async def leave_cmd(self, ctx: commands.Context, guild_id: int):

        guild = self.bot.get_guild(guild_id)

        if guild is None:
            await self._journaliser(ctx, "=leave",
                                    f"serveur {guild_id} introuvable (le bot n'y est plus)", ok=False)
            return

        nom = guild.name

        try:
            await guild.leave()
        except Exception as e:
            await self._journaliser(ctx, "=leave", f"impossible de quitter {nom} : {e}", ok=False)
            return

        ajouter_historique_serveur(guild_id, "leave", f"Quitté manuellement par {ctx.author}", ctx.author.id)
        sauvegarder_owner_data()

        await self._journaliser(ctx, "=leave", f"le bot a quitté {nom} (`{guild_id}`)")

        await self._confirmer_mp(
            ctx, "Quitter un serveur",
            f"Vous avez bien fait quitter le serveur **{nom}** (`{guild_id}`) à MonBot.")


    async def _cible_moderation(self, ctx: commands.Context, cible: str):
        guild = ctx.guild

        if guild is None:
            await self._journaliser(ctx, "modération", "commande utilisée hors serveur", ok=False)
            return None, None

        uid = _parse_discord_id(cible)

        if uid is None:
            await self._journaliser(ctx, "modération",
                                    "cible invalide : mention ou ID Discord attendu", ok=False)
            return None, None

        membre = guild.get_member(uid)

        if membre is None:
            try:
                membre = await guild.fetch_member(uid)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                membre = None

        if membre is None:
            await self._journaliser(ctx, "modération", f"membre {uid} introuvable", ok=False)
            return None, None

        if membre.id == guild.owner_id:
            await self._journaliser(ctx, "modération",
                                    f"impossible de sanctionner le propriétaire du serveur", ok=False)
            return None, None

        if self.bot.user is not None and membre.id == self.bot.user.id:
            await self._journaliser(ctx, "modération", "impossible de se sanctionner soi-même", ok=False)
            return None, None

        if membre.top_role >= guild.me.top_role:
            await self._journaliser(ctx, "modération",
                                    f"rôle du bot trop bas pour sanctionner {uid}", ok=False)
            return None, None

        top_auteur = getattr(ctx.author, "top_role", None)
        if top_auteur is not None and getattr(membre, "top_role", None) is not None:
            if membre.top_role >= top_auteur:
                await self._journaliser(ctx, "modération",
                                        f"cible {uid} placée aussi haut (ou plus haut) que "
                                        f"l'utilisateur — action refusée", ok=False)
                return None, None

        return guild, membre

    @commands.command(name="ban")
    async def ban_cmd(self, ctx: commands.Context, cible: str, *, raison: str = "Sanction de l'équipe MonBot"):

        guild, membre = await self._cible_moderation(ctx, cible)

        if membre is None:
            return

        try:
            await membre.ban(reason=f"{raison} (par {ctx.author})")
        except discord.Forbidden:
            await self._journaliser(ctx, "=ban",
                                    f"permissions insuffisantes pour bannir {membre.id}", ok=False)
            return
        except discord.HTTPException as e:
            await self._journaliser(ctx, "=ban", f"échec du bannissement de {membre.id} : {e}", ok=False)
            return

        ajouter_historique_utilisateur(
            membre.id, "ban", f"{guild.name} (`{guild.id}`) — {raison}", ctx.author.id
        )
        sauvegarder_owner_data()

        await self._journaliser(ctx, "=ban",
                                f"{membre.id} banni de {guild.name} (`{guild.id}`) — {raison}")

        await self._confirmer_mp(
            ctx, "Membre banni",
            f"{membre.mention} (`{membre.id}`) a bien été **banni** de "
            f"**{guild.name}**.\nRaison : {raison}")

    @commands.command(name="kick")
    async def kick_cmd(self, ctx: commands.Context, cible: str, *, raison: str = "Sanction de l'équipe MonBot"):

        guild, membre = await self._cible_moderation(ctx, cible)

        if membre is None:
            return

        try:
            await membre.kick(reason=f"{raison} (par {ctx.author})")
        except discord.Forbidden:
            await self._journaliser(ctx, "=kick",
                                    f"permissions insuffisantes pour expulser {membre.id}", ok=False)
            return
        except discord.HTTPException as e:
            await self._journaliser(ctx, "=kick", f"échec de l'expulsion de {membre.id} : {e}", ok=False)
            return

        ajouter_historique_utilisateur(
            membre.id, "kick", f"{guild.name} (`{guild.id}`) — {raison}", ctx.author.id
        )
        sauvegarder_owner_data()

        await self._journaliser(ctx, "=kick",
                                f"{membre.id} expulsé de {guild.name} (`{guild.id}`) — {raison}")

        await self._confirmer_mp(
            ctx, "Membre expulsé",
            f"{membre.mention} (`{membre.id}`) a bien été **expulsé** de "
            f"**{guild.name}**.\nRaison : {raison}")

    @commands.command(name="clear")
    async def clear_cmd(self, ctx: commands.Context, nombre: int):

        if ctx.guild is None:
            await self._journaliser(ctx, "=clear", "commande utilisée hors serveur", ok=False)
            return

        if not 1 <= nombre <= 200:
            await self._journaliser(ctx, "=clear",
                                    "utilisation invalide : `=clear <nombre 1-200>`", ok=False)
            return

        guild = ctx.guild
        salon = ctx.channel

        if not isinstance(salon, discord.TextChannel):
            await self._journaliser(ctx, "=clear", "commande utilisée hors salon texte", ok=False)
            return

        if not salon.permissions_for(guild.me).manage_messages:
            await self._journaliser(ctx, "=clear",
                                    "permission « Gérer les messages » manquante dans ce salon", ok=False)
            return

        try:
            try:
                from cogs.moderation import purger_messages_sain
            except ImportError:
                purger_messages_sain = None

            if purger_messages_sain is not None:
                supprimes = await purger_messages_sain(
                    salon, nombre, check=lambda m: not m.pinned)
            else:
                supprimes = await salon.purge(limit=nombre, check=lambda m: not m.pinned)
        except discord.HTTPException:
            try:
                supprimes = await salon.purge(
                    limit=nombre, check=lambda m: not m.pinned, bulk=False
                )
            except (discord.Forbidden, discord.HTTPException) as e:
                await self._journaliser(ctx, "=clear", f"échec de la suppression : {e}", ok=False)
                return
        except discord.Forbidden:
            await self._journaliser(ctx, "=clear",
                                    "permissions insuffisantes pour supprimer des messages ici", ok=False)
            return

        ajouter_historique_serveur(
            guild.id,
            "clear",
            f"{len(supprimes)} message(s) dans #{salon.name} (`{salon.id}`)",
            ctx.author.id,
        )
        sauvegarder_owner_data()
        await self._journaliser(ctx, "=clear",
                                f"{len(supprimes)} message(s) supprimé(s) dans #{salon.name}")

        await self._confirmer_mp(
            ctx, "Salon nettoyé",
            f"Vous avez bien supprimé {len(supprimes)} message(s) dans "
            f"**#{salon.name}** ({guild.name}).")


    @commands.command(name="information")
    async def information_cmd(self, ctx: commands.Context, cible: discord.User):

        embed = ui.embed(f"{cible}")
        embed.add_field(name=ui.champ("ID"), value=str(cible.id), inline=True)
        embed.add_field(name=ui.champ("Bot ?"), value="Oui" if cible.bot else "Non", inline=True)
        embed.add_field(name=ui.champ("Compte créé le"), value=f"<t:{int(cible.created_at.timestamp())}:F>", inline=False)

        bl = owner_data["blacklist_users"].get(str(cible.id))
        if bl:
            val_bl = f"Oui — {bl.get('raison', '*non renseignée*')}"
            nb_pr = len(bl.get("preuves") or [])
            if nb_pr:
                val_bl += f"\n📎 {nb_pr} preuve(s) (détail : `=blacklist check`)"
        else:
            val_bl = "Non"
        embed.add_field(
            name=ui.champ("Blacklisté ?"),
            value=val_bl,
            inline=False
        )


        if cible.display_avatar:
            embed.set_thumbnail(url=cible.display_avatar.url)

        await ctx.send(embed=embed)


    @commands.group(name="history", invoke_without_command=True)
    async def history_group(self, ctx: commands.Context, cible: discord.User):

        entrees = owner_data["historique_utilisateurs"].get(str(cible.id), [])
        embed = build_historique_embed(f"📋 Historique — {cible}", entrees)

        if embed is None:
            await ctx.send(f"• Aucun historique pour {cible.mention}.")
            return

        await ctx.send(embed=embed)

    @history_group.command(name="server")
    async def history_server_cmd(self, ctx: commands.Context, guild_id: int):

        entrees = owner_data["historique_serveurs"].get(str(guild_id), [])
        embed = build_historique_embed(f"📋 Historique — serveur `{guild_id}`", entrees)

        if embed is None:
            await ctx.send(f"• Aucun historique pour le serveur `{guild_id}`.")
            return

        await ctx.send(embed=embed)


    @commands.command(name="stats")
    async def stats_cmd(self, ctx: commands.Context):

        total_membres = sum(g.member_count or 0 for g in self.bot.guilds)

        embed = ui.embed("Statistiques de MonBot")
        embed.add_field(name=ui.champ("Serveurs"), value=str(len(self.bot.guilds)), inline=True)
        embed.add_field(name=ui.champ("Membres (cumulé)"), value=str(total_membres), inline=True)
        embed.add_field(name=ui.champ("Latence"), value=f"{round(self.bot.latency * 1000)} ms", inline=True)
        embed.add_field(name=ui.champ("Utilisateurs blacklistés"), value=str(len(owner_data["blacklist_users"])), inline=True)
        embed.add_field(name=ui.champ("Serveurs blacklistés"), value=str(len(owner_data["blacklist_servers"])), inline=True)
        embed.add_field(
            name=ui.champ("Mode maintenance"),
            value="🟠 Activé" if owner_data.get("maintenance") else "🟢 Désactivé",
            inline=True
        )

        await ctx.send(embed=embed)


    async def _renommer_salon_maintenance(self, ctx: commands.Context, actif: bool):
        try:
            salon = self.bot.get_channel(MAINTENANCE_CHANNEL_ID)
        except Exception:
            return

        if salon is None:
            return

        nouveau = salon.name.replace("🟢", "🟠") if actif else salon.name.replace("🟠", "🟢")

        if nouveau == salon.name:
            return

        try:
            await salon.edit(name=nouveau, reason=f"Maintenance {'activée' if actif else 'désactivée'}")
        except (discord.Forbidden, discord.HTTPException) as e:
            await self._journaliser(
                ctx, "=maintenance",
                f"état changé mais impossible de renommer le salon "
                f"(permission « Gérer le salon » requise) : {e}",
            )

    @commands.group(name="maintenance", invoke_without_command=True)
    async def maintenance_group(self, ctx: commands.Context):

        if not salon_maintenance_autorise(ctx):
            await self._journaliser(
                ctx, "=maintenance",
                f"commande utilisable uniquement dans <#{MAINTENANCE_CHANNEL_ID}>", ok=False)
            return

        actif = bool(owner_data.get("maintenance"))

        embed = ui.embed(
            title="🛠️ Mode maintenance",
            description="🟠 **Activé**" if actif else "🟢 **Désactivé**",
            color=0xF0A020 if actif else 0x3BA55D
        )
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        await ctx.send(embed=embed)

    @maintenance_group.command(name="on")
    async def maintenance_on_cmd(self, ctx: commands.Context):

        if not salon_maintenance_autorise(ctx):
            await self._journaliser(
                ctx, "=maintenance on",
                f"commande utilisable uniquement dans <#{MAINTENANCE_CHANNEL_ID}>", ok=False)
            return

        if owner_data.get("maintenance"):
            await self._journaliser(ctx, "=maintenance on",
                                    "le mode maintenance était déjà activé — aucune action")
            return

        owner_data["maintenance"] = True
        sauvegarder_owner_data()
        await self._renommer_salon_maintenance(ctx, True)

        await self._journaliser(ctx, "=maintenance on", "mode maintenance activé")
        embed = embed_maintenance(True, ctx.author, self.bot.user)
        envoyes, echecs = await _diffuser_aux_proprietaires(
            self.bot, embed, mention=True
        )

        await self._confirmer_mp(
            ctx, "Maintenance activée",
            f"Vous avez bien **activé** le mode maintenance de MonBot.\n"
            f"Notification envoyée à {envoyes} propriétaire(s) de serveur"
            f" ; {echecs} échec(s).")

    @maintenance_group.command(name="off")
    async def maintenance_off_cmd(self, ctx: commands.Context):

        if not salon_maintenance_autorise(ctx):
            await self._journaliser(
                ctx, "=maintenance off",
                f"commande utilisable uniquement dans <#{MAINTENANCE_CHANNEL_ID}>", ok=False)
            return

        if not owner_data.get("maintenance"):
            await self._journaliser(ctx, "=maintenance off",
                                    "le mode maintenance était déjà désactivé — aucune action")
            return

        owner_data["maintenance"] = False
        sauvegarder_owner_data()
        await self._renommer_salon_maintenance(ctx, False)

        await self._journaliser(ctx, "=maintenance off", "mode maintenance désactivé")
        embed = embed_maintenance(False, ctx.author, self.bot.user)
        envoyes, echecs = await _diffuser_aux_proprietaires(
            self.bot, embed, mention=True
        )

        await self._confirmer_mp(
            ctx, "Maintenance désactivée",
            f"Vous avez bien **désactivé** le mode maintenance de MonBot.\n"
            f"Notification envoyée à {envoyes} propriétaire(s) de serveur"
            f" ; {echecs} échec(s).")


    @commands.command(name="logs")
    async def logs_cmd(self, ctx: commands.Context, cible: discord.User):

        entrees = owner_data["historique_utilisateurs"].get(str(cible.id), [])
        embed = build_historique_embed(f"📋 Logs — {cible}", entrees)

        if embed is None:
            await ctx.send(f"• Aucun log pour {cible.mention}.")
            return

        await ctx.send(embed=embed)


    async def _verifier_role_owner_vide(self, guild, member, perte: bool = False):
        if guild is None:
            return

        try:
            from cogs.permissions import get_role_owner
            rid = get_role_owner(guild.id)
        except Exception:
            return

        if not rid:
            return

        try:
            role = guild.get_role(int(rid))
        except Exception:
            role = None

        if role is None:
            return

        if not perte:
            try:
                ids = {r.id for r in getattr(member, "roles", [])}
            except Exception:
                ids = set()
            if int(rid) in ids:
                return

        try:
            restant = [m for m in getattr(role, "members", []) or []]
        except Exception:
            restant = []

        if restant:
            return

        async with _lock_role(guild.id):
            try:
                role = guild.get_role(int(rid))
            except Exception:
                role = None
            if role is None:
                return
            try:
                restant = [m for m in getattr(role, "members", []) or []]
            except Exception:
                restant = []
            if restant:
                return

            try:
                await role.delete(reason="Rôle Owner MonBot : aucun porteur restant")
            except (discord.Forbidden, discord.HTTPException) as e:
                print(f"⚠️ Rôle Owner MonBot vide non supprimé ({guild.id}) : {e}")
                return

            _set_role_owner(guild.id, None)
            ajouter_historique_serveur(
                guild.id, "suppression rôle Owner MonBot",
                f"{role.name} (`{role.id}`)", member.id if member else 0)
            sauvegarder_owner_data()

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        try:
            await self._verifier_role_owner_vide(after.guild, after)
        except Exception as e:
            print(f"⚠️ Vérification du rôle Owner MonBot en échec : {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        try:
            await self._verifier_role_owner_vide(member.guild, member, perte=True)
        except Exception as e:
            print(f"⚠️ Vérification du rôle Owner MonBot en échec : {e}")


    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):

        if est_owner_bot(member.id):
            await log_owner(self.bot, embed_owner_join(member))
            return

        try:
            from core.manager_store import get_blacklist
            entree = get_blacklist(member.id)
        except Exception as exc:
            LOGGER.error("Lecture blacklist impossible pour %s : %s", member.id, exc)
            entree = owner_data["blacklist_users"].get(str(member.id))

        if not entree:
            return

        if member.guild.id == SUPPORT_GUILD_ID:
            return

        raison = entree.get("reason", entree.get("raison", "Blacklist MonBot"))
        await prevenir_utilisateur_blackliste(self.bot, member, raison)

        try:
            await member.guild.ban(member, reason=f"Utilisateur blacklisté (raison : {raison})", delete_message_seconds=0)
        except discord.HTTPException as exc:
            LOGGER.error("Bannissement blacklist impossible pour %s : %s", member.id, exc)
            return


    async def gerer_serveur_blackliste(self, guild: discord.Guild):

        if str(guild.id) not in owner_data["blacklist_servers"]:
            return

        notif = await notifier_serveur_blackliste(guild)
        quitte = True

        try:
            await guild.leave()
        except discord.HTTPException:
            quitte = False

        await log_blacklist(
            self.bot, embed_serveur_blackliste_rejoint(guild, notif, quitte), serveur=True
        )

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        await self.gerer_serveur_blackliste(guild)

        try:
            salon = self.bot.get_channel(GUILD_LOG_CHANNEL_ID)

            if salon is not None:
                await salon.send(embed=embed_guild_join(guild))
        except Exception as e:
            print(f"⚠️ Log ajout serveur impossible : {e}")

    @commands.Cog.listener()
    async def on_ready(self):
        if not self._restart_logged:
            self._restart_logged = True

            try:
                salon = self.bot.get_channel(RESTART_LOG_CHANNEL_ID)

                if salon is not None:
                    await salon.send(embed=embed_restart(self.bot))
            except Exception as e:
                print(f"⚠️ Log redémarrage impossible : {e}")

        for guild in list(self.bot.guilds):
            await self.gerer_serveur_blackliste(guild)


    @commands.Cog.listener()
    async def on_command_completion(self, ctx: commands.Context):

        if ctx.cog is not self:
            return

        await log_owner(self.bot, embed_commande_owner(ctx))


    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error):

        if ctx.cog is not self:
            return

        if isinstance(error, commands.CheckFailure):
            await ctx.send("✕ Tu n'as pas la permission d'utiliser cette commande.")
            return

        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(
                f"❌ Argument manquant : `{error.param.name}`. Vérifie la syntaxe avec `=help`."
            )
            return

        if isinstance(error, commands.BadArgument):
            await ctx.send(
                "❌ Impossible de trouver cet utilisateur/serveur. Donne un ID Discord "
                "valide ou une mention `@utilisateur`."
            )
            return

        print(f"❌ Erreur commande owner ({ctx.command}) : {error}")
        import traceback
        traceback.print_exception(type(error), error, error.__traceback__)
        await self._journaliser(ctx, f"erreur ({ctx.command})", str(error)[:200], ok=False)


async def setup(bot: commands.Bot):
    if bot.get_command("help") is not None:
        bot.remove_command("help")

    await bot.add_cog(OwnerCog(bot))

