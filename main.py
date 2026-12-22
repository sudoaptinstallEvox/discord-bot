## By j6hf - main.py
## Pas de betises avec mon bot

import asyncio
import importlib
import importlib.util
import logging
import os
import signal
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True

from core.env import charger_env

charger_env()

from core.stockage_init import preparer_save

preparer_save()

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.commandes_principales import COMMANDES_PRINCIPALES
from core.configuration_globale import ACTIVITY_CONFIG, BOT_CONFIG
from core.erreurs import signaler_erreur
from core.journalisation import configurer as configurer_journalisation
from core.langue import t
from core.registre_extensions import EXTENSIONS_REQUISES
from core.stockage import flush_maintenant
from securite.stockage import flush_securite
from dashboard import start_dashboard

EXTENSIONS = EXTENSIONS_REQUISES

RESET = "\033[0m"
ORANGE = "\033[38;5;208m"
ROUGE = "\033[91m"
VERT = "\033[92m"
BLEU = "\033[94m"

STATUTS = {
    "Commandes": False,
    "Dashboard": False,
    "Databases": False,
    "ManagerBOT": False,
    "MonBot": False,
}

OWNER_USERNAME = "Inconnu"
COUNT_SERVER = 0


def clear_console():
    os.system("cls" if os.name == "nt" else "clear")


def afficher_statut(nom, charge, detail=""):
    STATUTS[nom] = charge

    couleur = VERT if charge else ROUGE
    statut = "LOADED" if charge else "ERROR"
    suffixe = f" {detail}" if detail else ""

    print(f"{couleur}{nom}: {statut}{suffixe}{RESET}")


def afficher_banniere():
    fournisseur = (os.environ.get("HOSTING_PROVIDER") or "Null").strip()
    mode = "Local" if fournisseur.casefold() in ("", "null", "none") else fournisseur
    print(f"MonBot · démarrage · {mode[:24]}")


class MonBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=[],
            intents=intents
        )

        self._dashboard = None
        self._manager_client = None
        self._manager_task = None
        self._startup_logged = False
        self._server_databases_bootstrapped = False
        self._final_flush_done = False

    async def start_manager(self):
        global OWNER_USERNAME

        if not (os.environ.get("MANAGER_BOT_TOKEN") or "").strip():
            print("ManagerBOT: pas de MANAGER_BOT_TOKEN, on fait sans")
            return

        manager_path = Path(__file__).resolve().parent / "Manager Bot" / "manager.py"

        try:
            spec = importlib.util.spec_from_file_location(
                "monbot_manager_runtime",
                manager_path
            )

            if spec is None or spec.loader is None:
                raise RuntimeError("Module Manager Bot introuvable.")

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            config = module.load_config()

            manager = module.ManagerBot(config)
            manager.add_check(module._founder_only)
            module.register_commands(manager)

            self._manager_client = manager

            await manager.login(config["Token"])

            try:
                application = await manager.application_info()

                if application.owner is not None:
                    OWNER_USERNAME = application.owner.name

            except Exception:
                OWNER_USERNAME = "Inconnu"

            afficher_statut(
                "ManagerBOT",
                True,
                f"(owner is: {OWNER_USERNAME})"
            )

            await manager.connect()

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            afficher_statut(
                "ManagerBOT",
                False,
                f"(owner is: {OWNER_USERNAME})"
            )

            print(f"{ROUGE}[ERROR] Démarrage du Manager Bot impossible : {exc}{RESET}")

    async def close(self):
        if self._manager_client is not None and not self._manager_client.is_closed():
            try:
                await self._manager_client.close()

            except Exception as exc:
                print(f"{ROUGE}[ERROR] Fermeture du Manager Bot impossible : {exc}{RESET}")

        if (
            self._manager_task is not None
            and self._manager_task is not asyncio.current_task()
            and not self._manager_task.done()
        ):
            try:
                await self._manager_task

            except Exception as exc:
                print(f"{ROUGE}[ERROR] Arrêt de la tâche Manager impossible : {exc}{RESET}")

        if self._dashboard is not None:
            try:
                await self._dashboard.close()

            except Exception as exc:
                print(f"{ROUGE}[ERROR] Fermeture du dashboard impossible : {exc}{RESET}")

            self._dashboard = None

        if not self._final_flush_done:
            self._final_flush_done = True

            from core.fichiers_serveur import close_mongodb, mongodb_enabled

            if not mongodb_enabled():
                try:
                    from core.base_serveur import checkpoint_server_database

                    for guild in self.guilds:
                        try:
                            checkpoint_server_database(guild.id)

                        except Exception as exc:
                            print(f"Snapshot non actualisé pour {guild.id} : {exc}")

                except Exception:
                    traceback.print_exc()

            for nom, sauvegarder in (
                ("stockage", flush_maintenant),
                ("sécurité", flush_securite),
            ):
                try:
                    sauvegarder()

                except Exception as exc:
                    print(f"Échec de sauvegarde ({nom}) : {exc}")

            try:
                close_mongodb()

            except Exception as exc:
                print(f"Fermeture de MongoDB impossible : {exc}")

        await super().close()

    async def setup_hook(self):
        self._runtime_loop = asyncio.get_running_loop()

        echecs_extensions = []

        for extension in EXTENSIONS:
            try:
                await self.load_extension(extension)

            except Exception as e:
                echecs_extensions.append(extension)
                print(f"{ROUGE}[ERROR] Extension requise impossible à charger {extension} : {e}{RESET}")
                traceback.print_exc()

        if echecs_extensions:
            afficher_statut("Commandes", False)

            raise RuntimeError(
                "Démarrage annulé : extensions requises non chargées : "
                + ", ".join(echecs_extensions)
            )

        erreurs_commandes = []

        for commande in COMMANDES_PRINCIPALES:
            try:
                module = importlib.import_module(commande.module)
                self.tree.add_command(getattr(module, commande.attribut))

            except Exception as e:
                niveau = "ERROR" if commande.obligatoire else "WARNING"

                if commande.obligatoire:
                    erreurs_commandes.append(commande.nom)

                print(
                    f"{ROUGE}[{niveau}] Commande {commande.nom} "
                    f"non enregistrée : {e}{RESET}"
                )
                traceback.print_exc()

        try:
            from cogs.permissions import installer_garde

            installer_garde(self)

        except Exception as e:
            afficher_statut("Commandes", False)

            print(f"{ROUGE}[ERROR] Garde des permissions inactive : DÉMARRAGE REFUSÉ.{RESET}")
            traceback.print_exc()

            raise RuntimeError(
                "garde des permissions non installée : démarrage refusé "
                "(sans elle, aucune commande n'est protégée)"
            ) from e

        if erreurs_commandes:
            afficher_statut("Commandes", False)

            raise RuntimeError(
                "Démarrage annulé : commandes slash non enregistrées : "
                + ", ".join(erreurs_commandes)
            )

        try:
            commandes_locales = self.tree.get_commands()
            synced = await self.tree.sync()

            noms_locaux = sorted(
                commande.name for commande in commandes_locales
            )

            noms_synchronises = sorted(
                commande.name for commande in synced
            )

            if (
                len(synced) != len(commandes_locales)
                or noms_synchronises != noms_locaux
            ):
                raise RuntimeError(
                    "Discord n’a pas confirmé toutes les commandes slash globales."
                )

            afficher_statut("Commandes", True)

        except Exception as e:
            afficher_statut("Commandes", False)
            traceback.print_exc()

            raise RuntimeError(
                "Synchronisation des commandes Discord impossible."
            ) from e

        try:
            self._dashboard = await start_dashboard(self)
            afficher_statut("Dashboard", True)

        except Exception as e:
            afficher_statut("Dashboard", False)

            print(f"{ROUGE}[ERROR] Démarrage du dashboard impossible : {e}{RESET}")
            traceback.print_exc()

            raise


intents = discord.Intents.default()
intents.members = True
intents.moderation = True
intents.voice_states = True
intents.presences = True
intents.message_content = True
intents.invites = True

bot = MonBot()


@bot.event
async def on_ready():
    global COUNT_SERVER

    if bot.user is None:
        return

    if BOT_CONFIG["parametre"] == "Private":
        support_guild_id = int(ACTIVITY_CONFIG["support_guild_id"])
        for guild in list(bot.guilds):
            if guild.id == support_guild_id:
                continue
            try:
                await guild.leave()
                print(f"{ORANGE}[INFO] Serveur quitté (mode Private) : {guild.id}{RESET}")
            except discord.HTTPException as e:
                print(f"{ROUGE}[ERROR] Impossible de quitter le serveur {guild.id} en mode Private : {e}{RESET}")

    ui.definir_bot(bot)

    if not getattr(bot, "_emojis_application_charges", False):
        try:
            emojis = await bot.fetch_application_emojis()
            ui.definir_emojis_application(emojis)
            bot._emojis_application_charges = True
        except Exception as e:
            print(f"{ORANGE}[WARNING] Émojis d'application non chargés : {e}{RESET}")

    COUNT_SERVER = len(bot.guilds)

    if not getattr(bot, "_startup_logged", False):
        afficher_statut(
            "MonBot",
            True,
            f"{COUNT_SERVER} serveur(s)"
        )

        bot._startup_logged = True

    if not getattr(bot, "_server_databases_bootstrapped", False):
        from core.fichiers_serveur import (
            marquer_serveur_actif,
            mongodb_enabled,
        )

        if mongodb_enabled():
            tout_est_a_jour = True

            for guild in bot.guilds:
                try:
                    marquer_serveur_actif(guild.id)

                except Exception as e:
                    tout_est_a_jour = False

                    print(f"{ORANGE}[WARNING] Serveur non réactivé dans MongoDB ({guild.id}) : {e}{RESET}")

            bot._server_databases_bootstrapped = tout_est_a_jour

        else:
            from core.base_serveur import checkpoint_server_database

            tout_est_a_jour = True

            for guild in bot.guilds:
                try:
                    marquer_serveur_actif(guild.id)
                    checkpoint_server_database(guild.id)

                except Exception as e:
                    tout_est_a_jour = False

                    print(f"{ORANGE}[WARNING] Base locale non initialisée pour {guild.name} ({guild.id}) : {e}{RESET}")

            bot._server_databases_bootstrapped = tout_est_a_jour

        afficher_statut("Databases", tout_est_a_jour)


@bot.event
async def on_disconnect():
    if flush_maintenant:
        try:
            flush_maintenant()

        except Exception as e:
            print(f"{ORANGE}[WARNING] storage flush échoué : {e}{RESET}")

    if flush_securite:
        try:
            flush_securite()

        except Exception as e:
            print(f"{ORANGE}[WARNING] sécurité flush échoué : {e}{RESET}")


@bot.event
async def on_guild_join(guild: discord.Guild):
    if (
        BOT_CONFIG["parametre"] == "Private"
        and guild.id != int(ACTIVITY_CONFIG["support_guild_id"])
    ):
        try:
            await guild.leave()
            print(f"{ORANGE}[INFO] Serveur quitté après ajout (mode Private) : {guild.id}{RESET}")
        except discord.HTTPException as e:
            print(f"{ROUGE}[ERROR] Impossible de quitter le serveur {guild.id} en mode Private : {e}{RESET}")
        return

    try:
        from core.fichiers_serveur import (
            marquer_serveur_actif,
            mongodb_enabled,
        )

        marquer_serveur_actif(guild.id)

        if mongodb_enabled():
            return

        from core.base_serveur import restore_or_create_server_database

        restore_or_create_server_database(guild.id)

    except Exception as e:
        print(f"{ORANGE}[WARNING] Base locale non restaurée pour {guild.name} ({guild.id}) : {e}{RESET}")


@bot.event
async def on_guild_remove(guild: discord.Guild):
    from core.fichiers_serveur import mongodb_enabled

    if not mongodb_enabled():
        from core.base_serveur import checkpoint_server_database

        try:
            checkpoint_server_database(guild.id)

        except Exception as e:
            print(f"{ORANGE}[WARNING] Base de reprise non archivée pour {guild.name} ({guild.id}) : {e}{RESET}")

    try:
        from core.fichiers_serveur import marquer_serveur_inactif

        marquer_serveur_inactif(guild.id)

    except Exception as e:
        print(f"{ORANGE}[WARNING] État de conservation non enregistré pour {guild.name} ({guild.id}) : {e}{RESET}")

    try:
        from cogs.confidentialite import purger_serveur

        purger_serveur(guild.id, conserver_database=True)

    except Exception as e:
        print(f"{ORANGE}[WARNING] Purge des données actives en échec pour {guild.name} : {e}{RESET}")


@bot.event
async def on_command_error(
    ctx: commands.Context,
    error: commands.CommandError
):
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.NotOwner):
        cle = "errors.not_owner"

    elif isinstance(error, commands.MissingPermissions):
        cle = "errors.missing_permissions"

    elif isinstance(error, commands.BotMissingPermissions):
        cle = "errors.bot_missing_permissions"

    elif isinstance(error, commands.CommandOnCooldown):
        cle = "errors.cooldown"

    elif isinstance(error, commands.NoPrivateMessage):
        cle = "errors.server_only"

    else:
        traceback.print_exception(type(error), error, error.__traceback__)
        await signaler_erreur(ctx, error, bot)
        cle = "errors.command_failed"

    valeurs = (
        {"seconds": f"{error.retry_after:.0f}"}
        if isinstance(error, commands.CommandOnCooldown)
        else {}
    )

    message = t(ctx.guild.id if ctx.guild else None, cle, **valeurs)

    try:
        await ctx.reply(message, mention_author=False)

    except (discord.Forbidden, discord.HTTPException):
        pass


@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error
):
    if isinstance(error, app_commands.errors.MissingPermissions):
        cle = "errors.missing_permissions"
        valeurs = {}

    elif isinstance(error, app_commands.errors.CommandOnCooldown):
        cle = "errors.cooldown"
        valeurs = {"seconds": f"{error.retry_after:.0f}"}

    elif isinstance(error, app_commands.errors.BotMissingPermissions):
        cle = "errors.bot_missing_permissions"
        valeurs = {}

    elif isinstance(error, app_commands.errors.CheckFailure):
        cle = "errors.access_denied"
        valeurs = {}

    else:
        traceback.print_exception(type(error), error, error.__traceback__)
        await signaler_erreur(interaction, error, bot)
        cle = "errors.command_failed"
        valeurs = {}

    message = t(interaction.guild_id, cle, **valeurs)

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)

        else:
            await interaction.response.send_message(
                message,
                ephemeral=True
            )

    except discord.HTTPException as erreur:
        logging.getLogger("monbot.commandes").warning(
            "Réponse d’erreur non envoyée : %s", erreur
        )


if __name__ == "__main__":
    configurer_journalisation()
    clear_console()
    afficher_banniere()

    TOKEN = (os.environ.get("TOKEN") or "").strip()

    if TOKEN.casefold() in ("null", "none"):
        TOKEN = ""

    if not TOKEN:
        afficher_statut("MonBot", False)

        print(f"{ROUGE}[ERROR] La variable TOKEN est introuvable dans le panel.{RESET}")
        raise RuntimeError("TOKEN manquant")

    async def executer_bot():
        boucle = asyncio.get_running_loop()

        bot._manager_task = boucle.create_task(bot.start_manager())

        tache_arret = None

        def demander_arret():
            nonlocal tache_arret

            if bot.is_closed() or (
                tache_arret and not tache_arret.done()
            ):
                return

            tache_arret = boucle.create_task(bot.close())

        for nom_signal in ("SIGINT", "SIGTERM"):
            numero = getattr(signal, nom_signal, None)

            if numero is None:
                continue

            try:
                boucle.add_signal_handler(numero, demander_arret)

            except (NotImplementedError, RuntimeError, ValueError):
                try:
                    signal.signal(
                        numero,
                        lambda _numero, _frame: boucle.call_soon_threadsafe(
                            demander_arret
                        ),
                    )

                except (OSError, ValueError):
                    print(f"{ORANGE}[WARNING] Gestion de {nom_signal} indisponible sur cet hébergeur.{RESET}")

        try:
            await bot.start(TOKEN)

        except Exception:
            afficher_statut("MonBot", False)
            raise

        finally:
            await bot.close()

    try:
        asyncio.run(executer_bot())

    except KeyboardInterrupt:
        pass