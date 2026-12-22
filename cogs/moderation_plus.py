## By j6hf - moderation_plus.py
## Pas de betises avec mon bot

from datetime import timedelta
import re

import discord
from discord import app_commands
from discord.ext import commands

from core.stockage import (
    MODERATION_STATE_FILE,
    WARNINGS_FILE,
    moderation_state_data,
    sauvegarder_json,
    warnings_data,
)


def _guild(interaction):
    return interaction.guild


def _can_manage(interaction, permission):
    guild = _guild(interaction)
    return bool(guild and getattr(interaction.user.guild_permissions, permission, False))


def _target_ok(interaction, member, permission):
    guild = interaction.guild
    if guild is None:
        return "Cette commande doit être utilisée dans un serveur."
    if not _can_manage(interaction, permission):
        return "Tu n’as pas la permission nécessaire pour cette action."
    if member.id == guild.owner_id or member.id == interaction.user.id:
        return "Cette personne ne peut pas être ciblée par cette action."
    me = guild.me
    if me is None or member.top_role >= me.top_role:
        return "Le rôle le plus élevé de cette personne est au-dessus du mien."
    if interaction.user.id != guild.owner_id and member.top_role >= interaction.user.top_role:
        return "Tu ne peux pas agir sur une personne ayant un rôle égal ou supérieur au tien."
    return None


def _user_id(value):
    match = re.fullmatch(r"\s*<?@!?(\d+)>?\s*", str(value))
    return int(match.group(1)) if match else None


async def _resolve_member(guild, value):
    if isinstance(value, discord.Member):
        return value
    user_id = _user_id(value)
    if user_id is None:
        return None
    member = guild.get_member(user_id)
    if member is not None:
        return member
    try:
        return await guild.fetch_member(user_id)
    except discord.HTTPException:
        return None


def _reason(reason, interaction):
    return f"{(reason or 'Aucun motif indiqué')[:400]} — {interaction.user} ({interaction.user.id})"[:512]


def _parse_duration(value):
    match = re.fullmatch(r"\s*(\d+)\s*(s|sec(?:onde)?s?|m|min(?:ute)?s?|h|heures?|d|jours?)\s*", value.casefold())
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    seconds = amount * (1 if unit.startswith("s") else 60 if unit.startswith("m") else 3600 if unit.startswith("h") else 86400)
    if seconds < 1 or seconds > 7 * 86400:
        return None
    return timedelta(seconds=seconds)


def _warnings(guild_id):
    value = warnings_data.setdefault(str(guild_id), [])
    if not isinstance(value, list):
        warnings_data[str(guild_id)] = []
    return warnings_data[str(guild_id)]


def _warning_embed(title, rows):
    embed = discord.Embed(title=title, colour=discord.Colour.orange())
    for row in rows[:20]:
        embed.add_field(
            name=f"#{row.get('id', '?')} · {row.get('user_tag', row.get('user_id', '?'))}",
            value=f"Motif : {row.get('reason', 'Aucun motif')}\nModérateur : <@{row.get('moderator_id', 0)}> · <t:{row.get('created_at', 0)}:R>",
            inline=False,
        )
    if not rows:
        embed.description = "Aucun avertissement à afficher."
    return embed


class ModerationPlus(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="unban", description="Débannir une personne avec son identifiant")
    @app_commands.describe(user_id="Identifiant Discord de la personne", motif="Motif facultatif")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.guild_only()
    async def unban(self, interaction: discord.Interaction, user_id: str, motif: str = "Aucun motif indiqué"):
        if not _can_manage(interaction, "ban_members"):
            return await interaction.response.send_message("La permission Bannir des membres est requise.", ephemeral=True)
        if not user_id.isdecimal():
            return await interaction.response.send_message("Indique un identifiant Discord valide.", ephemeral=True)
        try:
            user = await self.bot.fetch_user(int(user_id))
            await interaction.guild.unban(user, reason=_reason(motif, interaction))
        except discord.NotFound:
            return await interaction.response.send_message("Cette personne n’est pas bannie de ce serveur.", ephemeral=True)
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message("Le débannissement a échoué. Vérifie mes permissions.", ephemeral=True)
        await interaction.response.send_message(f"{user.mention} a été débanni.")

    mute = app_commands.Group(name="mute", description="Gérer les délais d’un membre")

    @mute.command(name="ajouter", description="Appliquer un délai de 1 minute à 7 jours")
    @app_commands.describe(membre="Mention ou identifiant de la personne", duree="Exemples : 5m, 5 minutes, 2h, 7j", motif="Motif facultatif")
    @app_commands.default_permissions(moderate_members=True)
    async def mute_add(self, interaction: discord.Interaction, membre: str, duree: str, motif: str = "Aucun motif indiqué"):
        membre = await _resolve_member(interaction.guild, membre)
        if membre is None:
            return await interaction.response.send_message("Personne introuvable dans ce serveur. Indique une mention ou un identifiant valide.", ephemeral=True)
        err = _target_ok(interaction, membre, "moderate_members")
        delta = _parse_duration(duree)
        if err or delta is None:
            return await interaction.response.send_message(err or "Durée invalide. Utilise une durée entre 1 minute et 7 jours, par exemple `5m`.", ephemeral=True)
        try:
            await membre.timeout(delta, reason=_reason(motif, interaction))
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message("Impossible d’appliquer le délai. Vérifie la hiérarchie et mes permissions.", ephemeral=True)
        await interaction.response.send_message(f"{membre.mention} est mis en sourdine pendant **{duree}**.")

    @mute.command(name="retirer", description="Retirer le délai d’un membre")
    @app_commands.describe(membre="Mention ou identifiant de la personne", motif="Motif facultatif")
    @app_commands.default_permissions(moderate_members=True)
    async def mute_remove(self, interaction: discord.Interaction, membre: str, motif: str = "Aucun motif indiqué"):
        if not _can_manage(interaction, "moderate_members"):
            return await interaction.response.send_message("La permission Modérer les membres est requise.", ephemeral=True)
        membre = await _resolve_member(interaction.guild, membre)
        if membre is None:
            return await interaction.response.send_message("Personne introuvable dans ce serveur. Indique une mention ou un identifiant valide.", ephemeral=True)
        try:
            await membre.timeout(None, reason=_reason(motif, interaction))
        except (discord.Forbidden, discord.HTTPException):
            return await interaction.response.send_message("Impossible de retirer le délai. Vérifie mes permissions.", ephemeral=True)
        await interaction.response.send_message(f"Le délai de {membre.mention} a été retiré.")

    @mute.command(name="liste", description="Lister les membres actuellement mis en sourdine")
    @app_commands.default_permissions(moderate_members=True)
    async def mute_list(self, interaction: discord.Interaction):
        if not _can_manage(interaction, "moderate_members"):
            return await interaction.response.send_message("La permission Modérer les membres est requise.", ephemeral=True)
        rows = [m for m in interaction.guild.members if m.timed_out_until and m.timed_out_until > discord.utils.utcnow()]
        if not rows:
            return await interaction.response.send_message("Aucun membre n’est actuellement mis en sourdine.", ephemeral=True)
        text = "\n".join(f"{m.mention} · fin <t:{int(m.timed_out_until.timestamp())}:R>" for m in rows[:40])
        await interaction.response.send_message(text, ephemeral=True)

    warn = app_commands.Group(name="warn", description="Gérer les avertissements du serveur")

    @warn.command(name="ajouter", description="Avertir un membre")
    @app_commands.describe(membre="Mention ou identifiant de la personne avertie", motif="Motif de l’avertissement")
    @app_commands.default_permissions(moderate_members=True)
    async def warn_add(self, interaction: discord.Interaction, membre: str, motif: str):
        membre = await _resolve_member(interaction.guild, membre)
        if membre is None:
            return await interaction.response.send_message("Personne introuvable dans ce serveur. Indique une mention ou un identifiant valide.", ephemeral=True)
        err = _target_ok(interaction, membre, "moderate_members")
        if err:
            return await interaction.response.send_message(err, ephemeral=True)
        rows = _warnings(interaction.guild_id)
        item = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1, "user_id": membre.id,
                "user_tag": str(membre), "reason": motif[:500], "moderator_id": interaction.user.id,
                "created_at": int(discord.utils.utcnow().timestamp())}
        rows.append(item)
        del rows[:-5000]
        sauvegarder_json(WARNINGS_FILE, warnings_data)
        await interaction.response.send_message(f"Avertissement **#{item['id']}** enregistré pour {membre.mention}.")

    @warn.command(name="retirer", description="Retirer le dernier avertissement d’un membre")
    @app_commands.describe(membre="Mention ou identifiant de la personne concernée")
    @app_commands.default_permissions(moderate_members=True)
    async def warn_remove(self, interaction: discord.Interaction, membre: str):
        if not _can_manage(interaction, "moderate_members"):
            return await interaction.response.send_message("La permission Modérer les membres est requise.", ephemeral=True)
        user_id = _user_id(membre)
        if user_id is None:
            return await interaction.response.send_message("Indique une mention ou un identifiant Discord valide.", ephemeral=True)
        rows = _warnings(interaction.guild_id)
        item = next((r for r in reversed(rows) if int(r.get("user_id", 0)) == user_id), None)
        if item is None:
            return await interaction.response.send_message("Cette personne n’a aucun avertissement enregistré.", ephemeral=True)
        rows.remove(item)
        sauvegarder_json(WARNINGS_FILE, warnings_data)
        await interaction.response.send_message(f"L’avertissement **#{item['id']}** de <@{user_id}> a été retiré.", ephemeral=True)

    @warn.command(name="check", description="Consulter l’historique d’un membre")
    @app_commands.describe(membre="Mention ou identifiant de la personne")
    @app_commands.default_permissions(moderate_members=True)
    async def warn_check(self, interaction: discord.Interaction, membre: str):
        if not _can_manage(interaction, "moderate_members"):
            return await interaction.response.send_message("La permission Modérer les membres est requise.", ephemeral=True)
        user_id = _user_id(membre)
        if user_id is None:
            return await interaction.response.send_message("Indique une mention ou un identifiant Discord valide.", ephemeral=True)
        member = await _resolve_member(interaction.guild, membre)
        rows = [r for r in _warnings(interaction.guild_id) if int(r.get("user_id", 0)) == user_id]
        await interaction.response.send_message(embed=_warning_embed(f"Avertissements · {member or user_id}", list(reversed(rows))[:20]), ephemeral=True)

    @warn.command(name="liste", description="Afficher les avertissements récents du serveur")
    @app_commands.default_permissions(moderate_members=True)
    async def warn_list(self, interaction: discord.Interaction):
        if not _can_manage(interaction, "moderate_members"):
            return await interaction.response.send_message("La permission Modérer les membres est requise.", ephemeral=True)
        await interaction.response.send_message(embed=_warning_embed("Avertissements récents", list(reversed(_warnings(interaction.guild_id)))[:20]), ephemeral=True)

    async def _change_overwrite(self, interaction, channel, field, value, action):
        if not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message("La permission Gérer les salons est requise.", ephemeral=True)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("Choisis un salon textuel du serveur.", ephemeral=True)
        me = interaction.guild.me
        if me is None or not channel.permissions_for(me).manage_channels:
            return await interaction.response.send_message("Je n’ai pas la permission de modifier ce salon.", ephemeral=True)
        guild_state = moderation_state_data.setdefault(str(interaction.guild_id), {})
        key = f"{channel.id}:{action}"
        saved = guild_state.get(key)
        if value is False:
            if saved is not None:
                return await interaction.response.send_message("Ce salon est déjà verrouillé par cette commande.", ephemeral=True)
            snapshots = []
            for target, overwrite in channel.overwrites.items():
                previous = getattr(overwrite, field)
                snapshots.append({"type": "role" if isinstance(target, discord.Role) else "member", "id": target.id, "value": previous})
            default_overwrite = channel.overwrites_for(interaction.guild.default_role)
            default_previous = getattr(default_overwrite, field)
            if not any(row["type"] == "role" and row["id"] == interaction.guild.default_role.id for row in snapshots):
                snapshots.append({"type": "role", "id": interaction.guild.default_role.id, "value": default_previous})
            guild_state[key] = {"overwrites": snapshots, "synced": bool(channel.permissions_synced)}
            sauvegarder_json(MODERATION_STATE_FILE, moderation_state_data)
            try:
                await channel.set_permissions(interaction.guild.default_role, **{field: False})
                for target, overwrite in list(channel.overwrites.items()):
                    if target == interaction.guild.default_role or getattr(overwrite, field) is False:
                        continue
                    await channel.set_permissions(target, **{field: False})
            except discord.HTTPException:
                return await interaction.response.send_message(
                    "Une partie des permissions a pu être modifiée. L’état précédent est enregistré ; utilise la commande de restauration pour le rétablir.",
                    ephemeral=True,
                )
            return await interaction.response.send_message(f"{channel.mention} est maintenant {('masqué' if field == 'view_channel' else 'verrouillé')}.", ephemeral=True)
        if saved is None:
            return await interaction.response.send_message("Aucun état précédent n’a été enregistré pour ce salon.", ephemeral=True)
        rows = saved.get("overwrites", []) if isinstance(saved, dict) else saved
        try:
            for row in rows:
                target = interaction.guild.get_role(int(row["id"])) if row["type"] == "role" else interaction.guild.get_member(int(row["id"]))
                if target is None and row["type"] == "member":
                    try:
                        target = await interaction.guild.fetch_member(int(row["id"]))
                    except discord.HTTPException:
                        continue
                if target is not None:
                    await channel.set_permissions(target, **{field: row.get("value")})
            if isinstance(saved, dict) and saved.get("synced") and channel.category is not None:
                await channel.edit(sync_permissions=True)
        except discord.HTTPException:
            return await interaction.response.send_message("La restauration est partielle. L’état précédent reste enregistré ; réessaie la commande.", ephemeral=True)
        guild_state.pop(key, None)
        if not guild_state:
            moderation_state_data.pop(str(interaction.guild_id), None)
        sauvegarder_json(MODERATION_STATE_FILE, moderation_state_data)
        await interaction.response.send_message(f"Les permissions précédentes de {channel.mention} ont été restaurées.", ephemeral=True)

    async def _channel_option(self, interaction, channel):
        return channel or interaction.channel

    @app_commands.command(name="lock", description="Verrouiller un salon en mémorisant ses permissions")
    @app_commands.describe(salon="Salon à verrouiller, par défaut le salon actuel")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def lock(self, interaction: discord.Interaction, salon: discord.TextChannel | None = None):
        await self._change_overwrite(interaction, salon or interaction.channel, "send_messages", False, "lock")

    @app_commands.command(name="unlock", description="Restaurer les permissions enregistrées d’un salon")
    @app_commands.describe(salon="Salon à déverrouiller, par défaut le salon actuel")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def unlock(self, interaction: discord.Interaction, salon: discord.TextChannel | None = None):
        await self._change_overwrite(interaction, salon or interaction.channel, "send_messages", True, "lock")

    @app_commands.command(name="hide", description="Masquer un salon en mémorisant ses permissions")
    @app_commands.describe(salon="Salon à masquer, par défaut le salon actuel")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def hide(self, interaction: discord.Interaction, salon: discord.TextChannel | None = None):
        await self._change_overwrite(interaction, salon or interaction.channel, "view_channel", False, "hide")

    @app_commands.command(name="unhide", description="Restaurer les permissions d’accès d’un salon")
    @app_commands.describe(salon="Salon à afficher, par défaut le salon actuel")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def unhide(self, interaction: discord.Interaction, salon: discord.TextChannel | None = None):
        await self._change_overwrite(interaction, salon or interaction.channel, "view_channel", True, "hide")

    @app_commands.command(name="vider-salon", description="Recréer un salon avec ses réglages et ses permissions")
    @app_commands.describe(salon="Salon à recréer, par défaut le salon actuel")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def vider_salon(self, interaction: discord.Interaction, salon: discord.TextChannel | None = None):
        channel = salon or interaction.channel
        bot_member = interaction.guild.me
        if not interaction.user.guild_permissions.manage_channels or bot_member is None or not channel.permissions_for(bot_member).manage_channels:
            return await interaction.response.send_message("La permission Gérer les salons est requise pour toi et le bot.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        clone = None
        try:
            clone = await channel.clone(reason=f"Salon recréé par {interaction.user} ({interaction.user.id})")
            await clone.edit(category=channel.category, position=channel.position)
            await channel.delete(reason=f"Salon recréé par {interaction.user} ({interaction.user.id})")
        except discord.HTTPException:
            if clone is not None:
                try:
                    await clone.delete(reason="Annulation de la recréation du salon")
                except discord.HTTPException:
                    pass
            return await interaction.followup.send("La recréation a échoué. L’ancien salon a été conservé.", ephemeral=True)
        await interaction.followup.send(f"Salon recréé : {clone.mention}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(ModerationPlus(bot))
