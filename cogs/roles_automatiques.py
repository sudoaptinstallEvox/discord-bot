## By j6hf - roles_automatiques.py
## Pas de betises avec mon bot

import asyncio
import logging

import discord
from core import ui
from discord.ext import commands

from core.stockage import autorole_config, sauvegarder_json, AUTOROLE_FILE

MAX_ROLES_AUTO = 25
DELAI_RETRAIT_ROLE_VOCAL = 5
LOGGER = logging.getLogger("mybot.autoroles")
_RETRAITS_VOCAUX: dict[tuple[int, int], asyncio.Task] = {}


def get_roles_auto(guild_id: int) -> list:

    roles = autorole_config.get(str(guild_id), [])

    if not isinstance(roles, list):
        return []

    return roles


def get_roles_vocaux(guild_id: int) -> dict:
    from core.stockage import autorole_vocal_config

    configuration = autorole_vocal_config.get(str(guild_id))
    if not isinstance(configuration, dict):
        return {"role_id": "", "allowed_channel_ids": [], "denied_channel_ids": []}
    allowed = configuration.get("allowed_channel_ids", [])
    denied = configuration.get("denied_channel_ids", [])
    return {
        "role_id": str(configuration.get("role_id") or ""),
        "allowed_channel_ids": [str(value) for value in allowed if str(value).isdecimal()]
        if isinstance(allowed, list) else [],
        "denied_channel_ids": [str(value) for value in denied if str(value).isdecimal()]
        if isinstance(denied, list) else [],
    }


def canal_vocal_autorise(configuration: dict, channel_id) -> bool:
    channel = str(channel_id) if channel_id is not None else ""
    allowed = set(configuration.get("allowed_channel_ids", []))
    denied = set(configuration.get("denied_channel_ids", []))
    return bool(channel and channel in allowed and channel not in denied)


def _annuler_retrait_vocal(key: tuple[int, int]) -> None:
    pending = _RETRAITS_VOCAUX.pop(key, None)
    if pending is not None and not pending.done():
        pending.cancel()


async def _retirer_role_vocal_apres_delai(member: discord.Member, role_id: int) -> None:
    key = (member.guild.id, member.id)
    try:
        await asyncio.sleep(DELAI_RETRAIT_ROLE_VOCAL)
        configuration = get_roles_vocaux(member.guild.id)
        channel = member.voice.channel if member.voice else None
        if (
            configuration["role_id"] != str(role_id)
            or canal_vocal_autorise(configuration, channel.id if channel else None)
        ):
            return
        role = member.guild.get_role(role_id)
        if role is None or role not in member.roles:
            return
        if not role.is_assignable():
            LOGGER.warning(
                "Rôle vocal %s non attribuable dans le serveur %s.",
                role_id,
                member.guild.id,
            )
            return
        await member.remove_roles(role, reason="Rôle vocal automatique")
    except asyncio.CancelledError:
        raise
    except discord.HTTPException:
        LOGGER.exception(
            "Retrait du rôle vocal impossible (%s/%s).",
            member.guild.id,
            member.id,
        )
    finally:
        if _RETRAITS_VOCAUX.get(key) is asyncio.current_task():
            _RETRAITS_VOCAUX.pop(key, None)


class AutoRoleAjoutSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Sélectionner un rôle à ajouter",
            min_values=1,
            max_values=1,
            row=0
        )

    async def callback(self, interaction: discord.Interaction):

        role = self.values[0]
        guild = interaction.guild

        role_ids = get_roles_auto(guild.id)

        if role.id in role_ids:
            await interaction.response.send_message(
                "Ce rôle figure déjà dans la liste.",
                ephemeral=True
            )
            return

        try:
            from cogs.permissions import get_role_owner
            role_owner = get_role_owner(guild.id)
        except Exception:
            role_owner = None

        if role_owner and role.id == role_owner:
            await interaction.response.send_message(
                "Le rôle **Owner MonBot** est réservé aux Owners : il ne peut "
                "pas être attribué automatiquement.",
                ephemeral=True
            )
            return

        if not role.is_assignable():
            await interaction.response.send_message(
                "Attribution impossible. Ce rôle doit être **sous** le "
                "rôle du bot dans la hiérarchie, et ne doit pas être un rôle "
                "géré par une intégration (ni @everyone).",
                ephemeral=True
            )
            return

        if len(role_ids) >= MAX_ROLES_AUTO:
            await interaction.response.send_message(
                f"Vous avez atteint la limite de {MAX_ROLES_AUTO} rôles.",
                ephemeral=True
            )
            return

        role_ids.append(role.id)
        autorole_config[str(guild.id)] = role_ids
        sauvegarder_json(AUTOROLE_FILE, autorole_config)

        view = AutoRoleMainView(guild)

        await interaction.response.edit_message(
            content=f"Rôle {role.mention} ajouté.",
            embed=view.build_embed(),
            view=view
        )


class AutoRoleAjoutView(discord.ui.View):

    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(AutoRoleAjoutSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        view = AutoRoleMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=view.build_embed(), view=view)


class AutoRoleSuppressionSelect(discord.ui.Select):

    def __init__(self, guild: discord.Guild):

        options = []

        for role_id in get_roles_auto(guild.id):
            role = guild.get_role(int(role_id))
            nom = role.name if role else f"Rôle supprimé ({role_id})"
            options.append(discord.SelectOption(label=nom[:100], value=str(role_id)))

        super().__init__(
            placeholder="Sélectionner le rôle à retirer de la liste",
            options=options[:MAX_ROLES_AUTO],
            row=0
        )
        self.guild = guild

    async def callback(self, interaction: discord.Interaction):

        role_id = int(self.values[0])

        role_ids = [
            rid for rid in get_roles_auto(self.guild.id) if int(rid) != role_id
        ]

        autorole_config[str(self.guild.id)] = role_ids
        sauvegarder_json(AUTOROLE_FILE, autorole_config)

        role = self.guild.get_role(role_id)
        nom = role.mention if role else f"`{role_id}`"

        view = AutoRoleMainView(self.guild)

        await interaction.response.edit_message(
            content=f"Rôle {nom} retiré de la liste.",
            embed=view.build_embed(),
            view=view
        )


class AutoRoleSuppressionView(discord.ui.View):

    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(AutoRoleSuppressionSelect(guild))

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        view = AutoRoleMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=view.build_embed(), view=view)


class AutoRoleMainView(discord.ui.View):

    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild

    def build_embed(self):

        role_ids = get_roles_auto(self.guild.id)

        if role_ids:
            lignes = []
            for i, role_id in enumerate(role_ids, start=1):
                role = self.guild.get_role(int(role_id))
                texte = role.mention if role else f"*Rôle supprimé* (`{role_id}`)"
                lignes.append(f"**{i}.** {texte}")
            liste = "\n".join(lignes)
        else:
            liste = "*Aucun rôle automatique activé.*"

        description = (
            "Ces rôles sont donnés automatiquement à chaque nouveau membre "
            "qui rejoint le serveur.\n\n"
            "**Rôles automatiques activés :**\n"
            f"{liste}"
        )

        return ui.embed(
            title="Rôles automatiques",
            description=description,
            color=ui.VIOLET
        )

    @discord.ui.button(label="Ajouter un rôle", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def ajouter(self, interaction, button):

        if len(get_roles_auto(self.guild.id)) >= MAX_ROLES_AUTO:
            await interaction.response.send_message(
                f"Vous avez atteint la limite de {MAX_ROLES_AUTO} rôles.",
                ephemeral=True
            )
            return

        embed = ui.embed(
            title="Ajouter un rôle automatique",
            description=(
                "Veuillez sélectionner un rôle dans le menu ci-dessous.\n"
                "Vous pouvez en ajouter plusieurs, **un par un**."
            ),
            color=ui.SUCCES
        )

        await interaction.response.edit_message(
            content=None, embed=embed, view=AutoRoleAjoutView(self.guild)
        )

    @discord.ui.button(label="Supprimer un rôle", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=0)
    async def supprimer(self, interaction, button):

        if not get_roles_auto(self.guild.id):
            await interaction.response.send_message(
                "Aucun rôle automatique à supprimer.",
                ephemeral=True
            )
            return

        embed = ui.embed(
            title="Supprimer un rôle automatique",
            description="Veuillez sélectionner le rôle à retirer de la liste dans le menu ci-dessous.",
            color=ui.ERREUR
        )

        await interaction.response.edit_message(
            content=None, embed=embed, view=AutoRoleSuppressionView(self.guild)
        )


async def config_autorole(interaction: discord.Interaction):

    view = AutoRoleMainView(interaction.guild)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


class AutoRoleCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):

        role_ids = get_roles_auto(member.guild.id)

        if not role_ids:
            return

        roles_a_donner = []

        for role_id in role_ids:

            try:
                role = member.guild.get_role(int(role_id))
            except (TypeError, ValueError):
                print(f"⚠️ ID de rôle automatique invalide : {role_id}")
                continue

            if role is None:
                print(f"⚠️ Rôle automatique introuvable : {role_id}")
                continue

            if not role.is_assignable():
                print(
                    f"⚠️ Impossible de donner le rôle automatique @{role.name} "
                    "(il doit être sous le rôle du bot)."
                )
                continue

            roles_a_donner.append(role)

        if not roles_a_donner:
            return

        try:
            await member.add_roles(*roles_a_donner, reason="Rôle automatique à l'arrivée")

        except discord.Forbidden:
            print(
                "❌ Permissions insuffisantes pour donner les rôles "
                "automatiques (Manage Roles ?)."
            )
        except discord.HTTPException as e:
            print(f"❌ Erreur lors de l'ajout des rôles automatiques : {e}")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.bot:
            return
        configuration = get_roles_vocaux(member.guild.id)
        try:
            role_id = int(configuration["role_id"])
        except (TypeError, ValueError):
            return
        role = member.guild.get_role(role_id)
        if role is None:
            return

        key = (member.guild.id, member.id)
        channel = after.channel
        if canal_vocal_autorise(configuration, channel.id if channel else None):
            _annuler_retrait_vocal(key)
            if role in member.roles:
                return
            if not role.is_assignable():
                LOGGER.warning(
                    "Rôle vocal %s non attribuable dans le serveur %s.",
                    role_id,
                    member.guild.id,
                )
                return
            try:
                await member.add_roles(role, reason="Rôle vocal automatique")
            except discord.HTTPException:
                LOGGER.exception(
                    "Attribution du rôle vocal impossible (%s/%s).",
                    member.guild.id,
                    member.id,
                )
            return

        if role not in member.roles or key in _RETRAITS_VOCAUX:
            return
        _RETRAITS_VOCAUX[key] = asyncio.create_task(
            _retirer_role_vocal_apres_delai(member, role_id)
        )


async def setup(bot):
    await bot.add_cog(AutoRoleCog(bot))
