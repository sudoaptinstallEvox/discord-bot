## By j6hf - avis.py
## Pas de betises avec mon bot

import asyncio
import logging
import math
import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.configuration_globale import AVIS_CONFIG
from core.langue import t
from core.stockage import (
    AVIS_COOLDOWNS_FILE,
    charger_json,
    sauvegarder_json,
)

LOGGER = logging.getLogger("mybot.avis")
_submission_lock = asyncio.Lock()
_AVIS_COOLDOWNS = charger_json(AVIS_COOLDOWNS_FILE)
_WEBHOOK_RE = re.compile(
    r"^https://(?:(?:canary|ptb)\.)?(?:discord\.com|discordapp\.com)/api/webhooks/\d+/[\w.-]+/?$"
)


def _charger_cooldowns() -> dict[str, int]:
    valeurs = _AVIS_COOLDOWNS
    cooldowns = {}
    for user_id, expiration in valeurs.items():
        try:
            uid = int(user_id)
            fin = float(expiration)
        except (TypeError, ValueError):
            LOGGER.warning("Entrée de cooldown avis invalide ignorée.")
            continue
        if (isinstance(expiration, bool) or uid <= 0 or uid >= 2**64
                or not math.isfinite(fin) or fin <= 0):
            LOGGER.warning("Entrée de cooldown avis invalide ignorée.")
            continue
        cooldowns[str(uid)] = int(fin)
    return cooldowns


_cooldowns = _charger_cooldowns()


def _webhook_configure() -> bool:
    url = AVIS_CONFIG.get("WebhookURL", "")
    return isinstance(url, str) and bool(_WEBHOOK_RE.fullmatch(url))


def _expiration(user_id: int) -> int:
    return _cooldowns.get(str(user_id), 0)


def _message_cooldown(guild_id: int, expiration: int) -> str:
    return t(guild_id, "avis.cooldown", timestamp=expiration)


class AvisModal(discord.ui.Modal, title="Donner son avis sur MonBot"):

    def __init__(self, guild_id: int, author_id: int):
        super().__init__(title=t(guild_id, "avis.modal_title"), timeout=300)
        self.guild_id = guild_id
        self.author_id = author_id
        self.etoiles = discord.ui.TextInput(
            label=t(guild_id, "avis.stars_label"),
            placeholder=t(guild_id, "avis.stars_placeholder"),
            min_length=1,
            max_length=1,
        )
        self.commentaire = discord.ui.TextInput(
            label=t(guild_id, "avis.comment_label"),
            placeholder=t(guild_id, "avis.comment_placeholder"),
            style=discord.TextStyle.paragraph,
            min_length=1,
            max_length=1200,
        )
        self.add_item(self.etoiles)
        self.add_item(self.commentaire)

    async def on_submit(self, interaction: discord.Interaction):
        if (interaction.user.id != self.author_id
                or interaction.guild_id != self.guild_id
                or interaction.guild is None):
            await interaction.response.send_message(
                t(self.guild_id, "avis.invalid_form"),
                ephemeral=True,
            )
            return

        valeur = self.etoiles.value.strip()
        commentaire = self.commentaire.value.strip()
        if re.fullmatch(r"[0-5]", valeur) is None:
            await interaction.response.send_message(
                t(self.guild_id, "avis.invalid_rating"),
                ephemeral=True,
            )
            return
        if not commentaire:
            await interaction.response.send_message(
                t(self.guild_id, "avis.empty_comment"),
                ephemeral=True,
            )
            return
        if not _webhook_configure():
            await interaction.response.send_message(
                t(self.guild_id, "avis.not_configured"),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        user_key = str(interaction.user.id)
        async with _submission_lock:
            maintenant = int(time.time())
            expiration = _expiration(interaction.user.id)
            if expiration > maintenant:
                await interaction.followup.send(
                    _message_cooldown(self.guild_id, expiration), ephemeral=True)
                return

            embed = ui.embed(
                t(self.guild_id, "avis.embed_title", rating=int(valeur)),
                commentaire,
                couleur=ui.INFO,
                timestamp=discord.utils.utcnow(),
                brut=True,
            )
            embed.add_field(
                name=t(self.guild_id, "avis.author"),
                value=f"{interaction.user} (`{interaction.user.id}`)",
                inline=False,
            )
            embed.add_field(
                name=t(self.guild_id, "avis.server"),
                value=f"{interaction.guild.name} (`{interaction.guild.id}`)",
                inline=False,
            )
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

            try:
                webhook = discord.Webhook.from_url(
                    AVIS_CONFIG["WebhookURL"], client=interaction.client)
                await webhook.send(
                    embed=embed,
                    username="Avis MonBot",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException as erreur:
                LOGGER.error(
                    "Échec de l’envoi d’un avis au webhook (HTTP %s, code %s).",
                    erreur.status,
                    erreur.code,
                )
                await interaction.followup.send(
                    t(self.guild_id, "avis.send_error"),
                    ephemeral=True,
                )
                return
            except ValueError:
                LOGGER.error("URL du webhook avis invalide au moment de l’envoi.")
                await interaction.followup.send(
                    t(self.guild_id, "avis.send_error"),
                    ephemeral=True,
                )
                return

            delai = AVIS_CONFIG["AntiSpam"]
            if delai:
                _cooldowns[user_key] = maintenant + delai
            else:
                _cooldowns.pop(user_key, None)

            for uid, fin in list(_cooldowns.items()):
                if fin <= maintenant:
                    del _cooldowns[uid]

            try:
                sauvegarder_json(AVIS_COOLDOWNS_FILE, _cooldowns)
            except Exception:
                LOGGER.exception("Échec de sauvegarde du cooldown d’avis.")
                await interaction.followup.send(
                    t(self.guild_id, "avis.storage_error"),
                    ephemeral=True,
                )
                return

            confirmation = t(self.guild_id, "avis.sent")
            if delai:
                confirmation += " " + t(
                    self.guild_id, "avis.next_allowed",
                    timestamp=_cooldowns[user_key],
                )
            await interaction.followup.send(confirmation, ephemeral=True)


class AvisCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="avis",
        description=app_commands.locale_str(
            "Envoyer un avis sur MonBot",
            en="Send feedback about MonBot",
        ),
    )
    @app_commands.guild_only()
    async def avis(self, interaction: discord.Interaction):
        if not _webhook_configure():
            await interaction.response.send_message(
                t(interaction.guild_id, "avis.not_configured"),
                ephemeral=True,
            )
            return

        expiration = _expiration(interaction.user.id)
        maintenant = int(time.time())
        if expiration > maintenant:
            await interaction.response.send_message(
                _message_cooldown(interaction.guild_id, expiration),
                ephemeral=True,
            )
            return

        await interaction.response.send_modal(
            AvisModal(interaction.guild_id, interaction.user.id))


async def setup(bot: commands.Bot):
    await bot.add_cog(AvisCog(bot))
