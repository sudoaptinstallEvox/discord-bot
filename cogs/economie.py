## By j6hf - economie.py
## Pas de betises avec mon bot

import asyncio
import logging
import secrets
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.image_profil import generer_carte_profil, progression_xp
from core.stockage import economie_config, economie_data, sauvegarder_json
from cogs.niveaux import ajouter_xp, niveaux_xp, sauvegarder_niveaux

LOGGER = logging.getLogger("mybot.economie")
ECONOMIE_FILE = "economie.json"
ECONOMIE_CONFIG_FILE = "economie_config.json"
PLAFOND_SOLDE = 1_000_000_000_000
PLAFOND_TRANSFERT = 1_000_000
MAGASIN_MAX_ARTICLES = 25
MAGASIN_STOCK_MAX = 99
RECOMPENSES_MAGASIN = {"xp": "XP", "pieces": "Pièces", "role": "Rôle"}
ECONOMIE_DEFAUTS = {
    "quotidien_min": 100,
    "quotidien_max": 250,
    "travail_min": 25,
    "travail_max": 100,
    "delai_quotidien_heures": 24,
    "delai_travail_minutes": 60,
}
BADGES = {
    "etoile": {"nom": "Étoile", "prix": 500},
    "lune": {"nom": "Lune", "prix": 1200},
    "couronne": {"nom": "Couronne", "prix": 3000},
}
_VERROUS: dict[int, asyncio.Lock] = {}


def _verrou(guild_id: int) -> asyncio.Lock:
    if guild_id not in _VERROUS:
        _VERROUS[guild_id] = asyncio.Lock()
    return _VERROUS[guild_id]


def _compte(guild_id: int, user_id: int) -> dict:
    serveur = economie_data.setdefault(str(guild_id), {})
    if not isinstance(serveur, dict):
        LOGGER.warning("Données économiques invalides pour le serveur %s", guild_id)
        serveur = economie_data[str(guild_id)] = {}
    membres = serveur.setdefault("membres", {})
    if not isinstance(membres, dict):
        LOGGER.warning("Comptes économiques invalides pour le serveur %s", guild_id)
        membres = serveur["membres"] = {}
    compte = membres.setdefault(str(user_id), {})
    if not isinstance(compte, dict):
        LOGGER.warning("Compte économique invalide pour %s/%s", guild_id, user_id)
        compte = membres[str(user_id)] = {}

    solde = compte.get("solde", 0)
    if isinstance(solde, bool) or not isinstance(solde, int) or solde < 0:
        LOGGER.warning("Solde invalide pour %s/%s", guild_id, user_id)
        solde = 0
    compte["solde"] = min(solde, PLAFOND_SOLDE)

    for cle in ("quotidien", "travail"):
        valeur = compte.get(cle, 0)
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
            valeur = 0
        compte[cle] = max(0.0, float(valeur))

    inventaire = compte.get("inventaire", [])
    if not isinstance(inventaire, list):
        inventaire = []
    compte["inventaire"] = list(dict.fromkeys(
        item for item in inventaire if isinstance(item, str) and item in BADGES
    ))
    badge = compte.get("badge")
    compte["badge"] = badge if badge in compte["inventaire"] else None
    return compte


def economie_active(guild_id: int) -> bool:
    return get_reglages_economie(guild_id)["active"]


def get_reglages_economie(guild_id: int) -> dict:
    configuration = economie_config.get(str(guild_id))
    if not isinstance(configuration, dict):
        configuration = {}
    reglages = {"active": bool(configuration.get("actif", False))}
    limites = {
        "quotidien_min": (1, 1_000_000),
        "quotidien_max": (1, 1_000_000),
        "travail_min": (1, 1_000_000),
        "travail_max": (1, 1_000_000),
        "delai_quotidien_heures": (1, 168),
        "delai_travail_minutes": (5, 1440),
    }
    for key, default in ECONOMIE_DEFAUTS.items():
        value = configuration.get(key, default)
        minimum, maximum = limites[key]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            value = default
        reglages[key] = value
    if reglages["quotidien_min"] > reglages["quotidien_max"]:
        reglages["quotidien_min"] = ECONOMIE_DEFAUTS["quotidien_min"]
        reglages["quotidien_max"] = ECONOMIE_DEFAUTS["quotidien_max"]
    if reglages["travail_min"] > reglages["travail_max"]:
        reglages["travail_min"] = ECONOMIE_DEFAUTS["travail_min"]
        reglages["travail_max"] = ECONOMIE_DEFAUTS["travail_max"]
    return reglages


async def _verifier_economie(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        await interaction.response.send_message(
            "Cette commande est utilisable dans un serveur.", ephemeral=True
        )
        return False
    if not economie_active(interaction.guild.id):
        await interaction.response.send_message(
            "Le système d’économie est désactivé sur ce serveur.", ephemeral=True
        )
        return False
    return True


def _sauvegarder() -> None:
    sauvegarder_json(ECONOMIE_FILE, economie_data)


def _article_normalise(article) -> dict | None:
    if not isinstance(article, dict):
        return None
    identifiant = str(article.get("id") or "").strip()
    nom = str(article.get("nom") or "").strip()
    if not identifiant or not nom:
        return None
    description = str(article.get("description") or "").strip()
    emoji = str(article.get("emoji") or "").strip()
    prix = article.get("prix")
    if isinstance(prix, bool) or not isinstance(prix, int) or prix < 0:
        prix = 0
    stock = article.get("stock", 1)
    if isinstance(stock, bool) or not isinstance(stock, int):
        stock = 1
    stock = max(0, min(MAGASIN_STOCK_MAX, stock))
    stock_infini = bool(article.get("stock_infini"))
    recompense = article.get("recompense")
    if recompense not in RECOMPENSES_MAGASIN:
        recompense = "xp"
    valeur = article.get("valeur", 0)
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
        valeur = 0
    role_id = str(article.get("role_id") or "").strip()
    if not role_id.isascii() or not role_id.isdecimal():
        role_id = ""
    if recompense in {"xp", "pieces"} and valeur <= 0:
        return None
    if recompense == "role" and not role_id:
        return None
    return {
        "id": identifiant,
        "nom": nom[:80],
        "description": description[:250],
        "emoji": emoji[:40],
        "prix": min(prix, 1_000_000_000),
        "stock": stock,
        "stock_infini": stock_infini,
        "recompense": recompense,
        "valeur": min(valeur, 1_000_000_000),
        "role_id": role_id,
    }


def get_magasin(guild_id: int) -> list[dict]:
    conf = economie_config.get(str(guild_id))
    magasin = conf.get("magasin") if isinstance(conf, dict) else None
    articles = magasin.get("articles") if isinstance(magasin, dict) else None
    if not isinstance(articles, list):
        return []
    resultat = []
    for article in articles[:MAGASIN_MAX_ARTICLES]:
        propre = _article_normalise(article)
        if propre is not None:
            resultat.append(propre)
    return resultat


def _magasin_brut(guild_id: int) -> list:
    conf = economie_config.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = economie_config[str(guild_id)] = {}
    magasin = conf.setdefault("magasin", {})
    if not isinstance(magasin, dict):
        magasin = conf["magasin"] = {}
    articles = magasin.setdefault("articles", [])
    if not isinstance(articles, list):
        articles = magasin["articles"] = []
    return articles


def _texte_recompense_magasin(article: dict, guild=None) -> str:
    if article["recompense"] == "xp":
        return f"{_format_monnaie(article['valeur'])} XP"
    if article["recompense"] == "pieces":
        return f"{_format_monnaie(article['valeur'])} pièces"
    role = None
    if guild is not None and article.get("role_id", "").isdigit():
        role = guild.get_role(int(article["role_id"]))
    if role is None:
        return "Rôle indisponible"
    return role.mention


def _embed_magasin(guild: discord.Guild, articles: list[dict]) -> discord.Embed:
    lignes = []
    for article in articles:
        if article["stock_infini"]:
            stock = "∞"
        elif article["stock"] <= 0:
            stock = "épuisé"
        else:
            stock = str(article["stock"])
        emoji = f"{article['emoji']} " if article["emoji"] else ""
        description = f" — {article['description']}" if article["description"] else ""
        lignes.append(
            f"{emoji}**{article['nom']}**{description}\n"
            f"`{_format_monnaie(article['prix'])} pièces` · Stock : **{stock}** · "
            f"Récompense : {_texte_recompense_magasin(article, guild)}"
        )
    embed = ui.embed(
        f"Magasin — {guild.name}",
        "\n\n".join(lignes)[:4000],
        couleur=ui.VIOLET,
    )
    embed.set_footer(text="Choisis un article puis clique sur Acheter.")
    return embed


def purger_utilisateur(guild_id: int, user_id: int) -> int:
    serveur = economie_data.get(str(guild_id))
    membres = serveur.get("membres") if isinstance(serveur, dict) else None
    if not isinstance(membres, dict) or str(user_id) not in membres:
        return 0
    del membres[str(user_id)]
    _sauvegarder()
    return 1


def _format_monnaie(montant: int) -> str:
    return f"{montant:,}".replace(",", " ")


def _xp_et_rang(guild_id: int, user_id: int) -> tuple[int, int]:
    classement = _classement_xp(guild_id)
    for rang, (uid, xp) in enumerate(classement, start=1):
        if uid == str(user_id):
            return xp, rang
    return 0, len(classement) + 1


def _classement_xp(guild_id: int) -> list[tuple[str, int]]:
    scores = niveaux_xp.get(str(guild_id), {})
    if not isinstance(scores, dict):
        return []
    valides = []
    for user_id, score in scores.items():
        if isinstance(score, bool) or not isinstance(score, int) or score < 0:
            continue
        if not str(user_id).isascii() or not str(user_id).isdecimal():
            continue
        valides.append((str(user_id), score))
    return sorted(valides, key=lambda ligne: (-ligne[1], int(ligne[0])))


def _classement_economie(guild_id: int) -> list[tuple[str, int]]:
    serveur = economie_data.get(str(guild_id), {})
    membres = serveur.get("membres", {}) if isinstance(serveur, dict) else {}
    if not isinstance(membres, dict):
        return []
    scores = []
    for user_id, compte in membres.items():
        if not isinstance(compte, dict):
            continue
        if not str(user_id).isascii() or not str(user_id).isdecimal():
            continue
        solde = compte.get("solde", 0)
        if isinstance(solde, int) and not isinstance(solde, bool) and solde > 0:
            scores.append((str(user_id), solde))
    return sorted(scores, key=lambda ligne: (-ligne[1], int(ligne[0])))


class EconomieCog(commands.Cog):
    economie = app_commands.Group(
        name="economie",
        description="Portefeuille et activités économiques du serveur",
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="profil", description="Afficher ta carte XP et économie")
    @app_commands.guild_only()
    @app_commands.describe(membre="Afficher le profil d'un autre membre")
    async def profil(
        self, interaction: discord.Interaction,
        membre: discord.Member | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        cible = membre or interaction.user
        actif = economie_active(guild.id)
        compte = _compte(guild.id, cible.id) if actif else {"solde": 0, "badge": None}
        xp_total, rang = _xp_et_rang(guild.id, cible.id)
        niveau, progression, progression_max = progression_xp(xp_total)
        badge = BADGES.get(compte["badge"], {}).get("nom")
        try:
            avatar = await cible.display_avatar.read()
        except discord.HTTPException as exc:
            LOGGER.warning("Avatar indisponible pour la carte de profil %s: %s", cible.id, exc)
            avatar = None
        carte = generer_carte_profil(
            cible.display_name, guild.name, xp_total, niveau, progression,
            progression_max, compte["solde"], rang, badge, avatar,
        )
        embed = ui.embed(
            f"Profil de {cible.display_name}",
            f"**Niveau {niveau} · Rang #{rang}**\n"
            f"{_format_monnaie(xp_total)} XP · "
            + (f"{_format_monnaie(compte['solde'])} pièces" if actif else "Économie désactivée"),
            miniature=None,
        )
        embed.set_image(url="attachment://profil.png")
        await interaction.response.send_message(
            embed=embed, file=discord.File(carte, filename="profil.png")
        )

    @app_commands.command(name="classement", description="Voir le classement XP du serveur")
    @app_commands.guild_only()
    async def classement(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        scores = _classement_xp(guild.id)[:10]
        if not scores:
            await interaction.response.send_message(
                embed=ui.embed("Classement XP", "Aucun XP n'a encore été gagné.")
            )
            return
        lignes = []
        for place, (user_id, xp) in enumerate(scores, start=1):
            niveau, _, _ = progression_xp(xp)
            membre = guild.get_member(int(user_id))
            nom = membre.display_name if membre else f"<@{user_id}>"
            lignes.append(
                f"**{place}.** {nom} · niveau **{niveau}** · "
                f"**{_format_monnaie(xp)} XP**"
            )
        await interaction.response.send_message(
            embed=ui.embed("Classement XP", "\n".join(lignes))
        )

    @economie.command(name="solde", description="Consulter le portefeuille d'un membre")
    @app_commands.describe(membre="Membre dont afficher le solde")
    async def solde(
        self, interaction: discord.Interaction,
        membre: discord.Member | None = None,
    ) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        cible = membre or interaction.user
        compte = _compte(guild.id, cible.id)
        await interaction.response.send_message(
            embed=ui.embed(
                f"Portefeuille de {cible.display_name}",
                f"**{_format_monnaie(compte['solde'])} pièces**",
                miniature=cible.display_avatar.url,
            )
        )

    @economie.command(name="quotidien", description="Récupérer ta récompense quotidienne")
    async def quotidien(self, interaction: discord.Interaction) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        async with _verrou(guild.id):
            compte = _compte(guild.id, interaction.user.id)
            reglages = get_reglages_economie(guild.id)
            maintenant = time.time()
            disponible = compte["quotidien"] + reglages["delai_quotidien_heures"] * 3600
            if maintenant < disponible:
                await interaction.response.send_message(
                    f"Tu pourras récupérer ta récompense <t:{int(disponible)}:R>.",
                    ephemeral=True,
                )
                return
            recompense = reglages["quotidien_min"] + secrets.randbelow(
                reglages["quotidien_max"] - reglages["quotidien_min"] + 1
            )
            if compte["solde"] + recompense > PLAFOND_SOLDE:
                await interaction.response.send_message(
                    "Ton portefeuille a atteint sa limite.", ephemeral=True
                )
                return
            compte["solde"] += recompense
            compte["quotidien"] = maintenant
            _sauvegarder()
        await interaction.response.send_message(
            embed=ui.embed(
                "Récompense quotidienne",
                f"Tu as reçu **{_format_monnaie(recompense)} pièces**.\n"
                f"Nouveau solde : **{_format_monnaie(compte['solde'])} pièces**.",
                couleur=ui.SUCCES,
            ),
            ephemeral=True,
        )

    @economie.command(name="travail", description="Travailler pour gagner des pièces")
    async def travail(self, interaction: discord.Interaction) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        async with _verrou(guild.id):
            compte = _compte(guild.id, interaction.user.id)
            reglages = get_reglages_economie(guild.id)
            maintenant = time.time()
            disponible = compte["travail"] + reglages["delai_travail_minutes"] * 60
            if maintenant < disponible:
                await interaction.response.send_message(
                    f"Tu pourras retravailler <t:{int(disponible)}:R>.",
                    ephemeral=True,
                )
                return
            recompense = reglages["travail_min"] + secrets.randbelow(
                reglages["travail_max"] - reglages["travail_min"] + 1
            )
            if compte["solde"] + recompense > PLAFOND_SOLDE:
                await interaction.response.send_message(
                    "Ton portefeuille a atteint sa limite.", ephemeral=True
                )
                return
            compte["solde"] += recompense
            compte["travail"] = maintenant
            _sauvegarder()
        await interaction.response.send_message(
            embed=ui.embed(
                "Fin de service",
                f"Tu as gagné **{_format_monnaie(recompense)} pièces**.\n"
                f"Nouveau solde : **{_format_monnaie(compte['solde'])} pièces**.",
                couleur=ui.SUCCES,
            ),
            ephemeral=True,
        )

    @economie.command(name="transferer", description="Envoyer des pièces à un membre")
    @app_commands.describe(membre="Membre à créditer", montant="Nombre de pièces à envoyer")
    async def transferer(
        self,
        interaction: discord.Interaction,
        membre: discord.Member,
        montant: app_commands.Range[int, 1, PLAFOND_TRANSFERT],
    ) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        if membre.bot or membre.id == interaction.user.id:
            await interaction.response.send_message(
                "Choisis un autre membre humain du serveur.", ephemeral=True
            )
            return
        async with _verrou(guild.id):
            envoyeur = _compte(guild.id, interaction.user.id)
            destinataire = _compte(guild.id, membre.id)
            if envoyeur["solde"] < montant:
                await interaction.response.send_message(
                    "Tu n'as pas assez de pièces pour ce transfert.", ephemeral=True
                )
                return
            if destinataire["solde"] + montant > PLAFOND_SOLDE:
                await interaction.response.send_message(
                    "Le portefeuille du destinataire a atteint sa limite.",
                    ephemeral=True,
                )
                return
            envoyeur["solde"] -= montant
            destinataire["solde"] += montant
            _sauvegarder()
        await interaction.response.send_message(
            embed=ui.embed(
                "Transfert effectué",
                f"{interaction.user.mention} a envoyé "
                f"**{_format_monnaie(montant)} pièces** à {membre.mention}.",
                couleur=ui.SUCCES,
            ),
            allowed_mentions=discord.AllowedMentions(users=[interaction.user, membre]),
        )

    @app_commands.command(name="magasin", description="Ouvrir le magasin du serveur")
    @app_commands.guild_only()
    async def magasin(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        articles = get_magasin(guild.id)
        if not articles:
            await interaction.response.send_message(
                "Aucun magasin na etais configurée sur ce serveur", ephemeral=True
            )
            return
        if not economie_active(guild.id):
            await interaction.response.send_message(
                "Le système d’économie est désactivé sur ce serveur.", ephemeral=True
            )
            return
        view = MagasinView(guild, interaction.user.id, articles)
        await interaction.response.send_message(
            embed=view.build_embed(), view=view, ephemeral=True
        )

    @economie.command(name="boutique", description="Découvrir les badges du serveur")
    async def boutique(self, interaction: discord.Interaction) -> None:
        if not await _verifier_economie(interaction):
            return
        lignes = [
            f"**{badge['nom']}** · `{identifiant}` · "
            f"**{_format_monnaie(badge['prix'])} pièces**"
            for identifiant, badge in BADGES.items()
        ]
        await interaction.response.send_message(
            embed=ui.embed(
                "Boutique des badges",
                "\n".join(lignes)
                + "\n\nAchète avec `/economie acheter`, puis équipe ton badge.",
            ),
            ephemeral=True,
        )

    @economie.command(name="acheter", description="Acheter un badge de profil")
    @app_commands.choices(objet=[
        app_commands.Choice(name="Étoile · 500 pièces", value="etoile"),
        app_commands.Choice(name="Lune · 1 200 pièces", value="lune"),
        app_commands.Choice(name="Couronne · 3 000 pièces", value="couronne"),
    ])
    async def acheter(
        self, interaction: discord.Interaction, objet: app_commands.Choice[str]
    ) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        identifiant = objet.value
        badge = BADGES[identifiant]
        async with _verrou(guild.id):
            compte = _compte(guild.id, interaction.user.id)
            if identifiant in compte["inventaire"]:
                await interaction.response.send_message(
                    "Tu possèdes déjà ce badge.", ephemeral=True
                )
                return
            if compte["solde"] < badge["prix"]:
                await interaction.response.send_message(
                    f"Il te faut **{_format_monnaie(badge['prix'])} pièces**.",
                    ephemeral=True,
                )
                return
            compte["solde"] -= badge["prix"]
            compte["inventaire"].append(identifiant)
            _sauvegarder()
        await interaction.response.send_message(
            embed=ui.embed(
                "Badge acheté",
                f"**{badge['nom']}** a été ajouté à ton inventaire. "
                "Utilise `/economie equiper` pour l'afficher sur ton profil.",
                couleur=ui.SUCCES,
            ),
            ephemeral=True,
        )

    @economie.command(name="equiper", description="Choisir le badge affiché sur ton profil")
    @app_commands.choices(objet=[
        app_commands.Choice(name="Étoile", value="etoile"),
        app_commands.Choice(name="Lune", value="lune"),
        app_commands.Choice(name="Couronne", value="couronne"),
    ])
    async def equiper(
        self, interaction: discord.Interaction, objet: app_commands.Choice[str]
    ) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        async with _verrou(guild.id):
            compte = _compte(guild.id, interaction.user.id)
            if objet.value not in compte["inventaire"]:
                await interaction.response.send_message(
                    "Tu ne possèdes pas ce badge. Consulte `/economie boutique`.",
                    ephemeral=True,
                )
                return
            compte["badge"] = objet.value
            _sauvegarder()
        await interaction.response.send_message(
            f"Badge **{BADGES[objet.value]['nom']}** équipé sur `/profil`.",
            ephemeral=True,
        )

    @economie.command(name="classement", description="Voir les plus grandes fortunes du serveur")
    async def classement_economie(self, interaction: discord.Interaction) -> None:
        if not await _verifier_economie(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Cette commande est utilisable dans un serveur.", ephemeral=True
            )
            return
        scores = _classement_economie(guild.id)[:10]
        if not scores:
            await interaction.response.send_message(
                embed=ui.embed("Fortunes du serveur", "Aucun portefeuille n'est encore créé.")
            )
            return
        lignes = [
            f"**{place}.** <@{user_id}> · **{_format_monnaie(solde)} pièces**"
            for place, (user_id, solde) in enumerate(scores, start=1)
        ]
        await interaction.response.send_message(
            embed=ui.embed("Fortunes du serveur", "\n".join(lignes))
        )


class MagasinSelect(discord.ui.Select):
    def __init__(self, articles: list[dict], row: int = 0):
        options = []
        for article in articles[:MAGASIN_MAX_ARTICLES]:
            if article["stock_infini"]:
                statut = "Stock illimité"
            elif article["stock"] <= 0:
                statut = "Rupture de stock"
            else:
                statut = f"Stock : {article['stock']}"
            options.append(discord.SelectOption(
                label=article["nom"][:100],
                value=article["id"],
                description=f"{_format_monnaie(article['prix'])} pièces · {statut}"[:100],
            ))
        super().__init__(
            placeholder="Choisir un article…",
            min_values=1, max_values=1, options=options, row=row,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.selected = self.values[0]
        self.view.buy.disabled = False
        await interaction.response.edit_message(view=self.view)


class MagasinBuyButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Acheter", style=discord.ButtonStyle.success,
            row=1, disabled=True,
        )

    async def callback(self, interaction: discord.Interaction):
        await self.view.acheter(interaction)


class MagasinView(discord.ui.View):
    def __init__(self, guild: discord.Guild, user_id: int, articles: list[dict]):
        super().__init__(timeout=300)
        self.guild = guild
        self.user_id = user_id
        self.articles = articles
        self.selected = None
        self.add_item(MagasinSelect(articles, row=0))
        self.buy = MagasinBuyButton()
        self.add_item(self.buy)

    def build_embed(self) -> discord.Embed:
        return _embed_magasin(self.guild, self.articles)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Ce magasin appartient à un autre membre.", ephemeral=True
            )
            return False
        return True

    async def acheter(self, interaction: discord.Interaction) -> None:
        if not self.selected:
            await interaction.response.send_message(
                "Choisis d’abord un article.", ephemeral=True
            )
            return
        guild = interaction.guild or self.guild
        member = interaction.user
        erreur = None
        achete = None
        solde_apres = None
        async with _verrou(guild.id):
            articles = _magasin_brut(guild.id)
            article = next(
                (item for item in articles
                 if isinstance(item, dict) and str(item.get("id") or "") == self.selected),
                None,
            )
            propre = _article_normalise(article) if article is not None else None
            if propre is None or article is None:
                erreur = "Cet article n’existe plus."
            elif not economie_active(guild.id):
                erreur = "Le système d’économie est désactivé sur ce serveur."
            elif not propre["stock_infini"] and propre["stock"] <= 0:
                erreur = "Cet article est en rupture de stock."
            else:
                compte = _compte(guild.id, member.id)
                if compte["solde"] < propre["prix"]:
                    erreur = f"Il te faut **{_format_monnaie(propre['prix'])} pièces**."
                role = None
                if erreur is None and propre["recompense"] == "role":
                    role = (
                        guild.get_role(int(propre["role_id"]))
                        if propre["role_id"].isdigit() else None
                    )
                    if (
                        role is None
                        or not role.is_assignable()
                        or (guild.me is not None and role >= guild.me.top_role)
                    ):
                        erreur = (
                            "La récompense de cet article est indisponible. "
                            "Préviens un administrateur."
                        )
                if (
                    erreur is None
                    and propre["recompense"] == "pieces"
                    and compte["solde"] - propre["prix"] + propre["valeur"] > PLAFOND_SOLDE
                ):
                    erreur = "Ton portefeuille a atteint sa limite."
                if erreur is None and role is not None:
                    try:
                        await member.add_roles(
                            role, reason=f"Magasin : achat de {propre['nom']}"
                        )
                    except discord.HTTPException:
                        erreur = (
                            "Le rôle n’a pas pu être attribué. "
                            "Préviens un administrateur."
                        )
                if erreur is None:
                    compte["solde"] -= propre["prix"]
                    if propre["recompense"] == "pieces":
                        compte["solde"] += propre["valeur"]
                    if not propre["stock_infini"]:
                        article["stock"] = max(0, propre["stock"] - 1)
                        article["stock_infini"] = False
                    _sauvegarder()
                    if propre["recompense"] == "xp":
                        await ajouter_xp(member, propre["valeur"])
                        sauvegarder_niveaux()
                    sauvegarder_json(ECONOMIE_CONFIG_FILE, economie_config)
                    solde_apres = compte["solde"]
                    achete = propre
        if erreur is not None or achete is None:
            await interaction.response.send_message(
                erreur or "Achat impossible.", ephemeral=True
            )
            return
        self.articles = get_magasin(guild.id)
        nouvelle = MagasinView(guild, self.user_id, self.articles)
        await interaction.response.edit_message(
            embed=nouvelle.build_embed(), view=nouvelle
        )
        if achete["recompense"] == "xp":
            recompense = f"Tu as reçu **{_format_monnaie(achete['valeur'])} XP**."
        elif achete["recompense"] == "pieces":
            recompense = f"Tu as reçu **{_format_monnaie(achete['valeur'])} pièces**."
        else:
            recompense = f"Rôle attribué : {_texte_recompense_magasin(achete, guild)}."
        await interaction.followup.send(
            embed=ui.embed(
                "Achat effectué",
                f"**{achete['nom']}** acheté pour "
                f"**{_format_monnaie(achete['prix'])} pièces**.\n{recompense}\n"
                f"Solde : **{_format_monnaie(solde_apres)} pièces**.",
                couleur=ui.SUCCES,
            ),
            ephemeral=True,
        )


class EconomieConfigView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self._actualiser_bouton()

    def _actualiser_bouton(self) -> None:
        actif = economie_active(self.guild_id)
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green
        self.toggle.emoji = ui.icone("cross" if actif else "check")

    def build_embed(self) -> discord.Embed:
        serveur = economie_data.get(str(self.guild_id), {})
        membres = serveur.get("membres", {}) if isinstance(serveur, dict) else {}
        return ui.embed(
            titre="Configuration — Économie",
            description=(
                f"**Statut :** {'Activée' if economie_active(self.guild_id) else 'Désactivée'}\n"
                f"**Portefeuilles :** {len(membres) if isinstance(membres, dict) else 0}\n\n"
                "Quand le système est désactivé, les soldes restent enregistrés. "
                "Les commandes d’économie sont simplement indisponibles."
            ),
            sous_titre="Réglages du serveur",
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild_id:
            await interaction.response.send_message(
                "Ce réglage appartient à un autre serveur.", ephemeral=True
            )
            return False
        from cogs.permissions import acces_panneau
        autorise, raison = acces_panneau(interaction, "config.economie")
        if not autorise:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Désactiver", style=discord.ButtonStyle.red)
    async def toggle(self, interaction: discord.Interaction, button: discord.ui.Button):
        configuration = economie_config.setdefault(str(self.guild_id), {})
        configuration["actif"] = not economie_active(self.guild_id)
        sauvegarder_json(ECONOMIE_CONFIG_FILE, economie_config)
        self._actualiser_bouton()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


async def config_economie(interaction: discord.Interaction) -> None:
    if interaction.guild is None:
        await interaction.response.send_message(
            "Ouvre ce réglage depuis un serveur.", ephemeral=True
        )
        return
    view = EconomieConfigView(interaction.guild.id)
    await interaction.response.send_message(
        embed=view.build_embed(), view=view, ephemeral=True
    )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(EconomieCog(bot))
