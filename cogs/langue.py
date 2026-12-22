## By j6hf - langue.py
## Pas de betises avec mon bot

import discord
from discord.ext import commands

from core import ui
from core.langue import LANGUE_NOMS, LANGUES, definir_langue, langue_serveur, t


def _langue_label(guild_id: int, code: str) -> str:
    return LANGUE_NOMS.get(code, code)


def _embed_langue(guild: discord.Guild) -> discord.Embed:
    code = langue_serveur(guild.id)
    embed = ui.embed(
        t(guild.id, "language.title"),
        t(guild.id, "language.description"),
        sous_titre=t(guild.id, "config.title"),
    )
    embed.add_field(
        name=ui.champ(t(guild.id, "language.current")),
        value=f"**{_langue_label(guild.id, code)}**",
        inline=True,
    )
    embed.set_footer(text=t(guild.id, "language.footer"))
    return embed


async def _acces(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        await interaction.response.send_message(t(None, "language.no_server"), ephemeral=True)
        return False
    try:
        from cogs.permissions import acces_panneau
        ok, _ = acces_panneau(interaction, "config.langue")
    except Exception:
        ok = False
    if not ok:
        await interaction.response.send_message(t(interaction.guild.id, "language.no_access"), ephemeral=True)
        return False
    return True


class LangueSelect(discord.ui.Select):
    def __init__(self, guild_id: int):
        active = langue_serveur(guild_id)
        super().__init__(
            placeholder=t(guild_id, "language.select"),
            options=[
                discord.SelectOption(
                    label=f"{_langue_label(guild_id, code)} ({code.upper()})",
                    value=code,
                    default=active == code,
                )
                for code in LANGUES
            ],
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if not await _acces(interaction):
            return
        code = self.values[0]
        try:
            definir_langue(interaction.guild.id, code)
        except Exception:
            await interaction.response.send_message(
                t(interaction.guild.id, "common.access_denied"), ephemeral=True
            )
            return
        view = LangueView(interaction.guild, interaction.user.id)
        await interaction.response.edit_message(
            content=t(interaction.guild.id, "language.saved", language=_langue_label(interaction.guild.id, code)),
            embed=_embed_langue(interaction.guild),
            view=view,
        )


class LangueView(discord.ui.View):
    def __init__(self, guild: discord.Guild, auteur_id: int):
        super().__init__(timeout=300)
        self.guild = guild
        self.auteur_id = auteur_id
        self.add_item(LangueSelect(guild.id))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.auteur_id:
            await interaction.response.send_message(
                t(interaction.guild_id, "common.not_your_panel"), ephemeral=True
            )
            return False
        return await _acces(interaction)


async def config_langue(interaction: discord.Interaction):
    if not await _acces(interaction):
        return
    await interaction.response.send_message(
        embed=_embed_langue(interaction.guild),
        view=LangueView(interaction.guild, interaction.user.id),
        ephemeral=True,
    )


class LangueCog(commands.Cog):
    pass


async def setup(bot: commands.Bot):
    await bot.add_cog(LangueCog())
