## By j6hf - aide.py
## Pas de betises avec mon bot

import discord
from discord import app_commands

from core import ui
from core.langue import t


ORDRE = [
    "Informations", "Modération", "Configuration", "Sécurité", "Rôles",
    "Tickets", "Événements", "Niveaux", "Économie", "Suggestions", "Avis",
    "Invitations", "Service", "Absences", "Backups", "Logs",
    "Confidentialité", "Permissions", "Blacklist", "Owner", "Autres",
]


def _owner(user_id: int) -> bool:
    try:
        from cogs.proprietaire_bot import est_owner_bot
        return bool(est_owner_bot(user_id))
    except Exception:
        return False


def _commandes(interaction: discord.Interaction, owner: bool) -> dict[str, list[tuple[str, str]]]:
    from cogs.permissions import META

    result = {}
    for command in interaction.client.tree.walk_commands():
        if isinstance(command, app_commands.Group):
            continue
        name = command.qualified_name
        meta = META.get(name, {})
        category = "Owner" if name == "ownerannoucement" or name.startswith("owner ") else meta.get("cat", "Autres")
        if category == "Owner" and not owner:
            continue
        result.setdefault(category, []).append((name, command.description or meta.get("desc", "Commande du bot")))
    return result


def _categorie_traduite(guild_id, categorie: str) -> str:
    cles = {
        "Informations": "information", "Configuration": "configuration",
        "Modération": "moderation", "Sécurité": "security", "Rôles": "roles",
        "Niveaux": "levels", "Économie": "economy", "Événements": "events",
        "Tickets": "tickets", "Avis": "reviews", "Suggestions": "suggestions",
        "Invitations": "invites", "Absences": "absences", "Service": "service",
        "Backups": "backups", "Logs": "logs", "Confidentialité": "privacy", "Permissions": "permissions",
        "Owner": "owner", "Autres": "other",
    }
    cle = cles.get(categorie)
    return t(guild_id, f"help.category.{cle}") if cle else categorie


def _embed_categorie(guild_id, categorie: str, commandes: list[tuple[str, str]], owner: bool) -> discord.Embed:
    categorie_affichee = _categorie_traduite(guild_id, categorie)
    embed = ui.embed(
        f"MonBot · {categorie_affichee}",
        t(guild_id, "help.choose"),
        sous_titre=t(guild_id, "help.subtitle"),
    )
    lignes = [f"`/{nom}` — {description[:110]}" for nom, description in commandes]
    contenu = "\n".join(lignes) or t(guild_id, "help.none")
    morceaux = []
    while contenu:
        partie = contenu[:1000]
        if len(contenu) > 1000 and "\n" in partie:
            partie = partie.rsplit("\n", 1)[0]
        morceaux.append(partie)
        contenu = contenu[len(partie):].lstrip("\n")
    for index, partie in enumerate(morceaux[:20]):
        nom = categorie_affichee if index == 0 else f"{categorie_affichee} · {t(guild_id, 'help.more')} {index + 1}"
        embed.add_field(name=nom, value=partie, inline=False)
    embed.set_footer(text=f"{t(guild_id, 'help.footer')} · {len(commandes)} commande(s)")
    return embed


class AideSelect(discord.ui.Select):
    def __init__(self, view: "AideView"):
        self.aide_view = view
        options = [discord.SelectOption(label=_categorie_traduite(view.guild_id, cat)[:100], value=cat)
                   for cat in view.categories[:25]]
        super().__init__(placeholder=t(view.guild_id, "help.select"), options=options)

    async def callback(self, interaction: discord.Interaction):
        categorie = self.values[0]
        commandes = self.aide_view.commandes.get(categorie, [])
        await interaction.response.edit_message(
            embed=_embed_categorie(self.aide_view.guild_id, categorie, commandes, self.aide_view.owner),
            view=self.aide_view,
        )


class AideView(discord.ui.View):
    def __init__(self, author_id: int, guild_id, commandes: dict[str, list[tuple[str, str]]], owner: bool):
        super().__init__(timeout=300)
        self.author_id = author_id
        self.commandes = commandes
        self.owner = owner
        self.guild_id = guild_id
        self.categories = [cat for cat in ORDRE if cat in commandes]
        self.categories.extend(sorted(set(commandes) - set(self.categories), key=str.casefold))
        if self.categories:
            self.add_item(AideSelect(self))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Eh ! Tu n'as pas les droits de faire ça", ephemeral=True)
            return False
        return True


@app_commands.command(name="help", description="Parcourir les commandes de MonBot par catégorie")
async def help_command(interaction: discord.Interaction):
    owner = _owner(interaction.user.id)
    commandes = _commandes(interaction, owner)
    view = AideView(interaction.user.id, interaction.guild_id, commandes, owner)
    categorie = view.categories[0] if view.categories else "Informations"
    await interaction.response.send_message(
        embed=_embed_categorie(interaction.guild_id, categorie, commandes.get(categorie, []), owner),
        view=view,
        ephemeral=True,
    )
