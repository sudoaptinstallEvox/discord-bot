## By j6hf - whitelist.py
## Pas de betises avec mon bot

import time

import discord
from discord import app_commands
from discord.ext import commands

from core.stockage import whitelist_data, sauvegarder_json, WHITELIST_FILE
from core.erreurs import gerer_erreur_permission


def _liste(guild_id: int) -> dict:
    donnees = whitelist_data.setdefault(str(guild_id), {})
    if not isinstance(donnees, dict):
        donnees = {}
        whitelist_data[str(guild_id)] = donnees
    return donnees


@app_commands.command(name="whitelist", description="Whitelister un utilisateur (propriétaire uniquement)")
@app_commands.describe(utilisateur="L'utilisateur à whitelister",
                       raison="Raison de cette whitelist")
@app_commands.guild_only()
async def whitelist_command(interaction: discord.Interaction,
                            utilisateur: discord.Member,
                            raison: str):
    guild = interaction.guild

    if guild is None:
        await interaction.response.send_message(
            "❌ Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return

    if interaction.user.id != guild.owner_id:
        await interaction.response.send_message(
            "⛔ Cette commande est réservée au propriétaire du serveur.", ephemeral=True)
        return

    if utilisateur.bot:
        await interaction.response.send_message(
            "❌ Les bots passent par le système d'autorisation des bots (Anti-Bot), pas par la whitelist.",
            ephemeral=True)
        return

    if utilisateur.id == guild.owner_id:
        await interaction.response.send_message(
            "ℹ️ Tu es le propriétaire : tu es déjà whitelisté automatiquement.", ephemeral=True)
        return

    liste = _liste(guild.id)

    if str(utilisateur.id) in liste:
        await interaction.response.send_message(
            f"ℹ️ {utilisateur.mention} est déjà whitelisté sur ce serveur.", ephemeral=True)
        return

    liste[str(utilisateur.id)] = {
        "raison": (raison or "").strip()[:500],
        "par": interaction.user.id,
        "date": time.time(),
    }
    try:
        sauvegarder_json(WHITELIST_FILE, whitelist_data)
    except Exception as e:
        print(f"⚠️ Whitelist : sauvegarde impossible : {e}")
        try:
            from core import smartlog
            smartlog.noter(guild.id, "erreur", interaction.user.id,
                           "whitelist sauvegarde", "échec", str(e)[:200])
        except Exception:
            pass

    try:
        from core import smartlog
        smartlog.noter(guild.id, "whitelist", interaction.user.id,
                       f"whitelist +{utilisateur.id}", "ok", (raison or "")[:200])
    except Exception:
        pass

    try:
        from securite import stockage
        stockage.ajouter_historique(
            guild.id, "whitelist",
            f"Whitelist : {utilisateur} (`{utilisateur.id}`) ajouté par "
            f"{interaction.user} — Raison : {(raison or '').strip()[:200]}")
    except Exception:
        pass

    await interaction.response.send_message(
        f"✅ {utilisateur.mention} ajouté à la whitelist **de ce serveur uniquement**.\n"
        f"**Raison :** {(raison or '').strip()[:500]}",
        ephemeral=True)


whitelist_command.error(gerer_erreur_permission)


class WhitelistCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(WhitelistCog(bot))
