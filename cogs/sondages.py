## By j6hf - sondages.py
## Pas de betises avec mon bot

import secrets
import time

import discord
from discord.ext import commands, tasks

from core import ui
from core.stockage import sondages_data, sauvegarder_json, SONDAGES_FILE
from cogs.evenements_communs import ConfirmView
from core.erreurs import message_erreur

ID_PREFIX = "SD-"
OPTIONS_MIN, OPTIONS_MAX = 2, 10


def get_guild_polls(guild_id: int) -> dict:
    return sondages_data.setdefault(str(guild_id), {})


def sauvegarder_polls():
    sauvegarder_json(SONDAGES_FILE, sondages_data)


def _nid() -> str:
    return ID_PREFIX + secrets.token_hex(3).upper()


def _comptes(poll: dict) -> list:
    comptes = [0] * len(poll.get("options", []))
    for choix in poll.get("votes", {}).values():
        for idx in choix:
            if isinstance(idx, int) and 0 <= idx < len(comptes):
                comptes[idx] += 1
    return comptes


def _total_votants(poll: dict) -> int:
    return len(poll.get("votes", {}))


def build_poll_embed(poll: dict, revele: bool = True) -> discord.Embed:
    termine = poll.get("statut") != "actif"
    titre = poll.get("question", "Sondage") + (" (terminé)" if termine else "")
    embed = ui.embed(
        titre=titre,
        description=poll.get("description") or "",
        sous_titre="Sondage",
    )
    if not revele:
        embed.add_field(
            name=ui.champ("Vote"),
            value="Sélectionnez une réponse dans le menu ci-dessous.\n"
                  "Les résultats seront visibles à la fin du sondage.",
            inline=False,
        )
    else:
        comptes = _comptes(poll)
        maxi = max(comptes) if comptes else 0
        total = _total_votants(poll)
        lignes = []
        for i, option in enumerate(poll.get("options", [])):
            n = comptes[i] if i < len(comptes) else 0
            pct = round(n / total * 100) if total else 0
            lignes.append(
                f"**{option}**\n{ui.barre(n, maxi)} **{pct}%** ({n} vote(s))"
            )
        embed.add_field(
            name=ui.champ("Résultats"),
            value="\n\n".join(lignes) if lignes else "*Aucune réponse.*",
            inline=False,
        )
        embed.add_field(
            name=ui.champ("Votes"),
            value=f"**{total}** participant(s)"
            + ("" if poll.get("multi") else " · vote unique")
            + (" · anonyme" if poll.get("anonyme") else ""),
            inline=False,
        )
    if not termine and poll.get("fin_ts"):
        embed.add_field(
            name=ui.champ("Clôture"),
            value=f"<t:{int(poll['fin_ts'])}:R>",
            inline=True,
        )
    image = poll.get("image_url")
    if image:
        embed.set_image(url=image)
    return embed


def _doit_reveler(poll: dict) -> bool:
    return poll.get("statut") != "actif" or poll.get("visibilite", "live") == "live"


def build_poll_view(poll: dict | None = None) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    if poll is None:
        select = discord.ui.Select(
            custom_id="poll_vote",
            placeholder="Choisir…",
            options=[discord.SelectOption(label="…", value="0")],
        )
        select.callback = poll_vote
    else:
        options = [
            discord.SelectOption(label=opt[:100], value=str(i))
            for i, opt in enumerate(poll.get("options", []))
        ]
        select = discord.ui.Select(
            custom_id="poll_vote",
            placeholder="Choisir une réponse…" if not poll.get("multi")
            else "Choisir une ou plusieurs réponses…",
            options=options,
            min_values=1,
            max_values=len(options) if poll.get("multi") else 1,
        )
        select.callback = poll_vote
    bouton = discord.ui.Button(
        label="Résultats", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, custom_id="poll_results"
    )
    bouton.callback = poll_results
    view.add_item(select)
    view.add_item(bouton)
    return view


def _trouver_poll(guild_id: int, message_id: int):
    for pid, poll in get_guild_polls(guild_id).items():
        if poll.get("message_id") == message_id and poll.get("statut") == "actif":
            return pid, poll
    return None, None


async def poll_vote(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Vote impossible en message privé.", ephemeral=True
        )
        return
    pid, poll = _trouver_poll(interaction.guild_id, interaction.message.id)
    if poll is None:
        await interaction.response.send_message(
            "Ce sondage est terminé ou n'existe plus.", ephemeral=True
        )
        return
    try:
        choix = sorted({int(v) for v in interaction.data.get("values", [])})
    except (AttributeError, ValueError, TypeError):
        choix = []
    if not choix or any(i < 0 or i >= len(poll.get("options", [])) for i in choix):
        await interaction.response.send_message("Sélection invalide.", ephemeral=True)
        return
    if not poll.get("multi"):
        choix = choix[:1]
    poll.setdefault("votes", {})[str(interaction.user.id)] = choix
    sauvegarder_polls()
    if _doit_reveler(poll):
        await interaction.response.edit_message(
            embed=build_poll_embed(poll, revele=True), view=build_poll_view(poll)
        )
        await interaction.followup.send("Vote enregistré.", ephemeral=True)
    else:
        await interaction.response.send_message("Vote enregistré.", ephemeral=True)


async def poll_results(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Ouvre cette interaction depuis un serveur Discord pour continuer.", ephemeral=True
        )
        return
    pid, poll = _trouver_poll(interaction.guild_id, interaction.message.id)
    if poll is None:
        for cand in get_guild_polls(interaction.guild_id).values():
            if cand.get("message_id") == interaction.message.id:
                poll = cand
                break
        if poll is None:
            await interaction.response.send_message(
                "Sondage introuvable.", ephemeral=True
            )
            return
    if not _doit_reveler(poll) and not (
        isinstance(interaction.user, discord.Member)
        and interaction.user.guild_permissions.administrator
    ):
        await interaction.response.send_message(
            "Les résultats seront visibles à la fin du sondage.", ephemeral=True
        )
        return
    await interaction.response.send_message(
        embed=build_poll_embed(poll, revele=True), ephemeral=True
    )


class QuestionModal(discord.ui.Modal, title="Question du sondage"):

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        d = parent.brouillon
        self.question = discord.ui.TextInput(
            label="Question", default=d.get("question", ""), max_length=200
        )
        self.description = discord.ui.TextInput(
            label="Description (optionnel)", style=discord.TextStyle.paragraph,
            default=d.get("description", ""), max_length=1000, required=False,
        )
        self.options = discord.ui.TextInput(
            label="Réponses (une par ligne, 2 à 10)",
            style=discord.TextStyle.paragraph,
            default="\n".join(d.get("options", [])),
            placeholder="Tickets\nGiveaways\nÉconomie",
            max_length=1000,
        )
        self.duree = discord.ui.TextInput(
            label="Durée en minutes (max 10080)",
            default=str(d.get("duree_min", 60)),
            placeholder="10, 60, 1440, 10080…", max_length=5,
        )
        self.image = discord.ui.TextInput(
            label="URL de l'image (optionnel)", default=d.get("image_url", ""),
            max_length=500, required=False,
        )
        self.add_item(self.question)
        self.add_item(self.description)
        self.add_item(self.options)
        self.add_item(self.duree)
        self.add_item(self.image)

    async def on_submit(self, interaction: discord.Interaction):
        question = self.question.value.strip()
        options = [ligne.strip()[:80] for ligne in self.options.value.splitlines()]
        options = [o for o in options if o]
        try:
            duree = int((self.duree.value or "").strip())
            if not (1 <= duree <= 10080):
                raise ValueError
        except Exception:
            duree = None
        image = (self.image.value or "").strip()
        if not question:
            await interaction.response.send_message(
                "Veuillez renseigner au moins la question.", ephemeral=True
            )
            return
        if not (OPTIONS_MIN <= len(options) <= OPTIONS_MAX):
            await interaction.response.send_message(
                f"Veuillez saisir entre {OPTIONS_MIN} et {OPTIONS_MAX} réponses.",
                ephemeral=True,
            )
            return
        if duree is None:
            await interaction.response.send_message(
                "Durée invalide : 1 à 10080 minutes (7 jours).", ephemeral=True
            )
            return
        if image and not (image.startswith("http://") or image.startswith("https://")):
            await interaction.response.send_message(
                "URL d'image invalide (doit commencer par http).", ephemeral=True
            )
            return
        d = self.parent.brouillon
        d["question"] = question
        d["description"] = self.description.value.strip()
        d["options"] = options
        d["duree_min"] = duree
        d["image_url"] = image
        await interaction.response.edit_message(
            embed=self.parent.build_embed(), view=self.parent
        )


class SalonPollSelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Salon du sondage",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1, row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.brouillon["salon_id"] = self.values[0].id
        await interaction.response.edit_message(
            embed=self.view.build_embed(), view=self.view
        )


class PollCreationView(discord.ui.View):

    def __init__(self, guild_id: int, admin_view):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.admin_view = admin_view
        self.brouillon = {
            "question": "", "description": "", "options": [],
            "duree_min": 60, "image_url": "", "salon_id": None,
            "multi": False, "visibilite": "live", "anonyme": False,
        }
        self.add_item(SalonPollSelect())

    def build_embed(self):
        d = self.brouillon
        salon = f"<#{d['salon_id']}>" if d["salon_id"] else "*non défini*"
        options = "\n".join(f"{ui.FLECHE} {o}" for o in d["options"]) or "*aucune*"
        return ui.embed(
            titre="Nouveau sondage",
            description=(
                f"Question : **{d['question'] or '*non définie*'}**\n"
                f"Salon : {salon} · Durée : **{d['duree_min']}** minutes\n"
                f"Vote multiple : **{'oui' if d['multi'] else 'non'}**\n"
                f"Résultats : **{'en direct' if d['visibilite'] == 'live' else 'à la fin'}**\n"
                f"Anonyme : **{'oui' if d['anonyme'] else 'non'}**\n"
                f"Image : **{'définie' if d['image_url'] else 'aucune'}**\n\n"
                f"Réponses :\n{options}"
            ),
            sous_titre="Brouillon",
        )

    @discord.ui.button(label="Question & réponses", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=1)
    async def question(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(QuestionModal(self))

    @discord.ui.button(label="Vote multiple : non", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=1)
    async def multi(self, interaction: discord.Interaction, button):
        self.brouillon["multi"] = not self.brouillon["multi"]
        button.label = f"Vote multiple : {'oui' if self.brouillon['multi'] else 'non'}"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Résultats : direct", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=1)
    async def visibilite(self, interaction: discord.Interaction, button):
        d = self.brouillon
        d["visibilite"] = "fin" if d["visibilite"] == "live" else "live"
        button.label = (
            "Résultats : fin" if d["visibilite"] == "fin" else "Résultats : direct"
        )
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Anonyme : non", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=2)
    async def anonyme(self, interaction: discord.Interaction, button):
        self.brouillon["anonyme"] = not self.brouillon["anonyme"]
        button.label = f"Anonyme : {'oui' if self.brouillon['anonyme'] else 'non'}"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Publier", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=2)
    async def publier(self, interaction: discord.Interaction, button):
        d = self.brouillon
        if not d["question"] or not (OPTIONS_MIN <= len(d["options"]) <= OPTIONS_MAX):
            await interaction.response.send_message(
                "Veuillez renseigner la question et 2 à 10 réponses.", ephemeral=True
            )
            return
        if not d["salon_id"]:
            await interaction.response.send_message(
                "Veuillez sélectionner un salon.", ephemeral=True
            )
            return
        salon = interaction.guild.get_channel(d["salon_id"])
        if salon is None:
            await interaction.response.send_message(
                "Impossible de trouver le salon.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        poll = {
            "id": _nid(),
            "question": d["question"][:200],
            "description": d["description"][:1000],
            "options": list(d["options"]),
            "salon_id": salon.id,
            "message_id": None,
            "image_url": d["image_url"],
            "fin_ts": time.time() + d["duree_min"] * 60,
            "multi": d["multi"],
            "visibilite": d["visibilite"],
            "anonyme": d["anonyme"],
            "statut": "actif",
            "votes": {},
        }
        try:
            message = await salon.send(
                embed=build_poll_embed(poll, revele=_doit_reveler(poll)),
                view=build_poll_view(poll),
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                f"Impossible de publier le sondage.\nErreur : `{message_erreur(e)}`", ephemeral=True
            )
            return
        poll["message_id"] = message.id
        get_guild_polls(self.guild_id)[poll["id"]] = poll
        sauvegarder_polls()
        await interaction.followup.send(
            f"Sondage publié dans {salon.mention}.", ephemeral=True
        )
        self.stop()

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=2)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            content="Création annulée.",
            embed=self.admin_view.build_embed(),
            view=self.admin_view,
        )


class PollManageSelect(discord.ui.Select):

    def __init__(self, admin_view):
        self.admin_view = admin_view
        polls = get_guild_polls(admin_view.guild_id)
        actifs = [(pid, p) for pid, p in polls.items() if p.get("statut") == "actif"]
        options = [
            discord.SelectOption(
                label=p.get("question", pid)[:100],
                value=pid,
                description=f"{len(p.get('votes', {}))} vote(s)",
            )
            for pid, p in sorted(actifs, key=lambda kv: kv[1].get("fin_ts", 0))[:25]
        ] or [discord.SelectOption(label="Aucun sondage actif", value="none")]
        super().__init__(
            placeholder="Sélectionner un sondage à gérer…",
            options=options, min_values=1, max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none":
            await interaction.response.send_message(
                "Aucun sondage actif.", ephemeral=True
            )
            return
        vue = PollManageView(self.admin_view, self.values[0])
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)


class PollManageView(discord.ui.View):

    def __init__(self, admin_view, poll_id: str):
        super().__init__(timeout=300)
        self.admin_view = admin_view
        self.guild_id = admin_view.guild_id
        self.poll_id = poll_id

    def _poll(self):
        return get_guild_polls(self.guild_id).get(self.poll_id)

    def build_embed(self):
        poll = self._poll()
        if poll is None:
            return ui.embed(titre="Sondage introuvable")
        return ui.embed(
            titre=f"Gestion — {poll.get('question')}",
            description=(
                f"Statut : **{poll.get('statut')}**\n"
                f"Clôture : <t:{int(poll.get('fin_ts', 0))}:R>\n"
                f"Votes : **{len(poll.get('votes', {}))}**"
            ),
            sous_titre="Gestion",
        )

    @discord.ui.button(label="Résultats détaillés", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def resultats(self, interaction: discord.Interaction, button):
        poll = self._poll()
        if poll is None:
            return
        embed = build_poll_embed(poll, revele=True)
        if not poll.get("anonyme"):
            detail = []
            for i, option in enumerate(poll.get("options", [])):
                votants = [
                    f"<@{uid}>" for uid, choix in poll.get("votes", {}).items()
                    if i in choix
                ][:10]
                if votants:
                    detail.append(f"**{option}** : {' '.join(votants)}")
            if detail:
                embed.add_field(
                    name=ui.champ("Votants"),
                    value="\n".join(detail)[:1000],
                    inline=False,
                )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Fermer", emoji=ui.icone("cross"), style=discord.ButtonStyle.green, row=0)
    async def fermer(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await fermer_poll(i.client.get_guild(self.guild_id), self.poll_id)
            await i.response.edit_message(
                content="Sondage fermé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )

        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(titre="Fermer le sondage", description="Afficher les résultats finaux ?"),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Supprimer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def supprimer(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await supprimer_poll(i.client.get_guild(self.guild_id), self.poll_id)
            await i.response.edit_message(
                content="Sondage supprimé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(
                titre="Supprimer le sondage",
                description="Supprimer définitivement (message et votes) ?",
            ),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.admin_view.build_embed(), view=self.admin_view
        )


class PollAdminView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    def build_embed(self):
        polls = get_guild_polls(self.guild_id)
        actifs = [p for p in polls.values() if p.get("statut") == "actif"]
        if actifs:
            lignes = "\n".join(
                f"{ui.FLECHE} **{p.get('question')}** — clôture <t:{int(p.get('fin_ts', 0))}:R> "
                f"({len(p.get('votes', {}))} votes)"
                for p in sorted(actifs, key=lambda p: p.get("fin_ts", 0))[:10]
            )
        else:
            lignes = "*Aucun sondage actif.*"
        return ui.embed(
            titre="Configuration — Sondages",
            description=f"**Sondages actifs : {len(actifs)}**\n\n{lignes}",
            sous_titre="Panneau d'administration",
        )

    @discord.ui.button(label="Créer un sondage", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def creer(self, interaction: discord.Interaction, button):
        vue = PollCreationView(self.guild_id, self)
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)

    @discord.ui.button(label="Gérer", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=0)
    async def gerer(self, interaction: discord.Interaction, button):
        vue = discord.ui.View(timeout=180)
        vue.add_item(PollManageSelect(self))
        retour = discord.ui.Button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray)

        async def _retour_cb(i: discord.Interaction):
            await i.response.edit_message(embed=self.build_embed(), view=self)

        retour.callback = _retour_cb
        vue.add_item(retour)
        await interaction.response.edit_message(embed=self.build_embed(), view=vue)


async def config_poll(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            "Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True
        )
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            "Tu n’as pas les droits nécessaires pour utiliser cette commande.",
            ephemeral=True,
        )
        return
    vue = PollAdminView(interaction.guild_id)
    await interaction.response.send_message(embed=vue.build_embed(), view=vue, ephemeral=True)


async def fermer_poll(guild, poll_id: str):
    if guild is None:
        return
    poll = get_guild_polls(guild.id).get(poll_id)
    if poll is None or poll.get("statut") != "actif":
        return
    poll["statut"] = "termine"
    sauvegarder_polls()
    salon = guild.get_channel(poll.get("salon_id")) if poll.get("salon_id") else None
    if salon is not None and poll.get("message_id"):
        try:
            message = await salon.fetch_message(poll["message_id"])
            await message.edit(embed=build_poll_embed(poll, revele=True), view=None)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass


async def supprimer_poll(guild, poll_id: str):
    if guild is None:
        return
    polls = get_guild_polls(guild.id)
    poll = polls.pop(poll_id, None)
    sauvegarder_polls()
    if poll is None:
        return
    salon = guild.get_channel(poll.get("salon_id")) if poll.get("salon_id") else None
    if salon is not None and poll.get("message_id"):
        try:
            message = await salon.fetch_message(poll["message_id"])
            await message.delete()
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass


class PollCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(build_poll_view())
        self.surveillance.start()

    def cog_unload(self):
        self.surveillance.cancel()

    @tasks.loop(minutes=1)
    async def surveillance(self):
        for guild in self.bot.guilds:
            try:
                for pid, poll in get_guild_polls(guild.id).items():
                    if poll.get("statut") == "actif" and poll.get("fin_ts", 0) <= time.time():
                        await fermer_poll(guild, pid)
            except Exception as e:
                print(f"⚠️ Sondages ({guild.name}) : {e}")

    @surveillance.before_loop
    async def avant_surveillance(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(PollCog(bot))
