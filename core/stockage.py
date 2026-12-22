## By j6hf - stockage.py
## Pas de betises avec mon bot

from pathlib import Path

from core.ecrivain_json import ecrivain

CONFIG_FILE = "config.json"
REGLEMENT_FILE = "reglement.json"
AUTOROLE_FILE = "autoroles.json"
AUTOROLE_VOCAL_FILE = "autoroles_vocal.json"
TICKET_CONFIG_FILE = "ticket_config.json"
TICKETS_FILE = "tickets.json"
TICKETS_ARCHIVES_FILE = "tickets_archives.json"
ARRIVEE_DEPART_FILE = "arrivee_depart.json"
INVITATIONS_FILE = "invitations.json"
PRISE_SERVICE_FILE = "prise_service.json"
HONEYPOT_FILE = "honeypot.json"
AVIS_FILE = "avis.json"
AVIS_COOLDOWNS_FILE = "avis_cooldowns.json"
VERIFICATION_FILE = "verification.json"
EVENEMENTS_FILE = "evenements.json"
GIVEAWAYS_FILE = "giveaways.json"
SONDAGES_FILE = "sondages.json"
OWNER_DATA_FILE = "owner_data.json"
LOGS_FILE = "logs_config.json"
ABSENCES_FILE = "absences.json"
STATS_FILE = "statistiques_config.json"
STATS_GLOBALES_FILE = "stats_globales.json"
PERMISSIONS_FILE = "permissions_config.json"
WHITELIST_FILE = "whitelist.json"
HIERARCHIE_FILE = "hierarchie_config.json"
COMMANDES_PERSO_FILE = "commandes_personnalisees.json"
SMARTLOG_FILE = "smartlog.json"
SUGGESTIONS_FILE = "suggestions.json"
TAGROLES_FILE = "tagroles.json"
PREMIUM_FILE = "premium_data.json"
ECONOMIE_FILE = "economie.json"
ECONOMIE_CONFIG_FILE = "economie_config.json"
VOCAL_SUPPORT_FILE = "vocal_support.json"
PING_VOCAL_FILE = "pingvocal.json"
LANGUE_FILE = "langue.json"
MESSAGES_PANEL_FILE = "messages_panel.json"
NOTIFICATIONS_FILE = "notifications.json"
WARNINGS_FILE = "warnings.json"
MODERATION_STATE_FILE = "moderation_state.json"


def charger_json(fichier):
    from core.fichiers_serveur import read_dataset

    nom = Path(fichier).name
    ecrivain.vider_fichier(nom)
    partage = read_dataset(nom)
    return partage if isinstance(partage, dict) else {}


def sauvegarder_json(fichier, data):
    from core.fichiers_serveur import dataset_supported

    nom = Path(fichier).name
    if not dataset_supported(nom) or not isinstance(data, dict):
        raise ValueError(f"Format de données non pris en charge : {fichier}")
    ecrivain.planifier(nom, data)


config = charger_json(CONFIG_FILE)
reglement_config = charger_json(REGLEMENT_FILE)
autorole_config = charger_json(AUTOROLE_FILE)
autorole_vocal_config = charger_json(AUTOROLE_VOCAL_FILE)
ticket_config = charger_json(TICKET_CONFIG_FILE)
tickets_data = charger_json(TICKETS_FILE)
tickets_archives = charger_json(TICKETS_ARCHIVES_FILE)
arrivee_depart_config = charger_json(ARRIVEE_DEPART_FILE)
invitations_data = charger_json(INVITATIONS_FILE)
prise_service_data = charger_json(PRISE_SERVICE_FILE)
honeypot_config = charger_json(HONEYPOT_FILE)
avis_config = charger_json(AVIS_FILE)
verification_config = charger_json(VERIFICATION_FILE)
evenements_data = charger_json(EVENEMENTS_FILE)
giveaways_data = charger_json(GIVEAWAYS_FILE)
sondages_data = charger_json(SONDAGES_FILE)
owner_data = charger_json(OWNER_DATA_FILE)
logs_config = charger_json(LOGS_FILE)
absences_data = charger_json(ABSENCES_FILE)
stats_config = charger_json(STATS_FILE)
stats_globales = charger_json(STATS_GLOBALES_FILE)
permissions_config = charger_json(PERMISSIONS_FILE)
whitelist_data = charger_json(WHITELIST_FILE)
hierarchie_data = charger_json(HIERARCHIE_FILE)
commandes_perso = charger_json(COMMANDES_PERSO_FILE)
smartlogs = charger_json(SMARTLOG_FILE)
suggestions_data = charger_json(SUGGESTIONS_FILE)
tagroles_data = charger_json(TAGROLES_FILE)
premium_data = charger_json(PREMIUM_FILE)
economie_data = charger_json(ECONOMIE_FILE)
economie_config = charger_json(ECONOMIE_CONFIG_FILE)
vocal_support_data = charger_json(VOCAL_SUPPORT_FILE)
pingvocal_data = charger_json(PING_VOCAL_FILE)
langue_data = charger_json(LANGUE_FILE)
messages_panel_data = charger_json(MESSAGES_PANEL_FILE)
notifications_data = charger_json(NOTIFICATIONS_FILE)
warnings_data = charger_json(WARNINGS_FILE)
moderation_state_data = charger_json(MODERATION_STATE_FILE)


_DICTS_PAR_FICHIER = (
    (config, CONFIG_FILE),
    (reglement_config, REGLEMENT_FILE),
    (autorole_config, AUTOROLE_FILE),
    (autorole_vocal_config, AUTOROLE_VOCAL_FILE),
    (ticket_config, TICKET_CONFIG_FILE),
    (tickets_data, TICKETS_FILE),
    (tickets_archives, TICKETS_ARCHIVES_FILE),
    (arrivee_depart_config, ARRIVEE_DEPART_FILE),
    (invitations_data, INVITATIONS_FILE),
    (prise_service_data, PRISE_SERVICE_FILE),
    (honeypot_config, HONEYPOT_FILE),
    (avis_config, AVIS_FILE),
    (verification_config, VERIFICATION_FILE),
    (evenements_data, EVENEMENTS_FILE),
    (giveaways_data, GIVEAWAYS_FILE),
    (sondages_data, SONDAGES_FILE),
    (owner_data, OWNER_DATA_FILE),
    (logs_config, LOGS_FILE),
    (absences_data, ABSENCES_FILE),
    (stats_config, STATS_FILE),
    (stats_globales, STATS_GLOBALES_FILE),
    (permissions_config, PERMISSIONS_FILE),
    (whitelist_data, WHITELIST_FILE),
    (hierarchie_data, HIERARCHIE_FILE),
    (commandes_perso, COMMANDES_PERSO_FILE),
    (smartlogs, SMARTLOG_FILE),
    (suggestions_data, SUGGESTIONS_FILE),
    (tagroles_data, TAGROLES_FILE),
    (premium_data, PREMIUM_FILE),
    (economie_data, ECONOMIE_FILE),
    (economie_config, ECONOMIE_CONFIG_FILE),
    (vocal_support_data, VOCAL_SUPPORT_FILE),
    (pingvocal_data, PING_VOCAL_FILE),
    (langue_data, LANGUE_FILE),
    (messages_panel_data, MESSAGES_PANEL_FILE),
    (notifications_data, NOTIFICATIONS_FILE),
    (warnings_data, WARNINGS_FILE),
    (moderation_state_data, MODERATION_STATE_FILE),
)


def recharger_en_place() -> list:
    recharges = []
    for data, fichier in _DICTS_PAR_FICHIER:
        if not isinstance(data, dict):
            continue
        try:
            nouveau = charger_json(fichier)
            if not isinstance(nouveau, dict):
                nouveau = {}
            data.clear()
            data.update(nouveau)
            recharges.append(fichier)
        except Exception as e:
            print(f"⚠️ recharger_en_place {fichier} : {e}")
    return recharges


def sauvegarder_premium() -> None:
    sauvegarder_json(PREMIUM_FILE, premium_data)

invites_cache = {}


def est_whiteliste(guild_id: int, user_id: int, owner_id=None) -> bool:
    try:
        if owner_id is not None and int(user_id) == int(owner_id):
            return True
        return str(user_id) in (whitelist_data.get(str(guild_id)) or {})
    except Exception:
        return False


def flush_maintenant() -> None:
    for data, fichier in _DICTS_PAR_FICHIER:
        if isinstance(data, dict):
            ecrivain.planifier(fichier, data)
    ecrivain.vider()


_DONNEES_PAR_SERVEUR = [
    ("config", CONFIG_FILE, config),
    ("reglement", REGLEMENT_FILE, reglement_config),
    ("autoroles", AUTOROLE_FILE, autorole_config),
    ("autoroles_vocal", AUTOROLE_VOCAL_FILE, autorole_vocal_config),
    ("ticket_config", TICKET_CONFIG_FILE, ticket_config),
    ("tickets_archives", TICKETS_ARCHIVES_FILE, tickets_archives),
    ("arrivee_depart", ARRIVEE_DEPART_FILE, arrivee_depart_config),
    ("invitations", INVITATIONS_FILE, invitations_data),
    ("prise_service", PRISE_SERVICE_FILE, prise_service_data),
    ("honeypot", HONEYPOT_FILE, honeypot_config),
    ("avis", AVIS_FILE, avis_config),
    ("verification", VERIFICATION_FILE, verification_config),
    ("evenements", EVENEMENTS_FILE, evenements_data),
    ("giveaways", GIVEAWAYS_FILE, giveaways_data),
    ("sondages", SONDAGES_FILE, sondages_data),
    ("logs", LOGS_FILE, logs_config),
    ("absences", ABSENCES_FILE, absences_data),
    ("statistiques", STATS_FILE, stats_config),
    ("permissions", PERMISSIONS_FILE, permissions_config),
    ("whitelist", WHITELIST_FILE, whitelist_data),
    ("hierarchie", HIERARCHIE_FILE, hierarchie_data),
    ("commandes_perso", COMMANDES_PERSO_FILE, commandes_perso),
    ("smartlog", SMARTLOG_FILE, smartlogs),
    ("suggestions", SUGGESTIONS_FILE, suggestions_data),
    ("tagroles", TAGROLES_FILE, tagroles_data),
    ("economie", ECONOMIE_FILE, economie_data),
    ("economie_config", ECONOMIE_CONFIG_FILE, economie_config),
    ("vocal_support", VOCAL_SUPPORT_FILE, vocal_support_data),
    ("langue", LANGUE_FILE, langue_data),
    ("ping_vocal", PING_VOCAL_FILE, pingvocal_data),
    ("messages_panel", MESSAGES_PANEL_FILE, messages_panel_data),
    ("warnings", WARNINGS_FILE, warnings_data),
    ("moderation_state", MODERATION_STATE_FILE, moderation_state_data),
]


def purger_serveur(guild_id) -> int:
    gid = str(guild_id)
    purges = 0

    for nom, fichier, donnees in _DONNEES_PAR_SERVEUR:
        try:
            if isinstance(donnees, dict) and gid in donnees:
                del donnees[gid]
                sauvegarder_json(fichier, donnees)
                purges += 1
        except Exception as e:
            print(f"⚠️ Purge serveur {gid} : échec sur {nom} : {e}")

    try:
        touches = False
        for cle, t in list(tickets_data.items()):
            if isinstance(t, dict) and str(t.get("guild_id", "")) == gid:
                del tickets_data[cle]
                touches = True
        if touches:
            sauvegarder_json(TICKETS_FILE, tickets_data)
            purges += 1
    except Exception as e:
        print(f"⚠️ Purge serveur {gid} : échec sur tickets : {e}")

    try:
        items = smartlogs.get("items")
        if isinstance(items, list):
            restants = [
                it for it in items
                if not (isinstance(it, dict) and str(it.get("guild", "")) == gid)
            ]
            if len(restants) != len(items):
                smartlogs["items"] = restants
                sauvegarder_json(SMARTLOG_FILE, smartlogs)
                purges += 1
    except Exception as e:
        print(f"⚠️ Purge serveur {gid} : échec sur smartlog : {e}")

    try:
        touches = False
        activite = premium_data.get("activite")
        if isinstance(activite, dict) and gid in activite:
            del activite[gid]
            touches = True
        if touches:
            sauvegarder_json(PREMIUM_FILE, premium_data)
            purges += 1
    except Exception as e:
        print(f"⚠️ Purge serveur {gid} : échec sur premium : {e}")

    try:
        vocal = charger_json("vocal_bot.json")
        salons = vocal.get("salons")
        if isinstance(salons, dict) and gid in salons:
            del salons[gid]
            sauvegarder_json("vocal_bot.json", vocal)
            purges += 1
    except Exception as e:
        print(f"⚠️ Purge serveur {gid} : échec sur vocal_bot : {e}")

    return purges

