## By j6hf - moderation.py
## Pas de betises avec mon bot

import asyncio
import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.erreurs import gerer_erreur_permission, message_erreur


def peut_sanctionner(interaction: discord.Interaction, membre: discord.Member,
                     permission: str) -> str | None:
    if interaction.guild is None:
        return "❌ Lance cette commande dans un serveur Discord, pas en message privé."

    if membre.id == interaction.guild.owner_id:
        return "❌ Impossible de sanctionner le propriétaire du serveur."

    if not getattr(interaction.user.guild_permissions, permission, False):
        nom = "Bannir des membres" if permission == "ban_members" else "Expulser des membres"
        return f"❌ La permission Discord **{nom}** est requise."

    if interaction.client.user is not None and membre.id == interaction.client.user.id:
        return "❌ Je ne peux pas me sanctionner moi-même."

    bot_user = getattr(interaction.client, "user", None)
    bot_membre = interaction.guild.get_member(bot_user.id) if bot_user else None
    if bot_membre is None:
        return "❌ Je ne peux pas vérifier ma position dans la hiérarchie des rôles."

    if membre.top_role >= bot_membre.top_role:
        return "❌ Je ne peux pas sanctionner ce membre : son rôle le plus haut est au-dessus (ou égal à) le mien."

    if membre.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
        return "❌ Tu ne peux pas sanctionner un membre ayant un rôle égal ou supérieur au tien."

    return None


def raison_audit(raison: str, auteur: discord.abc.User) -> str:
    texte = " ".join((raison or "Aucune raison fournie").split())
    attribution = f"par {auteur} ({auteur.id})"
    maximum = max(0, 512 - len(attribution) - 3)
    texte = texte[:maximum].rstrip() or "Aucune raison"
    return f"{texte} — {attribution}"[:512]


def extraire_id_utilisateur(valeur: str) -> int | None:
    match = re.fullmatch(r"\s*<?@!?(\d+)>?\s*", str(valeur))
    return int(match.group(1)) if match else None


async def resoudre_membre(guild: discord.Guild, valeur: str) -> discord.Member | None:
    user_id = extraire_id_utilisateur(valeur)
    if user_id is None:
        return None
    member = guild.get_member(user_id)
    if member is not None:
        return member
    try:
        return await guild.fetch_member(user_id)
    except discord.HTTPException:
        return None


@app_commands.command(name="ban", description="Bannir un membre du serveur")
@app_commands.describe(membre="Mention ou identifiant de la personne à bannir", raison="La raison du bannissement")
@app_commands.default_permissions(ban_members=True)
@app_commands.guild_only()
async def ban_command(
    interaction: discord.Interaction,
    membre: str,
    raison: str = "Aucune raison fournie"
):

    membre = await resoudre_membre(interaction.guild, membre)
    if membre is None:
        await interaction.response.send_message("Personne introuvable dans ce serveur. Indique une mention ou un identifiant valide.", ephemeral=True)
        return

    erreur = peut_sanctionner(interaction, membre, "ban_members")

    if erreur:
        await interaction.response.send_message(erreur, ephemeral=True)
        return

    try:
        await membre.ban(reason=raison_audit(raison, interaction.user))
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Permissions insuffisantes pour bannir ce membre.",
            ephemeral=True
        )
        return
    except discord.HTTPException as e:
        await interaction.response.send_message(
            f"❌ Impossible de bannir ce membre : `{message_erreur(e)}`",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        f"🔨 {membre.mention} a été banni. **Raison :** {raison}"
    )


ban_command.error(gerer_erreur_permission)


@app_commands.command(name="kick", description="Expulser un membre du serveur")
@app_commands.describe(membre="Mention ou identifiant de la personne à expulser", raison="La raison de l'expulsion")
@app_commands.default_permissions(kick_members=True)
@app_commands.guild_only()
async def kick_command(
    interaction: discord.Interaction,
    membre: str,
    raison: str = "Aucune raison fournie"
):

    membre = await resoudre_membre(interaction.guild, membre)
    if membre is None:
        await interaction.response.send_message("Personne introuvable dans ce serveur. Indique une mention ou un identifiant valide.", ephemeral=True)
        return

    erreur = peut_sanctionner(interaction, membre, "kick_members")

    if erreur:
        await interaction.response.send_message(erreur, ephemeral=True)
        return

    try:
        await membre.kick(reason=raison_audit(raison, interaction.user))
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Permissions insuffisantes pour expulser ce membre.",
            ephemeral=True
        )
        return
    except discord.HTTPException as e:
        await interaction.response.send_message(
            f"❌ Impossible d'expulser ce membre : `{message_erreur(e)}`",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        f"👢 {membre.mention} a été expulsé. **Raison :** {raison}"
    )


kick_command.error(gerer_erreur_permission)


async def purger_messages_sain(salon, nombre: int, check=None) -> list:
    if nombre < 1:
        return []

    limite_id = int((time.time() - 14 * 24 * 60 * 60) * 1000.0 - 1420070400000) << 22

    recents = []
    vieux = []
    tentes = []

    async for m in salon.history(limit=min(5000, nombre * 20) if check is not None else nombre):
        if check is not None and not check(m):
            continue
        tentes.append(m)
        (recents if m.id > limite_id else vieux).append(m)
        if len(tentes) >= nombre:
            break

    for i in range(0, len(recents), 100):
        lot = recents[i:i + 100]
        try:
            await salon.delete_messages(lot)
        except discord.HTTPException as e:
            print(f"⚠️ Suppression groupée (lot {i // 100 + 1}) : {e}")
        if i + 100 < len(recents):
            await asyncio.sleep(1.0)

    for j, m in enumerate(vieux):
        try:
            await m.delete()
        except discord.NotFound:
            pass
        except discord.Forbidden:
            raise
        except discord.HTTPException as e:
            print(f"⚠️ Suppression d'un message de plus de 14 jours : {e}")
        if j + 1 < len(vieux):
            await asyncio.sleep(0.5)

    return tentes


@app_commands.command(name="clear", description="Supprime un nombre de messages dans le salon")
@app_commands.describe(nombre="Nombre de messages à supprimer (entre 1 et 1000)", membre="Mention ou identifiant facultatif pour filtrer les messages")
@app_commands.default_permissions(manage_messages=True)
@app_commands.guild_only()
async def clear_command(
    interaction: discord.Interaction,
    nombre: app_commands.Range[int, 1, 1000],
    membre: str | None = None,
):

    if interaction.guild is None or interaction.channel is None:
        await interaction.response.send_message(
            "❌ Lance cette commande dans un serveur Discord, pas en message privé.",
            ephemeral=True
        )
        return

    if not interaction.user.guild_permissions.manage_messages:
        await interaction.response.send_message(
            "❌ La permission Discord **Gérer les messages** est requise.",
            ephemeral=True,
        )
        return

    if not interaction.channel.permissions_for(interaction.guild.me).manage_messages:
        await interaction.response.send_message(
            "❌ Je n'ai pas la permission `Gérer les messages` dans ce salon.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    try:
        member_id = extraire_id_utilisateur(membre) if membre else None
        if membre and member_id is None:
            await interaction.followup.send("Indique une mention ou un identifiant Discord valide.", ephemeral=True)
            return
        filtre = (lambda message: message.author.id == member_id) if member_id else None
        supprimes = await purger_messages_sain(interaction.channel, nombre, filtre)
    except discord.Forbidden:
        await interaction.followup.send(
            "❌ Permissions insuffisantes pour supprimer des messages ici.",
            ephemeral=True
        )
        return
    except discord.HTTPException as e:
        await interaction.followup.send(
            f"❌ Erreur lors de la suppression des messages : {message_erreur(e)}",
            ephemeral=True
        )
        return

    try:
        confirmation = await interaction.followup.send(
            f"🧹 {len(supprimes)} message(s) supprimé(s).",
            ephemeral=True
        )
    except discord.HTTPException:
        return
    await asyncio.sleep(4)
    try:
        await confirmation.delete()
    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
        pass


clear_command.error(gerer_erreur_permission)


class ModerationCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(ModerationCog(bot))
