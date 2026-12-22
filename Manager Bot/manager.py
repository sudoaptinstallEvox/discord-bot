## By j6hf - manager.py
## Pas de betises avec mon bot

import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import discord
from discord.ext import commands

from core import manager_store, ui

LOGGER = logging.getLogger("monbot.manager")
CONFIG_PATH = Path(__file__).resolve().parent / "log" / "bot.json"
PREMIUM_DURATION_SECONDS = 30 * 24 * 60 * 60
DEVLOG_CHANNEL_ID = int(os.environ.get("DEVLOG_CHANNEL_ID") or 0)
USER_MENTION = re.compile(r"^<@!?(\d{5,22})>$")


class ManagerConfigurationError(ValueError):
    pass


def load_config():
    try:
        value = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ManagerConfigurationError("Fichier log/bot.json illisible.") from exc
    if not isinstance(value, dict):
        raise ManagerConfigurationError("log/bot.json doit contenir un objet JSON.")
    config = {
        "Token": os.environ.get("MANAGER_BOT_TOKEN", "").strip(),
        "BotID": value.get("BotID"),
        "GuildID": value.get("GuildID"),
        "founderID": value.get("founderID"),
        "Prefix": value.get("Prefix"),
    }
    if not config["Token"]:
        raise ManagerConfigurationError("La variable MANAGER_BOT_TOKEN est manquante.")
    for key in ("BotID", "GuildID", "founderID"):
        raw = config[key]
        if (not isinstance(raw, (str, int)) or len(str(raw)) > 22
                or not str(raw).isascii() or not str(raw).isdecimal()):
            raise ManagerConfigurationError(f"{key} doit être un identifiant Discord numérique.")
        number = int(raw)
        if not 0 < number < 2**64:
            raise ManagerConfigurationError(f"{key} est invalide.")
        config[key] = number
    if config["Prefix"] != "&":
        raise ManagerConfigurationError("Prefix doit être '&'.")
    config["Token"] = config["Token"].strip()
    return config


def parse_user_id(value):
    value = (value or "").strip()
    mention = USER_MENTION.fullmatch(value)
    raw_id = mention.group(1) if mention else value
    if not raw_id.isascii() or not raw_id.isdecimal():
        return None
    if len(raw_id) > 22:
        return None
    user_id = int(raw_id)
    return user_id if 0 < user_id < 2**64 else None


def _update_embed(update):
    details = str(update.get("details") or "")
    lines = [line.strip(" •\t") for line in details.replace(";", "\n").splitlines()]
    description = "\n".join(f"• {line}" for line in lines if line) or details
    embed = ui.embed(
        f"Mise à jour MonBot · #{update.get('id', '?')}",
        description[:3900],
        sous_titre="Journal des améliorations",
    )
    created_at = update.get("created_at")
    embed.timestamp = (
        datetime.fromtimestamp(created_at, timezone.utc)
        if isinstance(created_at, (int, float)) and not isinstance(created_at, bool)
        else discord.utils.utcnow()
    )
    return embed


class ManagerBot(commands.Bot):
    def __init__(self, config):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(
            command_prefix=config["Prefix"],
            intents=intents,
            help_command=None,
        )
        self.config = config
        self.founder_id = config["founderID"]
        self.guild_id = config["GuildID"]
        self.bot_id = config["BotID"]
        self.started_at = time.monotonic()

    async def on_message(self, message):
        if message.author.bot or message.author.id != self.founder_id:
            return
        if message.guild is None or message.guild.id != self.guild_id:
            return
        await self.process_commands(message)

    async def on_guild_join(self, guild):
        if guild.id == self.guild_id:
            return
        try:
            await guild.leave()
        except discord.HTTPException as exc:
            LOGGER.error("Impossible de quitter le serveur non autorisé %s : %s", guild.id, exc)

    async def on_ready(self):
        if self.user is None:
            return
        if self.user.id != self.bot_id:
            LOGGER.error("BotID ne correspond pas au compte connecté.")
            await self.close()
            return
        ui.definir_bot(self)
        try:
            ui.definir_emojis_application(await self.fetch_application_emojis())
        except discord.HTTPException as exc:
            LOGGER.error("Chargement des emojis Manager impossible : %s", exc)
        for guild in tuple(self.guilds):
            if guild.id != self.guild_id:
                try:
                    await guild.leave()
                except discord.HTTPException as exc:
                    LOGGER.error("Impossible de quitter le serveur non autorisé %s : %s", guild.id, exc)
        if self.get_guild(self.guild_id) is None:
            LOGGER.error("Le bot Manager n’est pas présent sur son GuildID configuré.")
            await self.close()

    async def _resolve_user(self, target):
        user_id = parse_user_id(target)
        if user_id is None:
            return None
        user = self.get_user(user_id)
        if user is None:
            try:
                user = await self.fetch_user(user_id)
            except discord.NotFound:
                return None
        return user

    async def _set_support_role(self, user_id, enabled):
        guild = self.get_guild(self.guild_id)
        if guild is None:
            return False
        member = guild.get_member(user_id)
        if member is None:
            try:
                member = await guild.fetch_member(user_id)
            except discord.NotFound:
                return True
            except discord.HTTPException as exc:
                LOGGER.error("Vérification du rôle Premium impossible pour %s : %s", user_id, exc)
                return False
        from cogs.premium import PREMIUM_ROLE_ID

        role = guild.get_role(PREMIUM_ROLE_ID)
        me = guild.me
        if role is None or me is None or not me.guild_permissions.manage_roles or role >= me.top_role:
            LOGGER.error("Rôle Premium inaccessible dans le GuildID configuré.")
            return False
        if enabled and role not in member.roles:
            try:
                await member.add_roles(role, reason="Premium attribué par Manager Bot")
            except discord.HTTPException as exc:
                LOGGER.error("Attribution du rôle Premium impossible pour %s : %s", user_id, exc)
                return False
        elif not enabled and role in member.roles:
            try:
                await member.remove_roles(role, reason="Premium retiré par Manager Bot")
            except discord.HTTPException as exc:
                LOGGER.error("Retrait du rôle Premium impossible pour %s : %s", user_id, exc)
                return False
        return True


def _founder_only(ctx):
    return (
        ctx.author.id == ctx.bot.founder_id
        and ctx.guild is not None
        and ctx.guild.id == ctx.bot.guild_id
    )


def register_commands(manager):
    @manager.command(name="help")
    async def help_command(ctx):
        embed = ui.embed(
            "Manager Bot",
            "**Premium**\n"
            "`&premium add @user|ID` — accorder 30 jours\n"
            "`&premium extend @user|ID [jours]` — prolonger le Premium\n"
            "`&premium remove @user|ID` — retirer le Premium\n"
            "`&premium check @user|ID` — vérifier un compte\n"
            "`&premium list` — afficher les comptes actifs\n\n"
            "**Blacklist globale**\n"
            "`&bl add @user|ID [raison]` — bannir sur les serveurs MonBot\n"
            "`&bl remove @user|ID` — retirer de la blacklist\n"
            "`&bl list` — afficher la blacklist\n"
            "`&bl check @user|ID` — vérifier un utilisateur\n\n"
            "**Maintenance**\n"
            "`&maintenance start` — informer les propriétaires par DM\n"
            "`&maintenance stop` — annoncer la fin de maintenance\n"
            "`&maintenance status` — voir l’état actuel\n\n"
            "**Mises à jour**\n"
            "`&update note <détails>` — enregistrer et publier au salon devlog\n"
            "`&update latest` — afficher la dernière mise à jour\n"
            "`&update list` — historique des mises à jour\n"
            "`&update_server` — publier la dernière mise à jour dans chaque serveur\n"
            "`&job <id>` — consulter l’état d’une diffusion\n\n"
            "**Bot Manager**\n"
            "`&status` — état et latence du bot"
        )
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @manager.group(name="premium", invoke_without_command=True)
    async def premium_group(ctx):
        await ctx.send("Utilise `&premium add`, `&premium remove` ou `&premium list`.")

    @premium_group.command(name="add")
    async def premium_add(ctx, target: str):
        user = await manager._resolve_user(target)
        if user is None:
            await ctx.send("Utilisateur introuvable. Utilise une mention ou un ID.")
            return
        if user.bot:
            await ctx.send("Le Premium ne peut pas être attribué à un bot.")
            return
        if manager_store.get_premium(user.id):
            await ctx.send("Cet utilisateur a déjà un Premium actif.")
            return
        expires_at = int(time.time()) + PREMIUM_DURATION_SECONDS
        manager_store.add_premium(user.id, expires_at, ctx.author.id)
        role_added = await manager._set_support_role(user.id, True)
        try:
            await user.send(
                f"Ton Premium MonBot est activé jusqu’au <t:{expires_at}:D>."
            )
        except discord.HTTPException:
            pass
        status = "Le rôle support a été mis à jour." if role_added else "Le rôle support reste à vérifier."
        await ctx.send(
            f"Premium activé pour <@{user.id}> jusqu’au <t:{expires_at}:D>. {status}",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @premium_group.command(name="remove")
    async def premium_remove(ctx, target: str):
        user = await manager._resolve_user(target)
        if user is None:
            user_id = parse_user_id(target)
            if user_id is None:
                await ctx.send("Utilisateur introuvable. Utilise une mention ou un ID.")
                return
        else:
            if user.bot:
                await ctx.send("Le Premium ne peut pas être retiré à un bot.")
                return
            user_id = user.id
        if not manager_store.remove_premium(user_id):
            await ctx.send("Aucun Premium actif n’a été trouvé pour cet utilisateur.")
            return
        role_removed = await manager._set_support_role(user_id, False)
        status = "Le rôle support a été retiré." if role_removed else "Le rôle support reste à vérifier."
        await ctx.send(f"Premium retiré pour `{user_id}`. {status}")

    @premium_group.command(name="extend")
    async def premium_extend(ctx, target: str, days: int = 30):
        user = await manager._resolve_user(target)
        if user is None:
            await ctx.send("Utilisateur introuvable. Utilise une mention ou un ID.")
            return
        if user.bot:
            await ctx.send("Le Premium ne peut pas être prolongé pour un bot.")
            return
        try:
            expires_at = manager_store.extend_premium(user.id, days, ctx.author.id)
        except ValueError as exc:
            await ctx.send(str(exc))
            return
        role_added = await manager._set_support_role(user.id, True)
        status = "Le rôle support a été mis à jour." if role_added else "Le rôle support reste à vérifier."
        await ctx.send(
            f"Premium prolongé pour `{user.id}` jusqu’au <t:{expires_at}:D>. {status}",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @premium_group.command(name="list")
    async def premium_list(ctx):
        users = manager_store.list_premium()
        if not users:
            await ctx.send("Aucun Premium actif.")
            return
        lines = [
            f"`{entry['user_id']}` — expire <t:{entry['expires_at']}:D>"
            for entry in users
        ]
        for start in range(0, len(lines), 25):
            embed = ui.embed("Comptes Premium", "\n".join(lines[start:start + 25]))
            await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @manager.group(name="bl", invoke_without_command=True)
    async def blacklist_group(ctx):
        await ctx.send("Utilise `&bl add`, `&bl remove` ou `&bl list`.")

    @blacklist_group.command(name="add")
    async def blacklist_add(ctx, target: str, *, reason="Blacklist MonBot"):
        user = await manager._resolve_user(target)
        if user is None:
            await ctx.send("Utilisateur introuvable. Utilise une mention ou un ID.")
            return
        if user.bot:
            await ctx.send("Un bot ne peut pas être ajouté à cette blacklist.")
            return
        if not manager_store.add_blacklist(user.id, reason, ctx.author.id):
            await ctx.send("Cet utilisateur est déjà blacklisté.")
            return
        try:
            await user.send(
                "Ton accès à MonBot est suspendu. Si tu souhaites contester cette décision, "
                "contacte l’équipe sur le serveur de support."
            )
        except discord.HTTPException:
            pass
        await ctx.send(
            f"`{user.id}` ajouté à la blacklist. MonBot le bannira de ses serveurs "
            "lors de la prochaine vérification ou à sa prochaine arrivée."
        )

    @blacklist_group.command(name="remove")
    async def blacklist_remove(ctx, target: str):
        user = await manager._resolve_user(target)
        user_id = user.id if user is not None else parse_user_id(target)
        if user is not None and user.bot:
            await ctx.send("Un bot ne peut pas être retiré de cette blacklist.")
            return
        if user_id is None:
            await ctx.send("Utilisateur introuvable. Utilise une mention ou un ID.")
            return
        if not manager_store.remove_blacklist(user_id):
            await ctx.send("Cet utilisateur n’est pas blacklisté.")
            return
        await ctx.send(f"`{user_id}` retiré de la blacklist. Les bannissements existants restent manuels.")

    @blacklist_group.command(name="list")
    async def blacklist_list(ctx):
        users = manager_store.list_blacklist()
        if not users:
            await ctx.send("La blacklist est vide.")
            return
        lines = [
            f"`{entry['user_id']}` — {entry['reason'][:120]}"
            for entry in users
        ]
        for start in range(0, len(lines), 15):
            embed = ui.embed("Blacklist globale", "\n".join(lines[start:start + 15]))
            await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @blacklist_group.command(name="check")
    async def blacklist_check(ctx, target: str):
        user_id = parse_user_id(target)
        if user_id is None:
            await ctx.send("Identifiant invalide. Utilise une mention ou un ID.")
            return
        entry = manager_store.get_blacklist(user_id)
        if entry is None:
            await ctx.send(f"`{user_id}` n’est pas blacklisté.")
        else:
            await ctx.send(
                f"`{user_id}` est blacklisté depuis <t:{entry['created_at']}:D>. "
                f"Raison : {entry['reason'][:400]}",
                allowed_mentions=discord.AllowedMentions.none(),
            )

    @premium_group.command(name="check")
    async def premium_check(ctx, target: str):
        user_id = parse_user_id(target)
        if user_id is None:
            await ctx.send("Identifiant invalide. Utilise une mention ou un ID.")
            return
        entry = manager_store.get_premium(user_id)
        if entry is None:
            await ctx.send(f"`{user_id}` n’a pas de Premium actif.")
            return
        await ctx.send(
            f"`{user_id}` a un Premium actif jusqu’au <t:{entry['expires_at']}:D>.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @manager.group(name="maintenance", invoke_without_command=True)
    async def maintenance_group(ctx):
        active = manager_store.get_manager_state("maintenance", False)
        await ctx.send(
            f"Maintenance : {'active' if active else 'inactive'}. "
            "Utilise `&maintenance start`, `stop` ou `status`."
        )

    @maintenance_group.command(name="status")
    async def maintenance_status(ctx):
        active = manager_store.get_manager_state("maintenance", False)
        await ctx.send(f"Maintenance actuellement {'active' if active else 'inactive'}.")

    @maintenance_group.command(name="start")
    async def maintenance_start(ctx):
        if manager_store.get_manager_state("maintenance", False):
            await ctx.send("La maintenance est déjà active.")
            return
        manager_store.set_manager_state("maintenance", True)
        action_id = manager_store.queue_manager_action(
            "maintenance_start", {}, ctx.author.id
        )
        await ctx.send(
            f"Maintenance activée. La notification aux propriétaires est en cours (job `{action_id}`)."
        )

    @maintenance_group.command(name="stop")
    async def maintenance_stop(ctx):
        if not manager_store.get_manager_state("maintenance", False):
            await ctx.send("La maintenance n’est pas active.")
            return
        manager_store.set_manager_state("maintenance", False)
        action_id = manager_store.queue_manager_action(
            "maintenance_stop", {}, ctx.author.id
        )
        await ctx.send(
            f"Maintenance terminée. La notification aux propriétaires est en cours (job `{action_id}`)."
        )

    @manager.group(name="update", invoke_without_command=True)
    async def update_group(ctx):
        update = manager_store.latest_update()
        if update is None:
            await ctx.send("Aucune mise à jour enregistrée. Utilise `&update note <détails>`. ")
            return
        await ctx.send(embed=_update_embed(update), allowed_mentions=discord.AllowedMentions.none())

    @update_group.command(name="note")
    async def update_note(ctx, *, details: str):
        try:
            update = manager_store.add_update(details, ctx.author.id)
        except ValueError as exc:
            await ctx.send(str(exc))
            return
        devlog = manager.get_channel(DEVLOG_CHANNEL_ID)
        if devlog is None:
            try:
                devlog = await manager.fetch_channel(DEVLOG_CHANNEL_ID)
            except discord.HTTPException as exc:
                LOGGER.error("Salon devlog inaccessible : %s", exc)
        if not isinstance(devlog, discord.TextChannel) or devlog.guild.id != manager.guild_id:
            await ctx.send(
                f"Mise à jour #{update['id']} enregistrée, mais le salon devlog est inaccessible."
            )
            return
        try:
            message = await devlog.send(
                embed=_update_embed(update),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            manager_store.set_update_devlog_message(update["id"], message.id)
            await ctx.send(f"Mise à jour #{update['id']} enregistrée et publiée dans le devlog.")
        except discord.HTTPException as exc:
            LOGGER.error("Publication devlog impossible : %s", exc)
            await ctx.send(f"Mise à jour #{update['id']} enregistrée, publication devlog impossible.")

    @update_group.command(name="latest")
    async def update_latest(ctx):
        update = manager_store.latest_update()
        if update is None:
            await ctx.send("Aucune mise à jour enregistrée.")
            return
        await ctx.send(embed=_update_embed(update), allowed_mentions=discord.AllowedMentions.none())

    @update_group.command(name="list")
    async def update_list(ctx):
        updates = manager_store.list_updates(15)
        if not updates:
            await ctx.send("Aucune mise à jour enregistrée.")
            return
        lines = [
            f"`#{entry['id']}` · <t:{entry['created_at']}:D> · "
            f"{entry['details'].splitlines()[0][:130]}"
            for entry in updates
        ]
        for start in range(0, len(lines), 15):
            await ctx.send(
                embed=ui.embed("Historique des mises à jour", "\n".join(lines[start:start + 15])),
                allowed_mentions=discord.AllowedMentions.none(),
            )

    @manager.command(name="update_server")
    async def update_server(ctx):
        update = manager_store.latest_update()
        if update is None:
            await ctx.send("Enregistre d’abord une mise à jour avec `&update note <détails>`. ")
            return
        action_id = manager_store.queue_manager_action(
            "update_server", update, ctx.author.id
        )
        await ctx.send(
            f"Diffusion #{update['id']} placée en file. Les messages seront publiés dans des salons privés de modération (job `{action_id}`)."
        )

    @manager.command(name="job")
    async def manager_job(ctx, action_id: str):
        if not action_id.isascii() or not action_id.isdecimal() or len(action_id) > 12:
            await ctx.send("Identifiant de job invalide.")
            return
        action = manager_store.get_manager_action(int(action_id))
        if action is None:
            await ctx.send("Job introuvable.")
            return
        await ctx.send(
            f"Job `{action['id']}` — état : **{action['status']}**\n"
            f"{(action.get('result') or 'En attente de MonBot.')[:1600]}"
        )

    @manager.command(name="status")
    async def manager_status(ctx):
        uptime = int(time.monotonic() - manager.started_at)
        hours, remainder = divmod(uptime, 3600)
        minutes, seconds = divmod(remainder, 60)
        await ctx.send(
            embed=ui.embed(
                "État de Manager Bot",
                f"Latence : `{manager.latency * 1000:.0f} ms`\n"
                f"Serveur autorisé : `{ctx.guild.name}`\n"
                f"Démarré depuis : `{hours} h {minutes} min {seconds} s`",
            )
        )


def main():
    logging.basicConfig(level=logging.ERROR)
    try:
        config = load_config()
    except ManagerConfigurationError as exc:
        LOGGER.error("Configuration Manager invalide : %s", exc)
        return
    manager = ManagerBot(config)
    manager.add_check(_founder_only)
    register_commands(manager)
    try:
        manager.run(config["Token"], log_handler=None)
    except (discord.LoginFailure, discord.HTTPException, OSError) as exc:
        LOGGER.error("Démarrage du Manager Bot impossible : %s", exc)


if __name__ == "__main__":
    main()
