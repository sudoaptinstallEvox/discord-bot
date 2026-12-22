## By j6hf - groupes_slash.py
## Pas de betises avec mon bot

from discord import app_commands

ping_group = app_commands.Group(
    name="ping",
    description="Commandes liées au ping du bot",
    guild_only=True
)

role_group = app_commands.Group(
    name="rôle",
    description="Commandes liées aux rôles",
    guild_only=True
)

list_group = app_commands.Group(
    name="list",
    description="Commandes pour consulter des statistiques",
    guild_only=True
)

reset_group = app_commands.Group(
    name="reset",
    description="Commandes de réinitialisation",
    guild_only=True
)

prise_group = app_commands.Group(
    name="prise",
    description="Commandes liées à la prise de service",
    guild_only=True
)
