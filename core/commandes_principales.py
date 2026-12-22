## By j6hf - commandes_principales.py
## Pas de betises avec mon bot

from typing import NamedTuple


class CommandePrincipale(NamedTuple):
    nom: str
    module: str
    attribut: str
    obligatoire: bool = True


COMMANDES_PRINCIPALES = (
    CommandePrincipale("/ping", "core.groupes_slash", "ping_group"),
    CommandePrincipale("/rôle", "core.groupes_slash", "role_group"),
    CommandePrincipale("/list", "core.groupes_slash", "list_group"),
    CommandePrincipale("/reset", "core.groupes_slash", "reset_group"),
    CommandePrincipale("/prise", "core.groupes_slash", "prise_group"),
    CommandePrincipale("/ban", "cogs.moderation", "ban_command", False),
    CommandePrincipale("/kick", "cogs.moderation", "kick_command", False),
    CommandePrincipale("/clear", "cogs.moderation", "clear_command", False),
    CommandePrincipale("/reglages", "cogs.menu_reglages", "reglages_command"),
    CommandePrincipale("/help", "cogs.aide", "help_command"),
    CommandePrincipale(
        "/permissions", "cogs.permissions", "owner_command"
    ),
    CommandePrincipale("/whitelist", "cogs.whitelist", "whitelist_command"),
    CommandePrincipale(
        "/confidentialite",
        "cogs.confidentialite",
        "confidentialite_command",
    ),
    CommandePrincipale(
        "/suggestion", "cogs.suggestions", "suggestion_command"
    ),
    CommandePrincipale("/securite", "cogs.premium", "securite_command"),
    CommandePrincipale("/activer-premium", "cogs.premium", "activer_premium_command"),
)
