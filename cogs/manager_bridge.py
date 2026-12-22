## By j6hf - manager_bridge.py
## Pas de betises avec mon bot

import asyncio
import logging
from datetime import datetime, timezone

import discord
from discord.ext import commands, tasks

from core import manager_store, ui

LOGGER = logging.getLogger("monbot.manager_bridge")
MODERATOR_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_messages",
    "manage_channels",
    "moderate_members",
)
UPDATE_CHANNEL_NAMES = {"annonces-bot", "bot-actualites", "bot-updates"}


def _moderator_role(role):
    return any(getattr(role.permissions, name, False) for name in MODERATOR_PERMISSIONS)


def _safe_update_channel(channel, guild):
    if not isinstance(channel, discord.TextChannel):
        return False
    if channel.name not in UPDATE_CHANNEL_NAMES:
        return False
    if channel.overwrites_for(guild.default_role).view_channel is not False:
        return False
    for target, overwrite in channel.overwrites.items():
        if overwrite.view_channel is not True:
            continue
        if isinstance(target, discord.Role) and _moderator_role(target):
            continue
        if isinstance(target, discord.Member) and target.id == getattr(guild.me, "id", None):
            continue
        return False
    return True


async def _update_channel(guild):
    for channel in guild.text_channels:
        if _safe_update_channel(channel, guild):
            permissions = channel.permissions_for(guild.me)
            if permissions.send_messages and permissions.embed_links:
                return channel
    me = guild.me
    if me is None or not me.guild_permissions.manage_channels:
        return None
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        me: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            embed_links=True,
        ),
    }
    moderator_roles = [
        role for role in guild.roles
        if not role.is_default()
        and not role.permissions.administrator
        and _moderator_role(role)
    ][-90:]
    for role in moderator_roles:
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            embed_links=True,
        )
    try:
        return await guild.create_text_channel(
            "annonces-bot",
            topic="Mises à jour de MonBot · accès réservé à la modération",
            overwrites=overwrites,
            reason="Créer un salon privé pour les mises à jour de MonBot",
        )
    except discord.HTTPException as exc:
        LOGGER.error("Création du salon de mise à jour impossible sur %s : %s", guild.id, exc)
        return None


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


class ManagerBridge(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.process_queue.start()

    def cog_unload(self):
        self.process_queue.cancel()

    @tasks.loop(seconds=5)
    async def process_queue(self):
        try:
            actions = await asyncio.to_thread(manager_store.claim_manager_actions, 3)
        except Exception:
            LOGGER.exception("Lecture de la file Manager impossible.")
            return
        for action in actions:
            try:
                if action["action"] in {"maintenance_start", "maintenance_stop"}:
                    result = await self._maintenance(action)
                elif action["action"] == "update_server":
                    result = await self._broadcast_update(action["payload"])
                else:
                    result = "Action Manager inconnue."
                    await asyncio.to_thread(
                        manager_store.finish_manager_action,
                        action["id"], "failed", result,
                    )
                    continue
                await asyncio.to_thread(
                    manager_store.finish_manager_action,
                    action["id"], "done" if result.startswith("OK") else "partial", result,
                )
            except Exception as exc:
                LOGGER.exception("Action Manager %s en échec.", action.get("id"))
                try:
                    await asyncio.to_thread(
                        manager_store.finish_manager_action,
                        action["id"], "failed", str(exc),
                    )
                except Exception:
                    LOGGER.exception("Impossible d’enregistrer l’échec Manager.")

    @process_queue.before_loop
    async def before_process_queue(self):
        await self.bot.wait_until_ready()

    async def _owners(self):
        owners = {}
        for guild in self.bot.guilds:
            owner_id = guild.owner_id
            if owner_id:
                owners.setdefault(owner_id, []).append(guild.name)
        return owners

    async def _maintenance(self, action):
        starting = action["action"] == "maintenance_start"
        title = "Maintenance de MonBot" if starting else "Fin de la maintenance MonBot"
        description = (
            "Nous intervenons actuellement sur MonBot. Certains systèmes peuvent rencontrer des bugs ou ne pas fonctionner complètement. Nous en sommes désolés et faisons le nécessaire pour rétablir le service au plus vite."
            if starting else
            "La période de maintenance est terminée. Si tu rencontres encore un problème, contacte l’équipe sur le serveur officiel de support."
        )
        embed = ui.embed(title, description, sous_titre="Information de service")
        sent = 0
        failed = 0
        owners = await self._owners()
        for owner_id in owners:
            user = self.bot.get_user(owner_id)
            try:
                if user is None:
                    user = await self.bot.fetch_user(owner_id)
                await user.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
                sent += 1
                await asyncio.sleep(0.35)
            except discord.HTTPException:
                failed += 1
        status = "OK" if not failed else "PARTIEL"
        result = f"{status} · {sent} propriétaire(s) averti(s), {failed} DM indisponible(s) sur {len(owners)}."
        LOGGER.info("Maintenance %s : %s", "démarrée" if starting else "terminée", result)
        return result

    async def _broadcast_update(self, update):
        if not isinstance(update, dict) or not update.get("details"):
            return "Aucune mise à jour valide à diffuser."
        embed = _update_embed(update)
        sent = 0
        failed = []
        for guild in tuple(self.bot.guilds):
            channel = await _update_channel(guild)
            if channel is None:
                failed.append(f"{guild.id}: aucun salon privé ou permission de création")
                continue
            try:
                await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
                sent += 1
            except discord.HTTPException as exc:
                LOGGER.error("Publication mise à jour impossible sur %s : %s", guild.id, exc)
                failed.append(f"{guild.id}: envoi impossible")
        status = "OK" if not failed else "PARTIEL"
        result = f"{status} · annonce envoyée sur {sent}/{len(self.bot.guilds)} serveur(s)."
        if failed:
            result += " Serveurs ignorés : " + ", ".join(failed[:20])
        return result


async def setup(bot):
    await bot.add_cog(ManagerBridge(bot))
