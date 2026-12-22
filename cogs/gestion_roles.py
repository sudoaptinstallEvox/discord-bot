## By j6hf - gestion_roles.py
## Pas de betises avec mon bot

import discord
from discord import app_commands
from discord.ext import commands

from core.groupes_slash import role_group
from core.erreurs import gerer_erreur_permission, message_erreur

masses_en_cours: set[int] = set()


def role_est_valide(role: discord.Role) -> str | None:
    if not role.is_assignable():
        return (
            "❌ Je ne peux pas gérer ce rôle. Il doit être **sous** le rôle "
            "du bot dans la hiérarchie, et ne doit pas être un rôle géré "
            "par une intégration (ni @everyone)."
        )

    return None


def role_owner_refuse(guild: discord.Guild, role: discord.Role) -> str | None:
    try:
        from cogs.permissions import get_role_owner
        rid = get_role_owner(guild.id) if guild is not None else None
    except Exception:
        return None

    if rid and role is not None and role.id == int(rid):
        return (
            "❌ Le rôle **Owner MonBot** est réservé au système du bot : "
            "il s'obtient uniquement via la commande `=owner role` "
            "(réservée aux Owners MonBot)."
        )

    return None


@role_group.command(name="ajouter", description="Ajouter un rôle à un membre")
@app_commands.describe(membre="Le membre concerné", role="Le rôle à ajouter")
async def role_ajouter(interaction: discord.Interaction, membre: discord.Member, role: discord.Role):

    erreur = role_est_valide(role) or role_owner_refuse(interaction.guild, role)

    if erreur:
        await interaction.response.send_message(erreur, ephemeral=True)
        return

    if (interaction.guild is not None
            and isinstance(interaction.user, discord.Member)
            and interaction.user.id != interaction.guild.owner_id
            and role.position >= interaction.user.top_role.position
            and role not in interaction.user.roles):
        await interaction.response.send_message(
            "❌ Tu ne peux pas donner un rôle égal ou supérieur à ton rôle le plus haut.",
            ephemeral=True
        )
        return

    if role in membre.roles:
        await interaction.response.send_message(
            f"ℹ️ {membre.mention} a déjà le rôle {role.mention}.",
            ephemeral=True
        )
        return

    try:
        await membre.add_roles(role, reason=f"Ajouté par {interaction.user}")
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Permissions insuffisantes pour ajouter ce rôle.",
            ephemeral=True
        )
        return
    except discord.HTTPException as e:
        await interaction.response.send_message(
            f"❌ Impossible d'ajouter ce rôle : `{message_erreur(e)}`",
            ephemeral=True
        )
        return

    await interaction.response.send_message(f"✓ {role.mention} ajouté à {membre.mention}.")


role_ajouter.error(gerer_erreur_permission)


@role_group.command(name="retirer", description="Retirer un rôle à un membre")
@app_commands.describe(membre="Le membre concerné", role="Le rôle à retirer")
async def role_retirer(interaction: discord.Interaction, membre: discord.Member, role: discord.Role):

    erreur = role_est_valide(role) or role_owner_refuse(interaction.guild, role)

    if erreur:
        await interaction.response.send_message(erreur, ephemeral=True)
        return

    if (interaction.guild is not None
            and isinstance(interaction.user, discord.Member)
            and interaction.user.id != interaction.guild.owner_id
            and role.position >= interaction.user.top_role.position):
        await interaction.response.send_message(
            "❌ Tu ne peux pas retirer un rôle égal ou supérieur à ton rôle le plus haut.",
            ephemeral=True
        )
        return

    if role not in membre.roles:
        await interaction.response.send_message(
            f"ℹ️ {membre.mention} n'a pas le rôle {role.mention}.",
            ephemeral=True
        )
        return

    try:
        await membre.remove_roles(role, reason=f"Retiré par {interaction.user}")
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Permissions insuffisantes pour retirer ce rôle.",
            ephemeral=True
        )
        return
    except discord.HTTPException as e:
        await interaction.response.send_message(
            f"❌ Impossible de retirer ce rôle : `{message_erreur(e)}`",
            ephemeral=True
        )
        return

    await interaction.response.send_message(f"✓ {role.mention} retiré à {membre.mention}.")


role_retirer.error(gerer_erreur_permission)


@role_group.command(name="masse", description="Ajouter un rôle à tout le monde sur le serveur")
@app_commands.describe(role="Le rôle à donner à tous les membres")
async def role_masse(interaction: discord.Interaction, role: discord.Role):

    guild = interaction.guild

    if guild.id in masses_en_cours:
        await interaction.response.send_message(
            "⚠️ Une opération de rôle en masse est déjà en cours sur ce "
            "serveur. Attends qu'elle se termine avant d'en relancer une.",
            ephemeral=True
        )
        return

    erreur = role_est_valide(role) or role_owner_refuse(guild, role)

    if erreur:
        await interaction.response.send_message(erreur, ephemeral=True)
        return

    if (isinstance(interaction.user, discord.Member)
            and interaction.user.id != guild.owner_id
            and role.position >= interaction.user.top_role.position):
        await interaction.response.send_message(
            "❌ Tu ne peux pas distribuer un rôle égal ou supérieur à ton rôle le plus haut.",
            ephemeral=True
        )
        return

    try:
        from cogs.permissions import role_est_privilegie
        privilegie = role_est_privilegie(role)
    except Exception:
        privilegie = False
    if privilegie:
        await interaction.response.send_message(
            "❌ Ce rôle porte des permissions d'administration : il ne peut "
            "pas être donné en masse.", ephemeral=True
        )
        return

    masses_en_cours.add(guild.id)

    if not interaction.client.intents.members:
        masses_en_cours.discard(guild.id)
        await interaction.response.send_message(
            "⚠️ L'intent `members` n'est pas activé : je ne vois pas les membres, "
            "active-le sur le portail Discord puis redémarre.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        f"⏳ Ajout de {role.mention} à tout le monde en cours (un membre à la fois)... "
        "ça peut prendre du temps sur un gros serveur.",
        ephemeral=True
    )

    donnes = 0
    deja = 0
    erreurs = 0

    try:
        for membre in guild.members:

            if membre.bot:
                continue

            if role in membre.roles:
                deja += 1
                continue

            try:
                await membre.add_roles(role, reason=f"Rôle en masse par {interaction.user}")
                donnes += 1
            except (discord.Forbidden, discord.HTTPException):
                erreurs += 1

    finally:
        masses_en_cours.discard(guild.id)

    try:
        await interaction.followup.send(
            f"✅ Terminé : **{donnes}** membre(s) ont reçu {role.mention}, "
            f"**{deja}** l'avaient déjà, **{erreurs}** erreur(s).",
            ephemeral=True
        )
    except Exception:
        pass


role_masse.error(gerer_erreur_permission)


class GestionRolesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(GestionRolesCog(bot))
