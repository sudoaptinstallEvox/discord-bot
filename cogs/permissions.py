## By j6hf - permissions.py
## Pas de betises avec mon bot

import time
import traceback
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.stockage import permissions_config, sauvegarder_json, PERMISSIONS_FILE
from core.erreurs import gerer_erreur_permission


META = {
    "ping latence": {"cat": "Informations", "sens": "public", "couv": "slash", "desc": "Latence du bot"},
    "help": {"cat": "Informations", "sens": "public", "couv": "slash", "desc": "Aide publique"},
    "reglages": {"cat": "Configuration", "sens": "standard", "couv": "slash", "desc": "Panneaux absents du dashboard"},
    "permissions": {"cat": "Configuration", "sens": "sensible", "couv": "slash", "desc": "Panneau de permissions du serveur"},
    "resetsave": {"cat": "Remise à zéro", "sens": "sensible", "couv": "slash", "desc": "Effacer les données persistantes de ce serveur"},
    "avis": {"cat": "Avis", "sens": "public", "couv": "slash", "desc": "Envoyer un avis sur MonBot"},
    "ban": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "ban_members", "desc": "Bannir un membre"},
    "kick": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "kick_members", "desc": "Expulser un membre"},
    "clear": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_messages", "desc": "Supprimer des messages"},
    "unban": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "ban_members", "desc": "Débannir par identifiant"},
    "mute ajouter": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Appliquer un délai (7 jours maximum)"},
    "mute retirer": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Retirer un délai"},
    "mute liste": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Lister les délais actifs"},
    "warn ajouter": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Avertir un membre"},
    "warn retirer": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Retirer un avertissement"},
    "warn check": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Consulter l’historique d’un membre"},
    "warn liste": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "moderate_members", "desc": "Lister les avertissements récents"},
    "lock": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_channels", "desc": "Verrouiller un salon"},
    "unlock": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_channels", "desc": "Restaurer les permissions du salon"},
    "hide": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_channels", "desc": "Masquer un salon"},
    "unhide": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_channels", "desc": "Afficher et restaurer un salon"},
    "vider-salon": {"cat": "Modération", "sens": "sensible", "couv": "slash", "discord_permission": "manage_channels", "desc": "Recréer un salon sans ses messages"},
    "whitelist": {"cat": "Permissions", "sens": "critique", "couv": "slash", "desc": "Whitelister (owner serveur)"},
    "suggestion": {"cat": "Suggestions", "sens": "public", "couv": "slash", "desc": "Proposer une suggestion"},
    "suggestions.gerer": {"cat": "Suggestions", "sens": "sensible", "couv": "panneau", "desc": "Accepter / refuser (vérifié à chaque clic)"},
    "confidentialite": {"cat": "Confidentialité", "sens": "sensible", "couv": "slash", "desc": "Panneau confidentialité (Owner MonBot)"},
    "join": {"cat": "Modération", "sens": "standard", "couv": "slash", "desc": "Bot en vocal"},
    "leave": {"cat": "Modération", "sens": "standard", "couv": "slash", "desc": "Bot hors vocal"},
    "rôle ajouter": {"cat": "Rôles", "sens": "standard", "couv": "slash", "desc": "Donner un rôle"},
    "rôle retirer": {"cat": "Rôles", "sens": "standard", "couv": "slash", "desc": "Retirer un rôle"},
    "list invitation": {"cat": "Invitations", "sens": "standard", "couv": "slash", "desc": "Voir ses invitations"},
    "prise stop": {"cat": "Service", "sens": "standard", "couv": "slash", "desc": "Arrêter un service"},
    "absences": {"cat": "Absences", "sens": "standard", "couv": "slash", "desc": "Voir les absences"},
    "ban": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "ban_members", "desc": "Bannir un membre"},
    "kick": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "kick_members", "desc": "Expulser un membre"},
    "clear": {"cat": "Modération", "sens": "standard", "couv": "slash", "discord_permission": "manage_messages", "desc": "Supprimer des messages"},
    "rôle masse": {"cat": "Rôles", "sens": "sensible", "couv": "slash", "desc": "Rôles en masse"},
    "reset invitation": {"cat": "Remise à zéro", "sens": "sensible", "couv": "slash", "desc": "Reset invitations"},
    "reset niveaux": {"cat": "Remise à zéro", "sens": "sensible", "couv": "slash", "desc": "Reset de l'XP"},
    "profil": {"cat": "Niveaux", "sens": "public", "couv": "slash", "desc": "Carte de profil du membre"},
    "classement": {"cat": "Niveaux", "sens": "public", "couv": "slash", "desc": "Classement XP du serveur"},
    "giveaway": {"cat": "Événements", "sens": "standard", "couv": "slash", "desc": "Gérer les giveaways du serveur"},
    "economie solde": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Consulter un portefeuille"},
    "economie quotidien": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Récompense quotidienne"},
    "economie travail": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Gagner des pièces en travaillant"},
    "economie transferer": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Transférer des pièces"},
    "economie boutique": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Voir la boutique de badges"},
    "economie acheter": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Acheter un badge de profil"},
    "economie equiper": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Équiper un badge"},
    "economie classement": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Classement des portefeuilles"},
    "magasin": {"cat": "Économie", "sens": "public", "couv": "slash", "desc": "Acheter dans le magasin du serveur"},
    "config.economie": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau économie"},
    "backup": {"cat": "Backups", "sens": "standard", "couv": "slash", "discord_permission": "administrator", "desc": "Sauvegardes serveur"},
    "backup creer": {"cat": "Backups", "sens": "standard", "couv": "slash", "discord_permission": "administrator", "desc": "Créer une sauvegarde"},
    "backup lister": {"cat": "Backups", "sens": "standard", "couv": "slash", "discord_permission": "administrator", "desc": "Lister les sauvegardes"},
    "backup charger": {"cat": "Backups", "sens": "critique", "couv": "slash", "discord_permission": "administrator", "desc": "Charger une sauvegarde (destructif, propriétaire uniquement)"},
    "backup renommer": {"cat": "Backups", "sens": "standard", "couv": "slash", "discord_permission": "administrator", "desc": "Renommer une sauvegarde"},
    "backup supprimer": {"cat": "Backups", "sens": "critique", "couv": "slash", "discord_permission": "administrator", "desc": "Supprimer une sauvegarde"},
    "activer-premium": {"cat": "Configuration", "sens": "public", "couv": "slash", "desc": "Ajouter ce serveur à ses serveurs Premium"},
    "securite": {"cat": "Sécurité", "sens": "sensible", "couv": "slash", "desc": "Rapport de sécurité Premium"},
    "owner.acces": {"cat": "Permissions", "sens": "sensible", "couv": "panneau", "desc": "Ouvrir /permissions"},
    "owner.reset": {"cat": "Permissions", "sens": "critique", "couv": "panneau", "desc": "Réinitialiser les permissions"},
    "config.reglement": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau règlement"},
    "config.autorole": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau rôles auto"},
    "config.arrivee": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau arrivée/départ"},
    "config.tagroles": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau rôles par tag"},
    "config.invitations": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau invitations"},
    "config.service": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau prise de service"},
    "config.langue": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Choisir la langue du bot"},
    "config.vocalsupport": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau VocalSupport"},
    "config.pingvocal": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau ping vocal"},
    "config.niveaux": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau niveaux"},
    "config.evenements": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau événements"},
    "config.honeypot": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau honeypot"},
    "config.verification": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau vérification"},
    "config.logs": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau logs"},
    "config.stats": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau statistiques"},
    "config.hierarchie": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau hiérarchie"},
    "config.suggestions": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau suggestions"},
    "config.commandes": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau commandes perso"},
    "config.antiraid": {"cat": "Sécurité", "sens": "sensible", "couv": "panneau", "desc": "Configurer la Sécurité (protections)"},
    "config.giveaway": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Configurer les Giveaways"},
    "config.poll": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Configurer les Sondages"},
    "tickets.gerer": {"cat": "Tickets", "sens": "standard", "couv": "panneau", "desc": "Gérer les tickets"},
    "config.premium": {"cat": "Configuration", "sens": "standard", "couv": "panneau", "desc": "Panneau Premium"},
    "absences.gerer": {"cat": "Absences", "sens": "standard", "couv": "panneau", "desc": "Gérer les absences"},
    "blacklist.gerer": {"cat": "Blacklist", "sens": "critique", "couv": "global-bot", "desc": "Commandes bot (global)"},
}

CATEGORIES_ORDRE = ["Informations", "Alertes", "Configuration", "Niveaux", "Économie", "Modération", "Rôles",
                    "Invitations", "Remise à zéro", "Service", "Sécurité", "Backups",
                    "Logs", "Tickets", "Absences", "Suggestions", "Confidentialité",
                    "Permissions", "Blacklist", "Avis", "Owner"]

SENS_EMOJI = {"public": "🟢", "standard": "🔵", "sensible": "🟠", "critique": "🔴"}

SENS_LABEL = {"public": "public", "standard": "standard",
              "sensible": "sensible", "critique": "critique"}


def construire_registre(bot) -> dict:
    registre = {}
    try:
        for cmd in bot.tree.walk_commands():
            qn = cmd.qualified_name
            if qn in META:
                registre[qn] = dict(META[qn])
            elif qn.startswith("owner "):
                registre[qn] = {"cat": "Owner", "sens": "owner", "couv": "slash",
                                "desc": cmd.description or "Commande interne"}
            elif isinstance(cmd, app_commands.Group):
                continue
            else:
                print(f"[permissions] commande non répertoriée -> refusée par défaut : {qn}")
                registre[qn] = {"cat": "Autres", "sens": "sensible", "couv": "slash",
                                "desc": "Nouvelle commande (à classer)"}
    except Exception:
        traceback.print_exc()
    for qn, meta in META.items():
        if qn not in registre and meta["couv"] == "panneau":
            registre[qn] = dict(meta)
    return registre


_REGISTRE = None


def registre_pour(bot) -> dict:
    global _REGISTRE
    if _REGISTRE is None:
        _REGISTRE = construire_registre(bot)
    return _REGISTRE


def _defaut_conf() -> dict:
    return {
        "owners": [],
        "acces_owner": [],
        "acces_equipe": [],
        "admin_mode": "aucun",
        "admins": {},
        "membres": {},
        "roles": {},
        "bienvenue": False,
        "role_owner": None,
    }


def get_conf(guild_id: int) -> dict:
    conf = permissions_config.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        permissions_config[str(guild_id)] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    return conf


def sauvegarder():
    sauvegarder_json(PERMISSIONS_FILE, permissions_config)


def get_role_owner(guild_id: int):
    try:
        return get_conf(guild_id).get("role_owner")
    except Exception:
        return None


def set_role_owner(guild_id: int, role_id) -> None:
    try:
        conf = get_conf(guild_id)
        conf["role_owner"] = role_id
        sauvegarder()
    except Exception:
        pass


_PERMS_PRIVILEGIEES = discord.Permissions(
    administrator=True, manage_guild=True, manage_roles=True,
    manage_channels=True, manage_webhooks=True, manage_messages=True,
    ban_members=True, kick_members=True, moderate_members=True,
    view_audit_log=True,
)


def role_est_privilegie(role) -> bool:
    try:
        if role is None or role.is_default():
            return False
        perms = getattr(role, "permissions", None)
        if perms is not None and (perms.value & _PERMS_PRIVILEGIEES.value):
            return True
        rid = get_role_owner(role.guild.id)
        return rid is not None and role.id == int(rid)
    except Exception:
        return False


def bot_owners() -> list:
    try:
        from cogs.proprietaire_bot import OWNERS_PRINCIPAUX, AUTRES_OWNERS
        return list(OWNERS_PRINCIPAUX) + list(AUTRES_OWNERS)
    except Exception:
        return []


def est_owner_mybot(conf: dict, user_id: int) -> bool:
    try:
        return any(o.get("id") == user_id for o in (conf.get("owners") or []))
    except Exception:
        return False


def a_acces_owner(conf: dict, user_id: int) -> bool:
    try:
        return any(o.get("id") == user_id for o in (conf.get("acces_owner") or []))
    except Exception:
        return False


def a_acces_equipe(conf, user_id: int) -> bool:
    try:
        return any(o.get("id") == user_id for o in (conf.get("acces_equipe") or []))
    except Exception:
        return False


def peut_ouvrir_owner(member, conf: dict) -> bool:
    try:
        if _peut_administrer(member, conf):
            return True
    except Exception:
        pass
    try:
        return a_acces_owner(conf, member.id)
    except Exception:
        return False


def est_plein_acces(member, conf: dict) -> bool:
    try:
        return bool(_peut_administrer(member, conf))
    except Exception:
        return False


MSG_REFUS_MODIF = ("✕ Accès refusé : cette modification est réservée au "
                   "propriétaire du serveur ou aux Owners MonBot.")
MSG_REFUS_LECTURE = "✕ Accès refusé : ce panneau est réservé aux Owners MonBot."


async def _refuser(interaction, message: str = MSG_REFUS_MODIF) -> None:
    try:
        await interaction.response.send_message(message, ephemeral=True)
    except Exception:
        pass


def actions_de(conf: dict, user_id: int, role_ids=()) -> set:
    try:
        s = set((conf.get("admins", {}).get(str(user_id), {}).get("actions") or []))
        s |= set((conf.get("membres", {}).get(str(user_id), {}).get("actions") or []))
        roles = conf.get("roles", {}) or {}
        for rid in role_ids or ():
            try:
                ent = roles.get(str(int(rid))) or {}
            except (TypeError, ValueError):
                continue
            if isinstance(ent, dict):
                s |= set(ent.get("actions") or [])
        return s
    except Exception:
        return set()


def verifier(guild_id: int, owner_id: int, user_id: int, is_admin: bool,
             cmd_id: str, meta: dict | None, conf: dict | None,
             owners_bot: list, role_ids=(), permission_ok: bool = False) -> tuple:
    if meta is None:
        return False, "Commande inconnue : accès refusé par sécurité."
    if meta.get("sens") == "owner":
        if user_id in (owners_bot or []):
            return True, "owner du bot"
        return False, "Cette commande est réservée aux owners du bot."
    if meta.get("sens") == "public":
        return True, "publique"
    if user_id == owner_id:
        return True, "propriétaire du serveur"
    if user_id in (owners_bot or []):
        if cmd_id == "maintenance" or a_acces_equipe(conf, user_id):
            return True, ("commande technique" if cmd_id == "maintenance"
                          else "équipe du bot autorisée (=owner acces)")
    if permission_ok:
        return True, "permission Discord requise"
    if not isinstance(conf, dict):
        return False, "Configuration illisible : accès refusé."
    if est_owner_mybot(conf, user_id):
        return True, "owner MonBot"
    droits = actions_de(conf, user_id, role_ids)
    sens = meta.get("sens", "sensible")
    if sens == "critique":
        if cmd_id in droits:
            return True, "autorisation explicite"
        return False, "Action critique : autorisation explicite requise."
    if sens == "sensible":
        if cmd_id in droits or "*" in droits:
            return True, "autorisation explicite"
        return False, "Action sensible : autorisation explicite requise."
    if cmd_id in droits or "*" in droits:
        return True, "autorisation explicite"
    if is_admin and conf.get("admin_mode") == "tous":
        return True, "mode administrateurs"
    return False, "Accès non autorisé sur ce serveur. Demande à un owner MonBot."


def extraire_id(data: dict) -> str:
    try:
        nom = (data or {}).get("name", "?")
        for opt in (data or {}).get("options") or []:
            if opt.get("type") in (1, 2):
                nom += " " + opt.get("name", "")
                for sous in opt.get("options") or []:
                    if sous.get("type") == 1:
                        nom += " " + sous.get("name", "")
                        break
                break
        return nom
    except Exception:
        return "?"


PANNEAU_MAP = {
    ("cogs.menu_securite", "config_anti_raid"): "config.antiraid",
    ("cogs.menu_securite", "config_anti_webhook"): "config.antiraid",
    ("cogs.menu_securite", "config_anti_bot"): "config.antiraid",
    ("cogs.menu_securite", "config_anti_lien"): "config.antiraid",
    ("cogs.menu_securite", "config_anti_mention"): "config.antiraid",
    ("cogs.honeypot", "config_honeypot"): "config.honeypot",
    ("cogs.verification", "config_verification"): "config.verification",
    ("cogs.reglement", "config_reglement"): "config.reglement",
    ("cogs.roles_automatiques", "config_autorole"): "config.autorole",
    ("cogs.bienvenue_depart", "config_arrivee_depart"): "config.arrivee",
    ("cogs.invitations", "config_invitation"): "config.invitations",
    ("cogs.roles_tag", "config_tagroles"): "config.tagroles",
    ("cogs.tickets", "ticket_setup"): "tickets.gerer",
    ("cogs.prise_de_service", "prise_service_setup"): "config.service",
    ("cogs.vocal_support", "config_vocal_support"): "config.vocalsupport",
    ("cogs.langue", "config_langue"): "config.langue",
    ("cogs.pingvocal", "pingvocal"): "config.pingvocal",
    ("cogs.niveaux", "config_niveaux"): "config.niveaux",
    ("cogs.economie", "config_economie"): "config.economie",
    ("cogs.evenements", "config_evenements"): "config.evenements",
    ("cogs.evenements", "config_event_system"): "config.evenements",
    ("cogs.concours", "config_giveaway"): "config.giveaway",
    ("cogs.sondages", "config_poll"): "config.poll",
    ("cogs.journaux", "config_logs"): "config.logs",
    ("cogs.absences", "config_absences"): "absences.gerer",
    ("cogs.statistiques", "config_statistiques"): "config.stats",
    ("cogs.hierarchie", "config_hierarchie"): "config.hierarchie",
    ("cogs.suggestions", "config_suggestions"): "config.suggestions",
    ("cogs.commandes_personnalisees", "config_commandes_persos"): "config.commandes",
    ("cogs.premium", "config_premium"): "config.premium",
}


def acces_panneau(interaction, action_id: str) -> tuple:
    try:
        guild = interaction.guild
        if guild is None:
            return False, "Lance cette commande dans un serveur Discord, pas en message privé."

        meta = META.get(action_id)
        if meta is None:
            return False, "Panneau inconnu : accès refusé."
        try:
            is_admin = bool(interaction.user.guild_permissions.administrator)
        except Exception:
            is_admin = False
        try:
            role_ids = [r.id for r in getattr(interaction.user, "roles", []) or []]
        except Exception:
            role_ids = []
        return verifier(guild.id, guild.owner_id, interaction.user.id,
                        is_admin, action_id, meta,
                        permissions_config.get(str(guild.id)), bot_owners(), role_ids)
    except Exception:
        traceback.print_exc()
        return False, "Vérification impossible : accès refusé."


async def autoriser_interaction(interaction, bot) -> tuple:
    try:
        from core.langue import t
        if interaction.type != discord.InteractionType.application_command:
            return True, ""
        guild = interaction.guild
        if guild is None:
            return False, t(None, "errors.server_only")

        data = interaction.data if isinstance(interaction.data, dict) else {}
        cmd_id = extraire_id(data)
        if cmd_id == "owner" or cmd_id.startswith("owner "):
            try:
                from cogs.proprietaire_bot import est_owner_bot
                if not est_owner_bot(interaction.user.id):
                    return False, t(guild.id, "errors.access_denied")
            except Exception:
                return False, t(guild.id, "errors.access_denied")
        
        try:
            from core.stockage import owner_data
            if owner_data.get("maintenance"):
                try:
                    from cogs.proprietaire_bot import OWNERS_PRINCIPAUX, AUTRES_OWNERS
                    owners_bot = list(OWNERS_PRINCIPAUX) + list(AUTRES_OWNERS)
                except Exception:
                    owners_bot = []
                if interaction.user.id not in owners_bot:
                    if cmd_id != "maintenance" and not cmd_id.startswith("maintenance "):
                        return False, t(guild.id, "errors.maintenance")
        except Exception:
            pass
        
        try:
            from cogs.commandes_personnalisees import autorisation_perso
            decide, ok_perso, msg_perso = autorisation_perso(interaction, cmd_id)
            if decide:
                return ok_perso, msg_perso
        except Exception:
            traceback.print_exc()
        registre = registre_pour(bot)
        meta = registre.get(cmd_id)
        if meta is None:
            print(f"[permissions] id inconnu (hors arbre) : {cmd_id}")
            return False, "Commande inconnue : accès refusé par sécurité."
        if meta.get("sens") == "owner":
            try:
                from cogs.proprietaire_bot import est_owner_bot
                if not est_owner_bot(interaction.user.id):
                    return False, t(guild.id, "errors.access_denied")
            except Exception:
                return False, t(guild.id, "errors.access_denied")
        try:
            is_admin = bool(interaction.user.guild_permissions.administrator)
        except Exception:
            is_admin = False
        try:
            role_ids = [r.id for r in getattr(interaction.user, "roles", []) or []]
        except Exception:
            role_ids = []
        permission = meta.get("discord_permission") if meta else None
        permission_ok = bool(permission and getattr(
            getattr(interaction.user, "guild_permissions", None), permission, False))
        if permission and not permission_ok:
            return False, t(
                guild.id,
                "errors.discord_permission_required",
                permission=permission.replace("_", " "),
            )
        ok, raison = verifier(guild.id, guild.owner_id, interaction.user.id,
                              is_admin, cmd_id, meta, permissions_config.get(str(guild.id)),
                              bot_owners(), role_ids, permission_ok=permission_ok)
        if not ok and meta.get("sens") in ("sensible", "critique"):
            _audit_denied(guild.id, interaction.user.id, cmd_id)
        if not ok:
            return False, f"⛔ {raison}"
        return True, ""
    except Exception:
        traceback.print_exc()
        return False, t(
            getattr(interaction, "guild_id", None),
            "errors.access_denied",
        )


def installer_garde(bot):
    async def _garde(interaction):
        try:
            from core.configuration_globale import BOT_CONFIG
            from core.langue import definir_contexte, traduire_texte, t
            definir_contexte(interaction.guild_id)
            if (
                BOT_CONFIG["status"] == "En Maintenance"
                and interaction.type == discord.InteractionType.application_command
            ):
                cmd_id = extraire_id(
                    interaction.data if isinstance(interaction.data, dict) else {}
                )
                meta = registre_pour(bot).get(cmd_id, {})
                if meta.get("cat") not in {"Informations", "Modération", "Tickets"}:
                    await interaction.response.send_message(
                        "Bot non disponible pour le moment.",
                        ephemeral=True,
                    )
                    return False
            ok, msg = await autoriser_interaction(interaction, bot)
            if not ok:
                try:
                    await interaction.response.send_message(
                        traduire_texte(
                            msg or "✕ " + t(interaction.guild_id, "errors.access_denied"),
                            interaction.guild_id,
                        ),
                        ephemeral=True,
                    )
                except Exception:
                    pass
                return False
            return True
        except Exception:
            traceback.print_exc()
            return False

    bot.tree.interaction_check = _garde
    try:
        bot.tree._garde_permissions = True
    except Exception:
        pass


_dernier_audit = {}


def auditer(guild, titre: str, texte: str, auteur=None):
    try:
        gid = getattr(guild, "id", None)
        aid = getattr(auteur, "id", None)
        try:
            from core import smartlog
            smartlog.noter(gid, "permission", aid, titre, "ok", texte)
        except Exception:
            pass
        from cogs.journaux import log_mybot
        import asyncio
        try:
            asyncio.get_running_loop().create_task(
                log_mybot(guild, "mybot_config", titre, texte, auteur=auteur))
        except RuntimeError:
            pass
    except Exception:
        pass


def _audit_denied(guild_id: int, user_id: int, cmd_id: str):
    try:
        cle = (guild_id, user_id, cmd_id)
        if time.time() - _dernier_audit.get(cle, 0) < 120:
            return
        _dernier_audit[cle] = time.time()
        print(f"[permissions] accès refusé : guild={guild_id} user={user_id} cmd={cmd_id}")
    except Exception:
        pass


def _peut_administrer(member, conf: dict) -> bool:
    try:
        if member.id == member.guild.owner_id:
            return True
    except Exception:
        return False
    try:
        if member.id in bot_owners() and a_acces_equipe(conf, member.id):
            return True
    except Exception:
        pass
    return est_owner_mybot(conf, member.id)


def _mention(guild, uid: int) -> str:
    try:
        m = guild.get_member(int(uid))
        return f"{m.mention} (`{uid}`)" if m else f"`{uid}`"
    except Exception:
        return f"`{uid}`"


def _mention_role(guild, rid: int) -> str:
    try:
        r = guild.get_role(int(rid))
        return f"{r.mention} (`{rid}`)" if r else f"`{rid}`"
    except Exception:
        return f"`{rid}`"


class OwnerMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild

    def build_embed(self):
        conf = get_conf(self.guild.id)
        nb_owners = len(conf.get("owners", []) or [])
        nb_acces = len(conf.get("acces_owner", []) or [])
        nb_admins = len(conf.get("admins", {}) or {})
        nb_membres = len(conf.get("membres", {}) or {})
        nb_roles = len(conf.get("roles", {}) or {})
        mode = conf.get("admin_mode", "aucun")

        embed = ui.embed(
            "Gestion des accès — MonBot",
            "Choisis qui a le droit d'utiliser MonBot sur ce serveur.",
            sous_titre="Panneau du propriétaire")

        embed.add_field(
            name=ui.champ("Qui a accès"),
            value=(
                f"**Owners MonBot** · {nb_owners} · accès total, rien à cocher\n"
                f"**Accès limités** · {nb_acces} · ouvrent le panneau, ne modifient rien\n"
                f"**Administrateurs** · {nb_admins} · droits choisis par toi\n"
                f"**Membres** · {nb_membres} · droits choisis par toi\n"
                f"**Rôles** · {nb_roles} · droits partagés par tous leurs membres"
            ),
            inline=False)

        embed.add_field(
            name=ui.champ("À savoir"),
            value=(
                "Le propriétaire du serveur a **toujours** tous les accès.\n"
                "Les accès sensibles et critiques exigent une **autorisation "
                "explicite**, même en mode administrateurs.\n"
                f"Mode administrateurs : **{mode}**"
            ),
            inline=False)

        embed.set_footer(text=f"{ui.SIGNATURE}  ·  Ce panneau est privé et expire au bout de 5 minutes")
        return embed


    @discord.ui.button(label="Owners", emoji=ui.icone("shield"), row=0)
    async def owners(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = OwnersView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    @discord.ui.button(label="Administrateurs", emoji=ui.icone("badge_check"), row=0)
    async def admins(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = AdminListView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    @discord.ui.button(label="Rôles", emoji=ui.icone("trophy"), row=0)
    async def roles(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = RolePickView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    @discord.ui.button(label="Accès limités", emoji=ui.icone("lock"), row=0)
    async def acces_limit(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = AccesLimitesView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


    @discord.ui.button(label="Mode admins", emoji=ui.icone("gear"), row=1)
    async def mode_admins(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = AdminModeView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    @discord.ui.button(label="Aperçu", emoji=ui.icone("globe"), row=1)
    async def apercu(self, interaction, button):
        if not peut_ouvrir_owner(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction, MSG_REFUS_LECTURE)
            return
        v = ApercuView(self.guild)
        await interaction.response.edit_message(
            embed=ui.embed("Aperçu des permissions", "Sélectionne un membre (toi par défaut).",
                           sous_titre="Panneau du propriétaire"), view=v)

    @discord.ui.button(label="Commandes", emoji=ui.icone("terminal"), row=1)
    async def commandes(self, interaction, button):
        if not peut_ouvrir_owner(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction, MSG_REFUS_LECTURE)
            return
        v = CommandsView(self.guild)
        cats = [c for c in CATEGORIES_ORDRE if c in _actions_par_categorie()]
        await interaction.response.edit_message(
            embed=v.build_embed(cats[0] if cats else ""), view=v)

    @discord.ui.button(label="Diagnostic", emoji=ui.icone("chart"), row=1)
    async def diagnostic(self, interaction, button):
        if not peut_ouvrir_owner(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction, MSG_REFUS_LECTURE)
            return
        v = DiagnosticView(self.guild)
        await interaction.response.edit_message(
            embed=v.build_embed(interaction.client), view=v)

    @discord.ui.button(label="Guide", emoji=ui.icone("doc"), row=1)
    async def guide(self, interaction, button):
        await interaction.response.edit_message(embed=embed_guide(), view=RetourOwnerView(self.guild))


    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("cross"),
                       style=discord.ButtonStyle.red, row=2)
    async def reset(self, interaction, button):
        conf = get_conf(self.guild.id)
        is_guild_owner = interaction.user.id == self.guild.owner_id
        if not (is_guild_owner or (est_owner_mybot(conf, interaction.user.id)
                                   and "owner.reset" in actions_de(conf, interaction.user.id))):
            await _refuser(interaction)
            return
        await interaction.response.edit_message(
            embed=ui.embed("Réinitialiser les permissions",
                           "Efface **tous** les accès accordés sur ce serveur (owners, accès "
                           "limités, administrateurs, membres et rôles) et revient aux règles "
                           "strictes par défaut. **Les données du bot ne sont pas touchées.** "
                           "Confirmer ?",
                           sous_titre="Confirmation"),
            view=ResetPermView(self.guild))

    @discord.ui.button(label="Sauvegardes", emoji=ui.icone("file_text"), row=2)
    async def sauvegardes(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        try:
            from cogs.sauvegardes_bot import SauvegardesMainView
        except Exception:
            await interaction.response.send_message(
                "✕ Module de sauvegardes indisponible.", ephemeral=True)
            return
        v = SauvegardesMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class RetourOwnerView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


def diagnostics(bot, guild) -> list:
    sections = []

    from core.registre_extensions import EXTENSIONS_REQUISES
    chargees = set(getattr(bot, "extensions", {}))
    manquantes = [nom for nom in EXTENSIONS_REQUISES if nom not in chargees]
    lignes_modules = [f"{len(chargees & set(EXTENSIONS_REQUISES))}/{len(EXTENSIONS_REQUISES)} extensions chargées"]
    lignes_modules.extend(f"❌ {nom}" for nom in manquantes[:8])
    if not manquantes:
        lignes_modules.append("✅ Toutes les extensions sont chargées")
    sections.append(("🧩 Modules", lignes_modules))

    try:
        from core.fichiers_serveur import (
            mongodb_enabled,
            server_dataset_exists,
        )
        from core import stockage as stockage_bot
        lignes = []
        fichiers_globaux = {"owner_data.json", "stats_globales.json", "avis_cooldowns.json"}
        for nom, fichier in sorted(vars(stockage_bot).items()):
            if not nom.endswith("_FILE") or not isinstance(fichier, str) or not fichier.endswith(".json"):
                continue
            if Path(fichier).name == "premium_data.json":
                lignes.append(f"• {nom} : données Premium conservées localement")
                continue
            if Path(fichier).name in fichiers_globaux:
                lignes.append(f"• {nom} : données globales dans `save/global_v2/`")
                continue
            if mongodb_enabled():
                etat = "OK" if server_dataset_exists(guild.id, Path(fichier).name) else "pas encore créé pour ce serveur"
                lignes.append(f"• {nom} : {etat} (MongoDB)")
                continue
            from core import server_store
            existe = server_store.load_guild_dataset(Path(fichier).name, guild.id) is not None
            if not existe:
                lignes.append(f"• {nom} : pas encore créé pour ce serveur")
                continue
            lignes.append(f"• {nom} : OK")
        sections.append(("🗂️ Fichiers de ce serveur", lignes or ["Aucun fichier de configuration à vérifier"]))
    except Exception as exc:
        sections.append(("🗂️ Fichiers de ce serveur", [f"Vérification impossible : {type(exc).__name__}"]))

    try:
        garde = bool(getattr(getattr(bot, "tree", None), "_garde_permissions", False))
        conf = get_conf(guild.id)
        nb_droits = sum(len((e or {}).get("actions", []))
                        for bloc in ("admins", "membres", "roles")
                        for e in (conf.get(bloc) or {}).values() if isinstance(e, dict))
        sections.append(("🛡️ Permissions",
                         [f"Garde globale : {'✅ active' if garde else '❌ inactive'}",
                          f"Owners : {len(conf.get('owners', []))} · "
                          f"Mode admins : {conf.get('admin_mode')} · "
                          f"Droits explicites : {nb_droits}"]))
    except Exception as exc:
        sections.append(("🛡️ Permissions", [f"Vérification impossible : {type(exc).__name__}"]))

    try:
        from core import smartlog
        erreurs = smartlog.recentes(guild.id, categorie="erreur", limite=5)
        sections.append(("🧾 Erreurs récentes", erreurs or ["Aucune erreur récente enregistrée"]))
    except Exception as exc:
        sections.append(("🧾 Erreurs récentes", [f"Journal indisponible : {type(exc).__name__}"]))
    return sections


class DiagnosticView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild

    def build_embed(self, bot=None):
        lignes = []
        for titre, details in diagnostics(bot, self.guild):
            lignes.append(f"**{titre}**\n" + "\n".join(details[:12]))
        return ui.embed("Diagnostic — MonBot", "\n\n".join(lignes)[:4000] or "*vide*",
                        sous_titre="Lecture seule (aucune modification)")

    @discord.ui.button(label="Relancer", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=0)
    async def relancer(self, interaction, button):
        if not peut_ouvrir_owner(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction, MSG_REFUS_LECTURE)
            return
        v = DiagnosticView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(interaction.client), view=v)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=0)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class OwnersView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.add_item(_OwnerAddSelect())
        self.add_item(_OwnerDelSelect(guild))

    def build_embed(self):
        conf = get_conf(self.guild.id)
        lignes = [f"• {_mention(self.guild, o.get('id'))} — par <@{o.get('par')}> le "
                  f"<t:{int(float(o.get('le', 0)))}:D>" if o.get("le") else f"• {_mention(self.guild, o.get('id'))}"
                  for o in conf.get("owners", [])]
        return ui.embed("Owners MonBot",
                        f"Propriétaire Discord : <@{self.guild.owner_id}> (accès permanent)\n\n" +
                        ("\n".join(lignes) if lignes else "*Aucun owner ajouté.*"),
                        sous_titre="Panneau du propriétaire")

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=2)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _OwnerAddSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Ajouter un owner MonBot", min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        conf = get_conf(guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        cible = self.values[0]
        if cible.id == guild.owner_id or est_owner_mybot(conf, cible.id):
            await interaction.response.send_message("Déjà owner (ou propriétaire).", ephemeral=True)
            return
        if cible.bot:
            await interaction.response.send_message("Cette action s’applique uniquement à un bot Discord.", ephemeral=True)
            return
        conf["owners"].append({"id": cible.id, "par": interaction.user.id, "le": time.time()})
        sauvegarder()
        auditer(guild, "Owner ajouté", f"{cible.mention} ajouté par {interaction.user.mention}.",
                auteur=interaction.user)
        v = OwnersView(guild)
        await interaction.response.edit_message(content=f"{cible.mention} ajouté aux owners.",
                                                embed=v.build_embed(), view=v)


class _OwnerDelSelect(discord.ui.Select):
    def __init__(self, guild: discord.Guild):
        conf = get_conf(guild.id)
        opts = [discord.SelectOption(label=f"Owner {o.get('id')}", value=str(o.get("id")))
                for o in conf.get("owners", [])][:25]
        super().__init__(placeholder="Retirer un owner...", options=opts or
                         [discord.SelectOption(label="Aucun owner", value="aucun")],
                         min_values=1, max_values=1, row=1, disabled=not opts)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        conf = get_conf(guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        if self.values[0] == "aucun":
            await interaction.response.defer(ephemeral=True)
            return
        cible = int(self.values[0])
        if cible == interaction.user.id:
            await interaction.response.send_message("Tu ne peux pas te retirer toi-même.", ephemeral=True)
            return
        conf["owners"] = [o for o in conf.get("owners", []) if o.get("id") != cible]
        sauvegarder()
        auditer(guild, "Owner retiré", f"<@{cible}> retiré par {interaction.user.mention}.",
                auteur=interaction.user)
        v = OwnersView(guild)
        await interaction.response.edit_message(content="Owner retiré.", embed=v.build_embed(), view=v)


class AccesLimitesView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.add_item(_AccesAddSelect())
        self.add_item(_AccesDelSelect(guild))

    def build_embed(self):
        conf = get_conf(self.guild.id)
        lignes = []
        for o in conf.get("acces_owner", []) or []:
            uid = o.get("id")
            ligne = f"• {_mention(self.guild, uid)}"
            if o.get("par"):
                ligne += f" — ajouté par <@{o['par']}>"
            lignes.append(ligne)

        embed = ui.embed(
            "Accès limités au panneau",
            ("\n".join(lignes) if lignes else "*Aucun accès limité.*"),
            sous_titre="Consultation seule, sur ce serveur")
        embed.add_field(
            name=ui.champ("Ce que ça donne"),
            value="Ouvrir `/permissions` et consulter les droits.\n"
                  "**Aucun** droit de modification : ni ajout d'owner, ni "
                  "changement de droits, ni réinitialisation.",
            inline=False)
        equipe = [o.get("id") for o in (conf.get("acces_equipe") or []) if o.get("id")]
        if equipe:
            embed.add_field(
                name=ui.champ("Équipe du bot autorisée"),
                value=("\n".join(f"• {_mention(self.guild, uid)}" for uid in equipe)
                       + "\n*(plein accès « =owner acces », effacé au "
                           "démarrage du bot, retirable à tout moment "
                           "par la personne concernée via « =supp acces »)*"),
                inline=False)
        return embed

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=2)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _AccesAddSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Donner un accès limité...", min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        conf = get_conf(guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        cible = self.values[0]
        if cible.bot:
            await interaction.response.send_message("Un bot ne peut pas être membre du panel.",
                                                    ephemeral=True)
            return
        if cible.id == guild.owner_id or est_owner_mybot(conf, cible.id):
            await interaction.response.send_message("Cette personne a déjà un accès total.",
                                                    ephemeral=True)
            return
        if a_acces_owner(conf, cible.id):
            await interaction.response.send_message("Cet accès existe déjà.", ephemeral=True)
            return
        conf.setdefault("acces_owner", []).append(
            {"id": cible.id, "par": interaction.user.id, "le": time.time()})
        sauvegarder()
        auditer(guild, "Accès limité ajouté",
                f"{cible.mention} par {interaction.user.mention}.", auteur=interaction.user)
        v = AccesLimitesView(guild)
        await interaction.response.edit_message(content=f"Accès limité ajouté à {cible.mention}.",
                                                embed=v.build_embed(), view=v)


class _AccesDelSelect(discord.ui.Select):
    def __init__(self, guild: discord.Guild):
        conf = get_conf(guild.id)
        opts = []
        for o in (conf.get("acces_owner") or [])[:25]:
            uid = o.get("id")
            opts.append(discord.SelectOption(label=_mention(guild, uid)[:100], value=str(uid)))
        super().__init__(placeholder="Retirer un accès limité...", options=opts or
                         [discord.SelectOption(label="Aucun accès limité", value="aucun")],
                         min_values=1, max_values=1, row=1, disabled=not opts)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        conf = get_conf(guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        if self.values[0] == "aucun":
            await interaction.response.defer(ephemeral=True)
            return
        cible = int(self.values[0])
        conf["acces_owner"] = [o for o in (conf.get("acces_owner") or [])
                               if o.get("id") != cible]
        sauvegarder()
        auditer(guild, "Accès limité retiré",
                f"<@{cible}> par {interaction.user.mention}.", auteur=interaction.user)
        v = AccesLimitesView(guild)
        await interaction.response.edit_message(content="Accès limité retiré.",
                                                embed=v.build_embed(), view=v)


class AdminModeView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.add_item(_AdminPickSelect())
        self._maj()

    def _maj(self):
        mode = get_conf(self.guild.id).get("admin_mode", "aucun")
        self.m_strict.label = f"Strict {'●' if mode == 'aucun' else '○'}"
        self.m_tous.label = f"Tous les admins {'●' if mode == 'tous' else '○'}"
        self.m_sel.label = f"Sélection {'●' if mode == 'selection' else '○'}"

    def build_embed(self):
        conf = get_conf(self.guild.id)
        return ui.embed(
            "Permissions des administrateurs",
            "**Strict :** aucun accès auto (recommandé).\n"
            "**Tous les admins :** accès aux commandes standard (jamais les sensibles/protégées).\n"
            "**Sélection :** droits précis par administrateur ci-dessous.\n\n"
            "Les commandes sensibles/critiques exigent toujours une autorisation explicite.",
            sous_titre="Panneau du propriétaire")

    @discord.ui.button(label="Strict", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=0)
    async def m_strict(self, interaction, button):
        await self._set_mode(interaction, "aucun")

    @discord.ui.button(label="Tous les admins", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def m_tous(self, interaction, button):
        await self._set_mode(interaction, "tous")

    @discord.ui.button(label="Sélection", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def m_sel(self, interaction, button):
        await self._set_mode(interaction, "selection")

    async def _set_mode(self, interaction, mode):
        conf = get_conf(self.guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        conf["admin_mode"] = mode
        sauvegarder()
        auditer(self.guild, "Mode admins", f"Mode : **{mode}** (par {interaction.user.mention}).",
                auteur=interaction.user)
        self._maj()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=2)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _AdminPickSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Configurer un administrateur...", min_values=1, max_values=1, row=1)

    async def callback(self, interaction: discord.Interaction):
        if not est_plein_acces(interaction.user, get_conf(interaction.guild.id)):
            await _refuser(interaction)
            return
        v = GrantEditorView(interaction.guild, "user", self.values[0].id, True)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class MemberPickView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_MemberPickSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _MemberPickSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Choisir un membre...", min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not est_plein_acces(interaction.user, get_conf(interaction.guild.id)):
            await _refuser(interaction)
            return
        if self.values[0].bot:
            await interaction.response.send_message("Cette action s’applique uniquement à un bot Discord.", ephemeral=True)
            return
        v = GrantEditorView(interaction.guild, "user", self.values[0].id, False)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class RolePickView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_RolePickSelect())

    def build_embed(self):
        conf = get_conf(self.guild.id)
        roles = conf.get("roles", {}) or {}
        lignes = []
        for rid, ent in roles.items():
            try:
                rid_int = int(rid)
            except (TypeError, ValueError):
                continue
            nom = _mention_role(self.guild, rid_int)
            resume = _resume_droits(set((ent or {}).get("actions") or []))
            lignes.append(f"• {nom} — {resume}")
        if not lignes:
            lignes = ["*Aucun rôle configuré.*"]
        return ui.embed("Permissions des rôles",
                        ("\n".join(lignes)[:1500]
                         + "\n\nSélectionne un rôle : ses droits s'appliquent à tous ses membres."),
                        sous_titre="Panneau du propriétaire")

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _RolePickSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Choisir un rôle...", min_values=0, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not est_plein_acces(interaction.user, get_conf(interaction.guild.id)):
            await _refuser(interaction)
            return
        if not self.values:
            await interaction.response.send_message("Aucun rôle sélectionné.", ephemeral=True)
            return
        role = self.values[0]
        if getattr(role, "managed", False):
            await interaction.response.send_message(
                "Rôle géré par une intégration : choisis un rôle normal.", ephemeral=True)
            return
        v = GrantEditorView(interaction.guild, "role", role.id, False)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


def _actions_par_categorie() -> dict:
    cats = {}
    for qn, meta in META.items():
        if meta["couv"] == "global-bot":
            continue
        cats.setdefault(meta["cat"], []).append((qn, meta))
    return cats


def preset_safe() -> set:
    return {qn for qn, meta in META.items()
            if meta.get("couv") != "global-bot" and meta.get("sens") == "standard"}


def _resume_droits(droits: set) -> str:
    if not droits:
        return "aucun accès"
    if "*" in droits:
        return "tout"
    safe = preset_safe()
    if droits >= safe and not (droits - safe - {qn for qn, m in META.items() if m.get("sens") == "public"}):
        return "SAFE (sans sensible)"
    cats = sorted({META[a]["cat"] for a in droits if a in META})
    return ", ".join(cats[:3]) + ("…" if len(cats) > 3 else "") or f"{len(droits)} accès"


class AdminListView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.add_item(_AdminAddSelect())

    def build_embed(self):
        conf = get_conf(self.guild.id)
        admins = conf.get("admins", {}) or {}
        membres = conf.get("membres", {}) or {}

        lignes = []
        for uid, ent in admins.items():
            resume = _resume_droits(set((ent or {}).get("actions") or []))
            lignes.append(f"**{_mention(self.guild, int(uid))}** — {resume}")
        for uid, ent in membres.items():
            resume = _resume_droits(set((ent or {}).get("actions") or []))
            lignes.append(f"{_mention(self.guild, int(uid))} — {resume}")

        if not lignes:
            desc = ("*Aucune personne configurée.*\n\nAjoute quelqu'un ci-dessous : "
                    "il n'a pas besoin d'avoir la permission Administrateur Discord, "
                    "ses droits MonBot suffisent.")
        else:
            desc = ("\n".join(lignes)[:3500]
                    + "\n-# **En gras** : administrateur Discord. "
                      "Sinon : droits MonBot uniquement.")

        return ui.embed("Administrateurs et membres", desc,
                        sous_titre="SAFE = tout sauf sensible · Personnalisé = cocher par catégorie")

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _AdminAddSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Ajouter un administrateur...", min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        conf = get_conf(interaction.guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        cible = self.values[0]
        if cible.bot:
            await interaction.response.send_message("Cette action s’applique uniquement à un bot Discord.", ephemeral=True)
            return
        if cible.id == interaction.guild.owner_id or est_owner_mybot(conf, cible.id):
            await interaction.response.send_message("C'est déjà un owner (accès total).", ephemeral=True)
            return
        v = AdminEditView(interaction.guild, cible.id)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class AdminEditView(discord.ui.View):
    def __init__(self, guild: discord.Guild, cible_id: int):
        super().__init__(timeout=300)
        self.guild = guild
        self.cible_id = cible_id

    def build_embed(self):
        conf = get_conf(self.guild.id)
        droits = set(((conf.get("admins", {}) or {}).get(str(self.cible_id), {}) or {}).get("actions") or [])
        return ui.embed(f"Administrateur — {_mention(self.guild, self.cible_id)}",
                        f"Accès actuels : **{_resume_droits(droits)}**\n\n"
                        "**SAFE (recommandé) :** tout ce qui configure le serveur, "
                        "jamais le sensible (ban, kick, anti-raid, restaurations, suppressions).\n"
                        "**Personnalisé :** coche les catégories une par une.",
                        sous_titre="Panneau du propriétaire")

    @discord.ui.button(label="SAFE", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def safe(self, interaction, button):
        conf = get_conf(self.guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        _definir_droits(self.guild, "user", self.cible_id, preset_safe(), interaction.user.id, bloc="admins")
        auditer(self.guild, "Admin SAFE", f"<@{self.cible_id}> en SAFE par {interaction.user.mention}.",
                auteur=interaction.user)
        v = AdminListView(self.guild)
        await interaction.response.edit_message(content="SAFE appliqué (sans sensible).",
                                                embed=v.build_embed(), view=v)

    @discord.ui.button(label="Personnalisé", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=0)
    async def perso(self, interaction, button):
        if not est_plein_acces(interaction.user, get_conf(self.guild.id)):
            await _refuser(interaction)
            return
        v = GrantEditorView(self.guild, "user", self.cible_id, True)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    @discord.ui.button(label="Retirer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=0)
    async def retirer(self, interaction, button):
        conf = get_conf(self.guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        _definir_droits(self.guild, "user", self.cible_id, set(), interaction.user.id, bloc="admins")
        auditer(self.guild, "Admin retiré", f"<@{self.cible_id}> retiré par {interaction.user.mention}.",
                auteur=interaction.user)
        v = AdminListView(self.guild)
        await interaction.response.edit_message(content="Administrateur retiré.",
                                                embed=v.build_embed(), view=v)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = AdminListView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


def embed_guide() -> discord.Embed:
    return ui.embed(
        "Guide — accès MonBot en 2 minutes",
        "**1. Owner = accès total.** Bouton Owners, ajoute la personne, c'est fini : "
        "elle peut tout configurer, rien à cocher.\n\n"
        "**2. Administrateur = droits choisis.** Bouton Administrateurs, ajoute la personne "
        "(pas besoin qu'elle ait la permission Administrateur Discord), puis :\n"
        "• **SAFE** (recommandé) : tout ce qui configure, jamais le sensible "
        "(ban, kick, anti-raid, restaurations, suppressions).\n"
        "• **Personnalisé** : coche les catégories une par une.\n\n"
        "**3. Rôles.** Mêmes droits pour tout un rôle d'un coup.\n\n"
        "**4. Aperçu.** Vérifie ce que chacun peut vraiment faire.\n\n"
        "**5. Accès limités.** Donne à un membre le droit d'OUVRIR ce panneau "
        "en lecture seule, sans jamais pouvoir le modifier.\n\n"
        "Par défaut tout est fermé : seuls le propriétaire du serveur et les owners passent.",
        sous_titre="Panneau du propriétaire")


def _bloc_pour(guild, cible_id: int) -> str:
    try:
        m = guild.get_member(int(cible_id))
        if m is not None and bool(m.guild_permissions.administrator):
            return "admins"
    except Exception:
        pass
    return "membres"


def _definir_droits(guild, kind: str, cible_id: int, nouvelles: set, par_id: int, bloc: str | None = None):
    conf = get_conf(guild.id)
    if kind == "role":
        conf.setdefault("roles", {}).pop(str(cible_id), None)
        if nouvelles:
            conf["roles"][str(cible_id)] = {
                "actions": sorted(nouvelles), "par": par_id, "le": time.time()}
        sauvegarder()
        return
    for b in ("admins", "membres"):
        conf.setdefault(b, {}).pop(str(cible_id), None)
    if nouvelles:
        conf.setdefault(bloc or _bloc_pour(guild, cible_id), {})[str(cible_id)] = {
            "actions": sorted(nouvelles), "par": par_id, "le": time.time()}
    sauvegarder()


def _nom_cible(guild, kind: str, cible_id: int) -> str:
    if kind == "role":
        try:
            r = guild.get_role(int(cible_id))
            return f"{r.mention} (`{cible_id}`)" if r else f"rôle `{cible_id}` (supprimé ?)"
        except Exception:
            return f"rôle `{cible_id}`"
    return _mention(guild, cible_id)


def _droits_cible(conf: dict, kind: str, cible_id: int) -> set:
    if kind == "role":
        try:
            return set(((conf.get("roles", {}) or {}).get(str(int(cible_id))) or {}).get("actions") or [])
        except (TypeError, ValueError):
            return set()
    return actions_de(conf, cible_id)


class GrantEditorView(discord.ui.View):
    def __init__(self, guild: discord.Guild, kind: str, cible_id: int, est_admin: bool = False):
        super().__init__(timeout=300)
        self.guild = guild
        self.kind = kind
        self.cible_id = cible_id
        cats = [c for c in CATEGORIES_ORDRE if c in _actions_par_categorie()]
        self.add_item(_CategorieGrantSelect(cats))

    def build_embed(self):
        conf = get_conf(self.guild.id)
        droits = sorted(_droits_cible(conf, self.kind, self.cible_id))
        return ui.embed(f"Droits — {_nom_cible(self.guild, self.kind, self.cible_id)}",
                        "Droits explicites :\n" + ("\n".join(f"• `{a}`" for a in droits) if droits else "*aucun*") +
                        "\n\nChoisis une catégorie, puis clique pour activer / couper chaque accès.",
                        sous_titre="Panneau du propriétaire")

    @discord.ui.button(label="Tout retirer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def tout_retirer(self, interaction, button):
        conf = get_conf(self.guild.id)
        if not est_plein_acces(interaction.user, conf):
            await _refuser(interaction)
            return
        _definir_droits(self.guild, self.kind, self.cible_id, set(), interaction.user.id)
        auditer(self.guild, "Droits retirés", f"<@{self.cible_id}> par {interaction.user.mention}.",
                auteur=interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _CategorieGrantSelect(discord.ui.Select):
    def __init__(self, cats: list):
        super().__init__(placeholder="Catégorie d'actions...",
                         options=[discord.SelectOption(label=c, value=c) for c in cats],
                         min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not est_plein_acces(interaction.user, get_conf(interaction.guild.id)):
            await _refuser(interaction)
            return
        v = GrantToggleView(self.view.guild, self.view.kind, self.view.cible_id, self.values[0])
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class GrantToggleView(discord.ui.View):
    PAR_PAGE = 20

    def __init__(self, guild: discord.Guild, kind: str, cible_id: int,
                 categorie: str, page: int = 0):
        super().__init__(timeout=300)
        self.guild = guild
        self.kind = kind
        self.cible_id = cible_id
        self.categorie = categorie
        self.page = page
        self._construire()

    def _actions(self) -> list:
        return _actions_par_categorie().get(self.categorie, [])

    def nb_pages(self) -> int:
        return max(1, -(-len(self._actions()) // self.PAR_PAGE))

    def _construire(self):
        self.clear_items()
        self.page = max(0, min(self.page, self.nb_pages() - 1))
        droits = _droits_cible(get_conf(self.guild.id), self.kind, self.cible_id)
        actions = self._actions()
        tranche = actions[self.page * self.PAR_PAGE:(self.page + 1) * self.PAR_PAGE]

        for i, (qn, meta) in enumerate(tranche):
            actif = qn in droits
            libelle = meta.get("desc") or qn
            bouton = discord.ui.Button(
                label=f"{libelle[:74]}",
                style=discord.ButtonStyle.green if actif else discord.ButtonStyle.gray,
                emoji=ui.icone("check") if actif else ui.icone("cross"),
                custom_id=f"perm:{qn}",
                row=i // 5,
            )
            bouton.callback = self._fabriquer_toggle(qn)
            self.add_item(bouton)

        for label, cid, disabled, cb in (
            ("◀", "perm:prec", self.page <= 0, self._page_precedente),
            ("▶", "perm:suiv", self.page >= self.nb_pages() - 1, self._page_suivante),
            ("Tout", "perm:tout", False, self._fabriquer_tout_rien(True)),
            ("Rien", "perm:rien", False, self._fabriquer_tout_rien(False)),
            ("Retour", "perm:retour", False, self._retour),
        ):
            style = discord.ButtonStyle.secondary
            if cid == "perm:tout":
                style = discord.ButtonStyle.green
            elif cid == "perm:rien":
                style = discord.ButtonStyle.red
            b = discord.ui.Button(label=label, style=style,
                                  custom_id=cid, disabled=disabled, row=4)
            b.callback = cb
            self.add_item(b)

    def _fabriquer_toggle(self, action_id: str):
        async def _toggle(interaction: discord.Interaction):
            conf = get_conf(self.guild.id)
            if not est_plein_acces(interaction.user, conf):
                await _refuser(interaction)
                return
            droits = set(_droits_cible(conf, self.kind, self.cible_id))
            if action_id in droits:
                droits.discard(action_id)
                quoi = "coupé"
            else:
                droits.add(action_id)
                quoi = "accordé"
            _definir_droits(self.guild, self.kind, self.cible_id, droits, interaction.user.id,
                            bloc=("admins" if str(self.cible_id) in (conf.get("admins", {}) or {}) else None))
            auditer(self.guild, "Droit modifié",
                    f"<@{self.cible_id}> : `{action_id}` {quoi} (par {interaction.user.mention}).",
                    auteur=interaction.user)
            bouton = self._bouton_de(action_id)
            if bouton is not None:
                actif = action_id in set(_droits_cible(get_conf(self.guild.id),
                                                         self.kind, self.cible_id))
                bouton.style = discord.ButtonStyle.green if actif else discord.ButtonStyle.gray
                bouton.emoji = ui.icone("check") if actif else ui.icone("cross")
            await interaction.response.edit_message(content=f"`{action_id}` : {quoi}.",
                                                    embed=self.build_embed(), view=self)
        return _toggle

    def _bouton_de(self, action_id: str):
        for item in self.children:
            if getattr(item, "custom_id", None) == f"perm:{action_id}":
                return item
        return None

    async def _page_precedente(self, interaction):
        if self.page <= 0:
            await interaction.response.defer(ephemeral=True)
            return
        v = GrantToggleView(self.guild, self.kind, self.cible_id, self.categorie, self.page - 1)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    async def _page_suivante(self, interaction):
        if self.page + 1 >= self.nb_pages():
            await interaction.response.defer(ephemeral=True)
            return
        v = GrantToggleView(self.guild, self.kind, self.cible_id, self.categorie, self.page + 1)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    def _fabriquer_tout_rien(self, mettre: bool):
        async def _cb(interaction):
            conf = get_conf(self.guild.id)
            if not est_plein_acces(interaction.user, conf):
                await _refuser(interaction)
                return
            droits = set(_droits_cible(conf, self.kind, self.cible_id))
            cat_actions = {qn for qn, _ in self._actions()}
            droits = (droits | cat_actions) if mettre else (droits - cat_actions)
            _definir_droits(self.guild, self.kind, self.cible_id, droits, interaction.user.id,
                            bloc=("admins" if str(self.cible_id) in (conf.get("admins", {}) or {}) else None))
            auditer(self.guild, "Droits modifiés",
                    f"<@{self.cible_id}] [{self.categorie}] : {'tout' if mettre else 'rien'} "
                    f"(par {interaction.user.mention}).", auteur=interaction.user)
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

        return _cb

    async def _retour(self, interaction):
        v = GrantEditorView(self.guild, self.kind, self.cible_id)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)

    def build_embed(self):
        conf = get_conf(self.guild.id)
        droits = _droits_cible(conf, self.kind, self.cible_id)
        actions = self._actions()
        n = sum(1 for qn, _ in actions if qn in droits)
        total = len(actions)
        pages = self.nb_pages()
        titre = f"Droits — {self.categorie} ({n}/{total})"
        if pages > 1:
            titre += f" · page {self.page + 1}/{pages}"
        return ui.embed(titre,
                        "Vert = accordé, gris = coupé. Un clic inverse et enregistre aussitôt."
                        + ("\n-# Le libellé du bouton est l'action concernée ; son identifiant "
                           "technique est indiqué dans l'historique." if pages > 1 else ""),
                        sous_titre="Panneau du propriétaire")

class CommandsView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        cats = [c for c in CATEGORIES_ORDRE if c in _actions_par_categorie()]
        self.add_item(_CategorieBrowseSelect(cats))

    def build_embed(self, categorie: str):
        conf = get_conf(self.guild.id)
        lignes = []
        for qn, meta in _actions_par_categorie().get(categorie, []):
            badge = SENS_LABEL.get(meta["sens"], "")
            qui = _qui_a_acces(self.guild, conf, qn, meta)
            lignes.append(f"**{badge}** `{qn}` — {meta['desc']}\n{qui}")
        return ui.embed(f"Commandes — {categorie}", "\n".join(lignes)[:4000] or "*vide*",
                        sous_titre="public · standard · sensible · critique")

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _CategorieBrowseSelect(discord.ui.Select):
    def __init__(self, cats: list):
        super().__init__(placeholder="Catégorie...",
                         options=[discord.SelectOption(label=c, value=c, default=(i == 0)) for i, c in enumerate(cats)],
                         min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        v = CommandsView(interaction.guild)
        for item in v.children:
            if isinstance(item, _CategorieBrowseSelect):
                for opt in item.options:
                    opt.default = (opt.value == self.values[0])
        await interaction.response.edit_message(embed=v.build_embed(self.values[0]), view=v)


def _qui_a_acces(guild, conf: dict, qn: str, meta: dict) -> str:
    if meta["sens"] == "public":
        return "tout le monde"
    noms = ["owner Discord", "owners MonBot"]
    if meta["sens"] in ("standard",):
        if conf.get("admin_mode") == "tous":
            noms.append("tous les admins")
    if meta["sens"] == "critique":
        noms.append("autorisation explicite uniquement")
    else:
        porteurs = []
        for bloc in ("admins", "membres"):
            for uid, ent in (conf.get(bloc) or {}).items():
                acts = ent.get("actions") or []
                if qn in acts or "*" in acts:
                    porteurs.append(f"<@{uid}>")
        for rid, ent in (conf.get("roles") or {}).items():
            acts = (ent or {}).get("actions") or []
            if qn in acts or "*" in acts:
                porteurs.append(f"rôle <@&{rid}>")
        if porteurs:
            noms.append(", ".join(porteurs[:5]) + ("…" if len(porteurs) > 5 else ""))
    return ", ".join(noms)


def embed_sensibles(guild) -> discord.Embed:
    conf = get_conf(guild.id)
    lignes = []
    for qn, meta in META.items():
        if meta["sens"] not in ("sensible", "critique"):
            continue
        badge = SENS_EMOJI.get(meta["sens"], "")
        phase = "" if meta["couv"] == "slash" else f" [{meta['couv']}]"
        lignes.append(f"{badge} `{qn}`{phase}\n  → {_qui_a_acces(guild, conf, qn, meta)}")
    return ui.embed("Commandes sensibles & critiques", "\n".join(lignes)[:4000],
                    sous_titre="Refusées par défaut")


class ApercuView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_ApercuSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class _ApercuSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Voir les droits de... (défaut : toi)", min_values=0, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        conf = get_conf(guild.id)
        cible = self.values[0] if self.values else interaction.user
        lignes = []
        if cible.id == guild.owner_id:
            lignes.append("• Propriétaire Discord : **tout**.")
        if cible.id in bot_owners():
            lignes.append("• Propriétaire du bot : **tout**.")
        if est_owner_mybot(conf, cible.id):
            lignes.append("• Owner MonBot : **tout** (ce serveur).")
        try:
            admin = cible.guild_permissions.administrator
        except Exception:
            admin = False
        lignes.append(f"• Admin Discord : {'oui' if admin else 'non'} (mode : {conf.get('admin_mode')})")
        try:
            role_ids = [r.id for r in getattr(cible, "roles", []) or []]
            roles_noms = [f"<@&{r.id}>" for r in getattr(cible, "roles", []) or []]
        except Exception:
            role_ids, roles_noms = [], []
        if roles_noms:
            lignes.append("• Rôles : " + ", ".join(roles_noms[:8]))
        droits = sorted(actions_de(conf, cible.id, role_ids))
        lignes.append("• Droits explicites :\n" + ("\n".join(f"  `{a}`" for a in droits) if droits else "  *aucun*"))
        std_ok = sum(1 for qn, m in META.items() if m["couv"] == "slash" and m["sens"] == "standard"
                     and verifier(guild.id, guild.owner_id, cible.id, admin, qn, m, conf, bot_owners(), role_ids)[0])
        std_tot = sum(1 for m in META.values() if m["couv"] == "slash" and m["sens"] == "standard")
        lignes.append(f"• Commandes standard exécutables : **{std_ok}/{std_tot}**.")
        await interaction.response.edit_message(
            embed=ui.embed(f"Aperçu — {cible}", "\n".join(lignes)[:4000],
                           sous_titre="Panneau du propriétaire"), view=self.view)


class ResetPermView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=60)
        self.guild = guild

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        conf = get_conf(self.guild.id)
        is_guild_owner = interaction.user.id == self.guild.owner_id
        if not (is_guild_owner or (est_owner_mybot(conf, interaction.user.id)
                                   and "owner.reset" in actions_de(conf, interaction.user.id))):
            await interaction.response.send_message("Non autorisé.", ephemeral=True)
            return
        permissions_config[str(self.guild.id)] = _defaut_conf()
        sauvegarder()
        auditer(self.guild, "Permissions réinitialisées", f"Par {interaction.user.mention} (règles strictes).",
                auteur=interaction.user)
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(
            content="Permissions réinitialisées (strict). Données du bot intactes.",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = OwnerMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


@app_commands.command(name="permissions", description="Gérer les accès MonBot du serveur")
@app_commands.guild_only()
async def owner_command(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    conf = get_conf(interaction.guild.id)
    if not peut_ouvrir_owner(interaction.user, conf):
        await interaction.response.send_message(
            "⛔ Ce panneau est réservé au propriétaire du serveur, aux owners MonBot "
            "et aux accès `/permissions` accordés.", ephemeral=True)
        return
    v = OwnerMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


owner_command.error(gerer_erreur_permission)


TEXTE_BIENVENUE = (
    "Bienvenue dans MonBot !\n\n"
    "Petit tuto rapide (2 minutes) :\n"
    "1. Sur ton serveur, tape /permissions (réservé à toi et aux owners).\n"
    "2. Bouton Owners : ajoute quelqu'un = accès total, rien à cocher.\n"
    "3. Bouton Administrateurs : ajoute quelqu'un (pas besoin qu'il ait la "
    "permission Administrateur Discord), puis SAFE (recommandé : tout sauf "
    "le sensible comme ban, kick, anti-raid) ou Personnalisé (catégories à cocher).\n"
    "4. Bouton Aperçu : vérifie ce que chacun peut vraiment faire.\n\n"
    "Par défaut tout est fermé : seuls le propriétaire du serveur et les "
    "owners passent. Bon courage !"
)


def embed_bienvenue(guild_name: str | None = None) -> discord.Embed:
    titre = f"MonBot installé sur {guild_name}" if guild_name else "MonBot installé"
    return ui.embed(
        titre,
        "Le propriétaire a normalement reçu le tuto en privé.\n\n"
        "**Pour commencer :** tape `/permissions` sur ton serveur, ajoute tes Owners "
        "(accès total) puis tes Administrateurs (SAFE ou personnalisé), "
        "et contrôle avec Aperçu.",
        sous_titre="MonBot")


class PermissionsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        try:
            conf = get_conf(guild.id)
            if conf.get("bienvenue"):
                return
            conf["bienvenue"] = True
            sauvegarder()
            envoye = False
            try:
                owner = guild.owner or await self.bot.fetch_user(guild.owner_id)
                if owner is not None and not getattr(owner, "bot", False):
                    try:
                        await owner.send(embed=ui.embed("Bienvenue dans MonBot !", TEXTE_BIENVENUE,
                                                        sous_titre="Tuto rapide"))
                    except (discord.Forbidden, discord.HTTPException):
                        await owner.send(f"**Bienvenue dans MonBot !**\n\n{TEXTE_BIENVENUE}")
                    envoye = True
            except (discord.Forbidden, discord.HTTPException):
                pass
            except Exception:
                traceback.print_exc()
            if not envoye:
                try:
                    salon = guild.system_channel
                    if isinstance(salon, discord.TextChannel):
                        perms = salon.permissions_for(guild.me) if guild.me else None
                        if perms is None or (perms.send_messages and perms.embed_links):
                            await salon.send(
                                embed=embed_bienvenue(getattr(guild, "name", None)),
                                allowed_mentions=discord.AllowedMentions.none())
                except Exception:
                    pass
        except Exception:
            traceback.print_exc()


def reset_acces_owner_une_fois() -> None:
    if permissions_config.get("_acces_owner_reset"):
        return
    for cle, conf in permissions_config.items():
        if cle.startswith("_") or not isinstance(conf, dict):
            continue
        if conf.get("acces_owner") or conf.get("acces_equipe"):
            conf["acces_owner"] = []
            conf["acces_equipe"] = []
    permissions_config["_acces_owner_reset"] = True
    sauvegarder()


def nettoyer_acces_equipe_au_demarrage() -> None:
    n = 0
    for cle, conf in permissions_config.items():
        if cle.startswith("_") or not isinstance(conf, dict):
            continue
        if conf.get("acces_equipe"):
            conf["acces_equipe"] = []
            n += 1
    if n:
        sauvegarder()


async def setup(bot):
    await bot.add_cog(PermissionsCog(bot))
    try:
        nettoyer_acces_equipe_au_demarrage()
    except Exception as e:
        print(f"[permissions] reset acces_equipe impossible : {e}")
    try:
        reset_acces_owner_une_fois()
    except Exception as e:
        print(f"[permissions] reset acces_owner impossible : {e}")

