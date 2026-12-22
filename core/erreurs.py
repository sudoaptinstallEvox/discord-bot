## By j6hf - erreurs.py
## Pas de betises avec mon bot

import os
import io
import logging
import secrets
import traceback
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands

LOGGER = logging.getLogger("monbot.erreurs")
SUPPORT_ERROR_CHANNEL_ID = int(os.environ.get("SUPPORT_ERROR_CHANNEL_ID") or 0)
MESSAGE_GENERIQUE = "erreur interne, réessaie plus tard"


def _date_heure_paris() -> str:
    maintenant = datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        maintenant = maintenant.astimezone(ZoneInfo("Europe/Paris"))
    except Exception:
        annee = maintenant.year

        def dernier_dimanche(mois):
            base = datetime(annee, mois, 31)
            return datetime(annee, mois, 31, 1, tzinfo=timezone.utc) - timedelta(
                days=(base.weekday() + 1) % 7
            )

        debut = dernier_dimanche(3)
        fin = dernier_dimanche(10)
        maintenant = maintenant + timedelta(
            hours=2 if debut <= maintenant < fin else 1
        )
    return maintenant.strftime("%d/%m/%Y & %H:%M")


async def signaler_erreur(source, error, bot=None) -> None:
    try:
        client = bot or getattr(source, "client", None) or getattr(source, "bot", None)
        if client is None:
            return
        utilisateur = getattr(source, "user", None) or getattr(source, "author", None)
        identite = f"{utilisateur} ({utilisateur.id})" if utilisateur is not None else "inconnu"
        try:
            details = "".join(
                traceback.format_exception(type(error), error, error.__traceback__)
            )
        except Exception:
            details = repr(error)
        contenu = (
            "== Error ==\n"
            f"{_date_heure_paris()} (local Paris)\n"
            f"user: {identite}\n"
            "== reply ==\n\n"
            f"{details}"
        )
        nom = f"{secrets.token_hex(4).upper()}.txt"
        salon = None
        get_channel = getattr(client, "get_channel", None)
        if callable(get_channel):
            salon = get_channel(SUPPORT_ERROR_CHANNEL_ID)
        if salon is None:
            fetch_channel = getattr(client, "fetch_channel", None)
            if callable(fetch_channel):
                try:
                    salon = await fetch_channel(SUPPORT_ERROR_CHANNEL_ID)
                except Exception:
                    salon = None
        if salon is None:
            get_guild = getattr(client, "get_guild", None)
            if callable(get_guild):
                from core.configuration_globale import ACTIVITY_CONFIG
                guild = get_guild(int(ACTIVITY_CONFIG["support_guild_id"]))
                if guild is not None:
                    salon = guild.get_channel(SUPPORT_ERROR_CHANNEL_ID)
        if salon is None:
            LOGGER.warning("Salon de rapport d’erreur introuvable : %s", SUPPORT_ERROR_CHANNEL_ID)
            return
        fichier = discord.File(io.BytesIO(contenu.encode("utf-8")), filename=nom)
        await salon.send(file=fichier)
    except Exception:
        LOGGER.exception("Envoi du rapport d’erreur impossible")


async def gerer_erreur_permission(*args):

    if len(args) == 3:
        _, interaction, error = args
    elif len(args) == 2:
        interaction, error = args
    else:
        return

    if isinstance(error, app_commands.errors.MissingPermissions):
        message = "Tu n’as pas les droits nécessaires pour utiliser cette commande."
    elif isinstance(error, app_commands.errors.NoPrivateMessage):
        message = "Lance cette commande dans un serveur Discord, pas en message privé."
    elif isinstance(error, app_commands.errors.BotMissingPermissions):
        message = "Il me manque des permissions pour faire ça (vérifiez mon rôle)."
    elif isinstance(error, app_commands.errors.CommandOnCooldown):
        message = f"Doucement ! Réessayez dans {error.retry_after:.0f} seconde(s)."
    elif isinstance(error, app_commands.errors.CheckFailure):
        message = "Vous ne pouvez pas utiliser cette commande."
    else:
        LOGGER.exception("Erreur commande slash non gérée")
        await signaler_erreur(interaction, error)
        message = "❌ Le bot a rencontré un problème. Réessaie ; si ça recommence, indique la commande et l’heure à l’équipe MonBot."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException as erreur:
        LOGGER.warning("Réponse d’erreur non envoyée : %s", erreur)


def message_erreur(exc):
    if isinstance(exc, discord.Forbidden):
        return "permission Discord manquante"
    if isinstance(exc, discord.NotFound):
        return "élément introuvable sur Discord"
    if isinstance(exc, discord.HTTPException):
        LOGGER.warning("Requête Discord refusée : %s", exc)
        return "Discord a refusé la demande"
    volontaire = isinstance(exc, RuntimeError) or (
        isinstance(exc, PermissionError) and exc.errno is None
    )
    if volontaire and str(exc):
        return str(exc)[:300]
    LOGGER.error("Erreur masquée à l’utilisateur.", exc_info=exc)
    return MESSAGE_GENERIQUE
