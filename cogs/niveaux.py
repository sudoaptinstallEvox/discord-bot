## By j6hf - niveaux.py
## Pas de betises avec mon bot

import io
import re
import time

import discord
from core import ui
from discord.ext import commands, tasks

from core.erreurs import gerer_erreur_permission
from core.groupes_slash import reset_group
from core.stockage import charger_json

NIVEAUX_FILE = "niveaux.json"

_data = charger_json(NIVEAUX_FILE)
niveaux_config = _data.setdefault("config", {})
niveaux_xp = _data.setdefault("xp", {})

XP_CONSEILLE = 5
XP_MAX_PAR_ACTION = 1000
DELAI_MESSAGE = 60
MAX_PALIERS = 25


def sauvegarder_niveaux():
    from core.fichiers_serveur import write_dataset

    write_dataset(NIVEAUX_FILE, {"config": niveaux_config, "xp": niveaux_xp})


def purger_serveur(guild_id) -> int:
    gid = str(guild_id)
    purges = 0
    if gid in niveaux_config:
        del niveaux_config[gid]
        purges += 1
    if gid in niveaux_xp:
        purges += len(niveaux_xp[gid])
        del niveaux_xp[gid]
    if purges:
        sauvegarder_niveaux()
    return purges


def purger_utilisateur(guild_id, user_id) -> int:
    xp_guild = niveaux_xp.get(str(guild_id))
    if isinstance(xp_guild, dict) and str(user_id) in xp_guild:
        del xp_guild[str(user_id)]
        sauvegarder_niveaux()
        return 1
    return 0


def get_conf(guild_id: int) -> dict:

    conf = niveaux_config.setdefault(str(guild_id), {})
    conf.setdefault("actif", False)
    conf.setdefault("xp_message", XP_CONSEILLE)
    conf.setdefault("xp_vocal", XP_CONSEILLE)
    conf.setdefault("logs_id", None)
    if "logs_ids" not in conf:
        conf["logs_ids"] = [conf["logs_id"]] if conf["logs_id"] else []
    logs_ids = conf.get("logs_ids")
    if not isinstance(logs_ids, list):
        logs_ids = []
    normalises = []
    for channel_id in logs_ids:
        if isinstance(channel_id, bool):
            continue
        try:
            channel_id = int(channel_id)
        except (TypeError, ValueError):
            continue
        if channel_id > 0 and channel_id not in normalises:
            normalises.append(channel_id)
    conf["logs_ids"] = normalises
    conf["logs_id"] = conf["logs_ids"][0] if conf["logs_ids"] else None
    conf.setdefault("couleur", "#B7BEC8")
    if not isinstance(conf["couleur"], str) or not re.fullmatch(
        r"#[0-9A-Fa-f]{6}", conf["couleur"]
    ):
        conf["couleur"] = "#B7BEC8"
    else:
        conf["couleur"] = conf["couleur"].upper()
    conf.setdefault("paliers", [])
    return conf


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def barre(xp: int, cible: int, taille: int = 12) -> str:
    ratio = 1 if cible <= 0 else min(xp / cible, 1)
    plein = int(ratio * taille)
    return "🟪" * plein + "⬛" * (taille - plein)


def texte_recompense(guild: discord.Guild, palier: dict) -> str:

    lignes = []

    roles = [guild.get_role(r) for r in palier.get("roles", [])]
    roles = [r for r in roles if r is not None]
    if roles:
        lignes.append("🎭 " + ", ".join(r.mention for r in roles))

    if palier.get("custom"):
        lignes.append("🎁 " + palier["custom"])

    return "\n".join(lignes) if lignes else "*Aucune récompense*"


def construire_embed_palier(member: discord.Member, conf: dict, palier: dict,
                            xp_total: int, test: bool = False) -> discord.Embed:

    guild = member.guild
    suivants = sorted(p["xp"] for p in conf["paliers"] if p["xp"] > xp_total)

    if suivants:
        prochain = suivants[0]
        progression = (
            f"{barre(xp_total, prochain)}\n"
            f"**{fmt(xp_total)}** / **{fmt(prochain)}** XP pour le prochain palier"
        )
    else:
        progression = f"{barre(1, 1)}\n**{fmt(xp_total)}** XP — dernier palier atteint."

    couleur = conf.get("couleur", "#B7BEC8")
    try:
        couleur_embed = discord.Colour(int(couleur.lstrip("#"), 16))
    except (AttributeError, TypeError, ValueError):
        couleur_embed = discord.Colour(0xB7BEC8)
    embed = ui.embed(
        title="Palier atteint",
        description=f"{member.mention}, vous venez d'atteindre le palier **{fmt(palier['xp'])} XP**.",
        color=couleur_embed
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name=ui.champ("Récompense"), value=texte_recompense(guild, palier), inline=False)
    embed.add_field(name=ui.champ("Progression"), value=progression, inline=False)
    embed.set_footer(text=f"{guild.name} • Message de test" if test else guild.name)
    return embed


async def _image_palier(member, conf, palier, xp_total):
    try:
        avatar = await member.display_avatar.read()
    except Exception:
        avatar = None
    suivants = sorted(
        p["xp"] for p in conf.get("paliers", [])
        if isinstance(p, dict) and isinstance(p.get("xp"), int) and p["xp"] > xp_total
    )
    objectif = suivants[0] if suivants else int(palier.get("xp") or xp_total or 1)
    try:
        from core.image_profil import generer_carte_niveau
        contenu = generer_carte_niveau(
            getattr(member, "display_name", None) or getattr(member, "name", "Membre"),
            getattr(getattr(member, "guild", None), "name", "Serveur") or "Serveur",
            int(xp_total),
            int(objectif),
            avatar,
        )
        return contenu.getvalue()
    except Exception:
        return None


async def palier_atteint(member: discord.Member, conf: dict, palier: dict, xp_total: int):

    guild = member.guild

    roles = [guild.get_role(r) for r in palier.get("roles", [])]
    roles = [r for r in roles if r is not None]
    roles_gerables = [r for r in roles if r.is_assignable()]
    if len(roles_gerables) != len(roles):
        print(f"⚠️ Niveaux ({guild.name}) : certains rôles du palier {palier.get('xp')} "
              f"ne sont pas assignables (hiérarchie/intégration), ils sont ignorés.")
    roles = roles_gerables
    if roles:
        try:
            await member.add_roles(*roles, reason=f"Niveaux : palier {palier['xp']} XP")
        except discord.HTTPException as e:
            print(f"⚠️ Niveaux ({guild.name}) : échec add_roles palier {palier.get('xp')} : {e}")

    salons = [
        guild.get_channel(channel_id)
        for channel_id in conf.get("logs_ids", [])
    ]
    salons = [salon for salon in salons if salon is not None]
    image = await _image_palier(member, conf, palier, xp_total)
    for salon in salons:
        embed = construire_embed_palier(member, conf, palier, xp_total)
        fichier = None
        if image:
            embed.set_image(url="attachment://niveau.png")
            fichier = discord.File(io.BytesIO(image), filename="niveau.png")
        try:
            options = {"content": member.mention, "embed": embed}
            if fichier is not None:
                options["file"] = fichier
            await salon.send(**options)
        except discord.HTTPException as exc:
            print(f"⚠️ Niveaux ({guild.name}) : annonce impossible dans "
                  f"#{salon.name} : {exc}")


async def ajouter_xp(member: discord.Member, montant: int):

    if montant <= 0:
        return

    conf = get_conf(member.guild.id)
    users = niveaux_xp.setdefault(str(member.guild.id), {})

    ancien = users.get(str(member.id), 0)
    nouveau = ancien + montant
    users[str(member.id)] = nouveau

    for palier in sorted(conf["paliers"], key=lambda p: p["xp"]):
        if ancien < palier["xp"] <= nouveau:
            await palier_atteint(member, conf, palier, nouveau)


class GainXPModal(discord.ui.Modal, title="Gain d'XP"):

    def __init__(self, main_view):
        super().__init__()
        self.main_view = main_view
        conf = get_conf(main_view.guild_id)

        self.xp_message = discord.ui.TextInput(
            label="XP gagnés par message",
            placeholder=f"Conseillé : {XP_CONSEILLE}",
            default=str(conf["xp_message"]),
            max_length=4
        )
        self.xp_vocal = discord.ui.TextInput(
            label="XP gagnés par minute en vocal",
            placeholder=f"Conseillé : {XP_CONSEILLE}",
            default=str(conf["xp_vocal"]),
            max_length=4
        )
        self.add_item(self.xp_message)
        self.add_item(self.xp_vocal)

    async def on_submit(self, interaction: discord.Interaction):

        try:
            msg = int(self.xp_message.value.strip())
            voc = int(self.xp_vocal.value.strip())
            assert 0 <= msg <= XP_MAX_PAR_ACTION and 0 <= voc <= XP_MAX_PAR_ACTION
        except Exception:
            await interaction.response.send_message(
                f"❌ Veuillez saisir deux nombres entiers entre 0 et {XP_MAX_PAR_ACTION}.",
                ephemeral=True
            )
            return

        conf = get_conf(self.main_view.guild_id)
        conf["xp_message"] = msg
        conf["xp_vocal"] = voc
        sauvegarder_niveaux()

        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )


class PalierXPModal(discord.ui.Modal, title="Nouveau palier"):

    xp = discord.ui.TextInput(
        label="XP nécessaires pour ce palier",
        placeholder="Exemple : 1000",
        max_length=9
    )

    def __init__(self, paliers_view):
        super().__init__()
        self.paliers_view = paliers_view

    async def on_submit(self, interaction: discord.Interaction):

        try:
            valeur = int(self.xp.value.strip().replace(" ", ""))
            assert valeur > 0
        except Exception:
            await interaction.response.send_message(
                "❌ Veuillez saisir un nombre entier supérieur à 0.", ephemeral=True
            )
            return

        conf = get_conf(self.paliers_view.guild_id)

        if any(p["xp"] == valeur for p in conf["paliers"]):
            await interaction.response.send_message(
                f"❌ Un palier à **{fmt(valeur)} XP** existe déjà.", ephemeral=True
            )
            return

        brouillon = PalierBrouillonView(self.paliers_view, valeur)
        await interaction.response.edit_message(embed=brouillon.build_embed(), view=brouillon)


class RecompensePerso(discord.ui.Modal, title="Récompense personnalisée"):

    texte = discord.ui.TextInput(
        label="Description de la récompense",
        style=discord.TextStyle.paragraph,
        placeholder="Exemple : 10 € de crédit boutique, accès à un salon privé…",
        required=False,
        max_length=200
    )

    def __init__(self, brouillon):
        super().__init__()
        self.brouillon = brouillon
        self.texte.default = brouillon.custom or None

    async def on_submit(self, interaction: discord.Interaction):

        self.brouillon.custom = self.texte.value.strip()
        await interaction.response.edit_message(
            embed=self.brouillon.build_embed(), view=self.brouillon
        )


class PalierRolesSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôle(s) à attribuer (optionnel)",
            min_values=0, max_values=10, row=0
        )

    async def callback(self, interaction: discord.Interaction):

        self.view.roles = [r.id for r in self.values]
        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class PalierBrouillonView(discord.ui.View):

    def __init__(self, paliers_view, xp: int):
        super().__init__(timeout=300)
        self.paliers_view = paliers_view
        self.guild_id = paliers_view.guild_id
        self.xp = xp
        self.roles = []
        self.custom = ""
        self.add_item(PalierRolesSelect())

    def build_embed(self):

        guild = self.paliers_view.guild
        reward = texte_recompense(guild, {"roles": self.roles, "custom": self.custom})

        return ui.embed(
            title=f"Nouveau palier — {fmt(self.xp)} XP",
            description=(
                "Veuillez sélectionner la récompense : **un ou plusieurs rôles**, une "
                "**récompense personnalisée**, ou les deux.\n\n"
                f"**Récompense actuelle :**\n{reward}"
            ),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Récompense personnalisée", emoji=ui.icone("trophy"), style=discord.ButtonStyle.blurple, row=1)
    async def perso(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(RecompensePerso(self))

    @discord.ui.button(label="Valider", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=2)
    async def valider(self, interaction: discord.Interaction, button):

        if not self.roles and not self.custom:
            await interaction.response.send_message(
                "❌ Veuillez sélectionner au moins un rôle ou saisir une récompense personnalisée.",
                ephemeral=True
            )
            return

        conf = get_conf(self.guild_id)
        conf["paliers"].append({"xp": self.xp, "roles": self.roles, "custom": self.custom})
        conf["paliers"].sort(key=lambda p: p["xp"])
        sauvegarder_niveaux()

        await interaction.response.edit_message(
            embed=self.paliers_view.build_embed(), view=self.paliers_view
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=2)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.paliers_view.build_embed(), view=self.paliers_view
        )


class PalierSupprimerSelect(discord.ui.Select):

    def __init__(self, paliers_view):

        conf = get_conf(paliers_view.guild_id)
        options = [
            discord.SelectOption(label=f"{fmt(p['xp'])} XP", value=str(p["xp"]))
            for p in sorted(conf["paliers"], key=lambda p: p["xp"])
        ]
        super().__init__(placeholder="Supprimer un palier…", options=options, row=1)
        self.paliers_view = paliers_view

    async def callback(self, interaction: discord.Interaction):

        valeur = int(self.values[0])
        conf = get_conf(self.paliers_view.guild_id)
        conf["paliers"] = [p for p in conf["paliers"] if p["xp"] != valeur]
        sauvegarder_niveaux()

        nouvelle = PaliersView(self.paliers_view.main_view, self.paliers_view.guild)
        await interaction.response.edit_message(embed=nouvelle.build_embed(), view=nouvelle)


class PaliersView(discord.ui.View):

    def __init__(self, main_view, guild: discord.Guild):
        super().__init__(timeout=300)
        self.main_view = main_view
        self.guild = guild
        self.guild_id = guild.id

        conf = get_conf(self.guild_id)
        if conf["paliers"]:
            self.add_item(PalierSupprimerSelect(self))
        if len(conf["paliers"]) >= MAX_PALIERS:
            for enfant in self.children:
                if not isinstance(enfant, discord.ui.Button):
                    continue
                nom_cb = getattr(getattr(enfant, "callback", None), "__name__", "")
                label = getattr(enfant, "label", "") or ""
                if nom_cb == "ajouter" or "Ajouter un palier" in label:
                    enfant.disabled = True
                    break

    def build_embed(self):

        conf = get_conf(self.guild_id)
        paliers = sorted(conf["paliers"], key=lambda p: p["xp"])

        if paliers:
            texte = "\n\n".join(
                f"**{fmt(p['xp'])} XP**\n{texte_recompense(self.guild, p)}" for p in paliers
            )
        else:
            texte = "*Aucun palier pour le moment. Veuillez utiliser « Ajouter un palier ».*"

        return ui.embed(
            title="Niveaux — Paliers",
            description=texte[:4000],
            color=ui.VIOLET
        )

    @discord.ui.button(label="Ajouter un palier", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def ajouter(self, interaction: discord.Interaction, button):
        conf = get_conf(self.guild_id)
        if len(conf["paliers"]) >= MAX_PALIERS:
            await interaction.response.send_message(
                f"❌ Limite de {MAX_PALIERS} paliers atteinte (limite Discord).",
                ephemeral=True
            )
            return
        await interaction.response.send_modal(PalierXPModal(self))

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=0)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )


class LogsSalonSelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Salons des paliers franchis",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=25,
            row=0
        )

    async def callback(self, interaction: discord.Interaction):

        conf = get_conf(self.view.main_view.guild_id)
        conf["logs_ids"] = list(dict.fromkeys(channel.id for channel in self.values))
        conf["logs_id"] = conf["logs_ids"][0] if conf["logs_ids"] else None
        sauvegarder_niveaux()

        main = self.view.main_view
        await interaction.response.edit_message(embed=main.build_embed(), view=main)


class LogsSalonView(discord.ui.View):

    def __init__(self, main_view):
        super().__init__(timeout=120)
        self.main_view = main_view
        self.add_item(LogsSalonSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )


class ResetConfirmView(discord.ui.View):

    def __init__(self, main_view):
        super().__init__(timeout=60)
        self.main_view = main_view

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction: discord.Interaction, button):

        niveaux_xp[str(self.main_view.guild_id)] = {}
        sauvegarder_niveaux()

        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )


class NiveauxMainView(discord.ui.View):

    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.guild_id = guild.id
        self.maj_bouton()

    def maj_bouton(self):
        actif = get_conf(self.guild_id)["actif"]
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.emoji = "🔴" if actif else "🟢"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green

    def build_embed(self):

        conf = get_conf(self.guild_id)
        salons = ", ".join(f"<#{channel_id}>" for channel_id in conf["logs_ids"])
        salons = salons or "*non défini*"
        classes = len(niveaux_xp.get(str(self.guild_id), {}))

        return ui.embed(
            title="Configuration — Niveaux",
            description=(
                f"**Statut :** {'Activé' if conf['actif'] else 'Désactivé'}\n"
                f"**XP par message :** {conf['xp_message']}\n"
                f"**XP par minute en vocal :** {conf['xp_vocal']}\n"
                f"**Salons des paliers :** {salons}\n"
                f"**Couleur des annonces :** {conf['couleur']}\n"
                f"**Paliers :** {len(conf['paliers'])}\n"
                f"**Membres avec de l'XP :** {classes}"
            ),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction: discord.Interaction, button):

        conf = get_conf(self.guild_id)
        conf["actif"] = not conf["actif"]
        sauvegarder_niveaux()

        self.maj_bouton()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Gain d'XP", emoji=ui.icone("star"), style=discord.ButtonStyle.blurple, row=0)
    async def gain(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(GainXPModal(self))

    @discord.ui.button(label="Paliers", emoji=ui.icone("trophy"), style=discord.ButtonStyle.blurple, row=0)
    async def paliers(self, interaction: discord.Interaction, button):
        vue = PaliersView(self, self.guild)
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)

    @discord.ui.button(label="Salon des paliers", emoji=ui.icone("file_text"), style=discord.ButtonStyle.gray, row=1)
    async def logs(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=ui.embed(
                title="Salon des paliers",
                description="Sélectionnez jusqu’à 25 salons où publier les messages de palier franchi.",
                color=ui.VIOLET
            ),
            view=LogsSalonView(self)
        )

    @discord.ui.button(label="Réinitialiser", emoji="🔄", style=discord.ButtonStyle.red, row=1)
    async def reinitialiser(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=ui.embed(
                title="Réinitialiser les niveaux",
                description=(
                    "Cela remet l'XP de **tous les membres à zéro**. "
                    "Les réglages et les paliers sont conservés. Confirmer ?"
                ),
                color=ui.ERREUR
            ),
            view=ResetConfirmView(self)
        )


    @discord.ui.button(label="Tester", emoji="🧪", style=discord.ButtonStyle.blurple, row=1)
    async def tester(self, interaction: discord.Interaction, button):

        conf = get_conf(self.guild_id)
        salons = [
            interaction.guild.get_channel(channel_id)
            for channel_id in conf["logs_ids"]
        ]
        salons = [salon for salon in salons if salon is not None]
        if not salons:
            await interaction.response.send_message(
                "❌ Veuillez d'abord sélectionner un **salon des paliers**.", ephemeral=True
            )
            return

        if conf["paliers"]:
            palier = sorted(conf["paliers"], key=lambda p: p["xp"])[0]
        else:
            palier = {"xp": 1000, "roles": [], "custom": "Récompense d'exemple"}

        image = await _image_palier(interaction.user, conf, palier, palier["xp"])

        envoyes = []
        echec = []
        for salon in salons:
            embed = construire_embed_palier(
                interaction.user, conf, palier, palier["xp"], test=True
            )
            fichier = None
            if image:
                embed.set_image(url="attachment://niveau.png")
                fichier = discord.File(io.BytesIO(image), filename="niveau.png")
            try:
                options = {"content": interaction.user.mention, "embed": embed}
                if fichier is not None:
                    options["file"] = fichier
                await salon.send(**options)
                envoyes.append(salon)
            except discord.HTTPException:
                echec.append(salon)
        if not envoyes:
            await interaction.response.send_message(
                "❌ Impossible d’envoyer le test dans les salons sélectionnés. "
                "Vérifiez les permissions du bot.",
                ephemeral=True,
            )
            return

        details = f"✅ Message de test envoyé dans {len(envoyes)} salon(s)."
        if echec:
            details += f" Échec dans {len(echec)} salon(s) faute de permissions."
        await interaction.response.send_message(
            details + " (Aucun XP ni rôle n’a été donné.)",
            ephemeral=True
        )


async def config_niveaux(interaction: discord.Interaction):

    view = NiveauxMainView(interaction.guild)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


class NiveauxCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.derniers_messages = {}

    async def cog_load(self):
        self.boucle_vocal.start()

    async def cog_unload(self):
        self.boucle_vocal.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):

        if message.author.bot or message.guild is None:
            return
        if not isinstance(message.author, discord.Member):
            return

        conf = get_conf(message.guild.id)
        if not conf["actif"] or conf["xp_message"] <= 0:
            return

        cle = (message.guild.id, message.author.id)
        maintenant = time.time()
        if maintenant - self.derniers_messages.get(cle, 0) < DELAI_MESSAGE:
            return
        self.derniers_messages[cle] = maintenant
        if len(self.derniers_messages) > 5000:
            seuil = maintenant - DELAI_MESSAGE - 60
            for k, t in list(self.derniers_messages.items()):
                if t < seuil:
                    del self.derniers_messages[k]
                if len(self.derniers_messages) <= 4000:
                    break

        await ajouter_xp(message.author, conf["xp_message"])
        try:
            sauvegarder_niveaux()
        except Exception as e:
            print(f"⚠️ Niveaux : sauvegarde impossible : {e}")

    @tasks.loop(minutes=1)
    async def boucle_vocal(self):

        modifie = False

        for guild in self.bot.guilds:

            conf = get_conf(guild.id)
            if not conf["actif"] or conf["xp_vocal"] <= 0:
                continue

            salons = list(guild.voice_channels) + list(guild.stage_channels)

            for salon in salons:

                if guild.afk_channel and salon.id == guild.afk_channel.id:
                    continue

                humains = [m for m in salon.members if not m.bot]

                if len(salon.members) < 2:
                    continue

                for membre in humains:
                    etat = membre.voice
                    if etat is None or etat.deaf or etat.self_deaf:
                        continue
                    try:
                        await ajouter_xp(membre, conf["xp_vocal"])
                        modifie = True
                    except Exception as e:
                        print(f"⚠️ Niveaux vocal : {e}")

        if modifie:
            try:
                sauvegarder_niveaux()
            except Exception as e:
                print(f"⚠️ Niveaux vocal : sauvegarde impossible : {e}")

    @boucle_vocal.before_loop
    async def avant_boucle(self):
        await self.bot.wait_until_ready()


class ResetNiveauxCommandeView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=60)

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction: discord.Interaction, button):

        niveaux_xp[str(interaction.guild_id)] = {}
        sauvegarder_niveaux()

        await interaction.response.edit_message(
            content="🔄 L'XP de tous les membres a été remis à zéro.", view=None
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(content="✕ Opération annulée.", view=None)


@reset_group.command(
    name="niveaux",
    description="Remettre à zéro l'XP de tous les membres"
)
async def reset_niveaux(interaction: discord.Interaction):

    await interaction.response.send_message(
        "⚠️ Cela remet l'XP de **tous les membres à zéro**. Confirmer ?",
        view=ResetNiveauxCommandeView(),
        ephemeral=True
    )


reset_niveaux.error(gerer_erreur_permission)


async def setup(bot):
    await bot.add_cog(NiveauxCog(bot))
