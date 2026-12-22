## By j6hf - menu_securite.py
## Pas de betises avec mon bot

import discord

from securite.ui_panneaux import ProtectionView


async def _ouvrir_protection(interaction: discord.Interaction,
                             chantier: str) -> None:
    if interaction.guild is None:
        await interaction.response.send_message(
            "Ce panneau s'ouvre uniquement sur un serveur.", ephemeral=True)
        return
    vue = ProtectionView(interaction.guild_id, interaction.user.id,
                         interaction.guild, chantier)
    await interaction.response.send_message(
        embed=vue.build_embed(interaction.guild), view=vue, ephemeral=True)


def _lanceur(chantier: str):
    async def ouvrir(interaction: discord.Interaction) -> None:
        await _ouvrir_protection(interaction, chantier)
    ouvrir.__name__ = f"config_{chantier}"
    return ouvrir


config_anti_raid = _lanceur("anti_raid")
config_anti_webhook = _lanceur("anti_webhook")
config_anti_bot = _lanceur("anti_bot")
config_anti_lien = _lanceur("anti_lien")
config_anti_mention = _lanceur("anti_mention")

