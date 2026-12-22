## By j6hf - menu_reglages.py
## Pas de betises avec mon bot

import importlib
import traceback

import discord
from discord import app_commands

from core import ui
from core.erreurs import signaler_erreur
from core.langue import t
from core.erreurs import message_erreur

SYSTEMES = (
    ("Règlement (publier)", "scroll-text", "cogs.reglement", "config_reglement"),
    ("Événements", "calendar", "cogs.evenements", "config_event_system"),
    ("Giveaways", "gift", "cogs.concours", "config_giveaway"),
    ("Sondages", "chart", "cogs.sondages", "config_poll"),
)


async def _repondre(interaction: discord.Interaction, message: str) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        pass


async def _ouvrir(interaction: discord.Interaction, label: str, module_nom: str,
                  fonction: str) -> None:
    try:
        from cogs.permissions import PANNEAU_MAP, acces_panneau

        action = PANNEAU_MAP.get((module_nom, fonction))
        if action is None:
            await _repondre(interaction, t(interaction.guild_id, "errors.access_denied"))
            return
        ok, raison = acces_panneau(interaction, action)
        if not ok:
            await _repondre(interaction, f"✕ {raison}")
            return
    except Exception as exc:
        traceback.print_exc()
        await signaler_erreur(interaction, exc)
        await _repondre(interaction, t(interaction.guild_id, "errors.access_denied"))
        return

    try:
        module = importlib.import_module(module_nom)
        ouvrir = getattr(module, fonction)
    except Exception as e:
        traceback.print_exc()
        await signaler_erreur(interaction, e)
        await _repondre(interaction, f"Le panneau {label} est indisponible : {message_erreur(e)}")
        return

    try:
        await ouvrir(interaction)
    except Exception as exc:
        traceback.print_exc()
        await signaler_erreur(interaction, exc)
        await _repondre(interaction, f"Le panneau {label} a échoué.")


class SystemeButton(discord.ui.Button):
    def __init__(self, label: str, icone: str, module: str, fonction: str):
        super().__init__(label=label, emoji=ui.icone(icone), style=ui.GRIS)
        self.module = module
        self.fonction = fonction

    async def callback(self, interaction: discord.Interaction):
        await _ouvrir(interaction, self.label, self.module, self.fonction)


class ReglagesView(discord.ui.View):
    def __init__(self, auteur_id: int, guild: discord.Guild):
        super().__init__(timeout=600)
        self.auteur_id = auteur_id
        self.guild = guild

        for label, icone, module, fonction in SYSTEMES:
            self.add_item(SystemeButton(label, icone, module, fonction))

    def build_embed(self) -> discord.Embed:
        return ui.embed(
            "Panneaux d’action Discord",
            "Les réglages se font dans le dashboard. Ces panneaux servent "
            "à publier un règlement ou à lancer une action ponctuelle.",
            sous_titre=self.guild.name,
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.auteur_id:
            await interaction.response.send_message(
                t(interaction.guild_id, "common.not_your_panel"), ephemeral=True
            )
            return False
        return True


@app_commands.command(
    name="reglages",
    description="Ouvrir les panneaux d’action Discord restants",
)
async def reglages_command(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            t(None, "common.server_only"), ephemeral=True
        )
        return
    vue = ReglagesView(interaction.user.id, interaction.guild)
    await interaction.response.send_message(
        embed=vue.build_embed(), view=vue, ephemeral=True
    )
