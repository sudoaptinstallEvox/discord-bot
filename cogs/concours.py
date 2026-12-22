## By j6hf - concours.py
## Pas de betises avec mon bot

import importlib
import random
import secrets
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import ui
from core.stockage import giveaways_data, sauvegarder_json, GIVEAWAYS_FILE
from cogs.evenements_communs import (
    conditions_texte_giveaway as conditions_texte,
    verifier_eligibilite_giveaway as verifier_eligibilite,
    ConfirmView,
    make_participants_view_giveaway,
)
from core.erreurs import message_erreur

ID_PREFIX = "GW-"



def get_guild_giveaways(guild_id: int) -> dict:
    return giveaways_data.setdefault(str(guild_id), {})


def sauvegarder_giveaways():
    sauvegarder_json(GIVEAWAYS_FILE, giveaways_data)


def _nid() -> str:
    return ID_PREFIX + secrets.token_hex(3).upper()



def build_giveaway_embed(gw: dict) -> discord.Embed:
    statut = gw.get("statut")
    if statut == "termine":
        gagnants = " ".join(f"<@{u}>" for u in gw.get("gagnants", [])) or "*Aucun participant*"
        embed = ui.embed(
            titre=f"Giveaway terminé — {gw.get('recompense')}",
            description=(gw.get("description") or "").strip(),
            sous_titre="Tirage effectué",
        )
        embed.add_field(name=ui.champ("Gagnants"), value=gagnants[:1024], inline=False)
        embed.add_field(
            name=ui.champ("Participants"),
            value=f"**{len(gw.get('participants', []))}**",
            inline=True,
        )
        if gw.get("fin_ts"):
            embed.add_field(
                name=ui.champ("Fin"),
                value=f"<t:{int(gw['fin_ts'])}:F>",
                inline=True,
            )
        return embed
    if statut == "annule":
        return ui.embed(
            titre=f"Giveaway annulé — {gw.get('recompense')}",
            description="Ce giveaway a été annulé.",
        )
    description = (gw.get("description") or "").strip()
    fin = f"Se termine <t:{int(gw['fin_ts'])}:R> (<t:{int(gw['fin_ts'])}:F>)"
    embed = ui.embed(
        titre=gw.get("recompense", "Giveaway"),
        description=f"{description}\n\n{fin}" if description else fin,
        sous_titre="Giveaway",
    )
    embed.add_field(
        name=ui.champ("Gagnants tirés"),
        value=f"**{gw.get('nb_gagnants', 1)}**",
        inline=True,
    )
    embed.add_field(
        name=ui.champ("Participants"),
        value=f"**{len(gw.get('participants', []))}**",
        inline=True,
    )
    embed.add_field(
        name=ui.champ("Conditions"),
        value=conditions_texte(gw),
        inline=False,
    )
    return embed


def build_giveaway_view(gw: dict | None = None) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    label = "Participer"
    if gw is not None and gw.get("statut") == "actif":
        label = f"Participer ({len(gw.get('participants', []))})"
    b_join = discord.ui.Button(
        label=label, emoji=ui.icone("trophy"), style=discord.ButtonStyle.success, custom_id="gw_join"
    )
    b_join.callback = gw_join
    b_leave = discord.ui.Button(
        label="Se retirer", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, custom_id="gw_leave"
    )
    b_leave.callback = gw_leave
    view.add_item(b_join)
    view.add_item(b_leave)
    return view


def _trouver_giveaway(guild_id: int, message_id: int):
    for gid, gw in get_guild_giveaways(guild_id).items():
        if gw.get("message_id") == message_id and gw.get("statut") == "actif":
            return gid, gw
    return None, None


async def gw_join(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Participation impossible en message privé.", ephemeral=True
        )
        return
    _, gw = _trouver_giveaway(interaction.guild_id, interaction.message.id)
    if gw is None:
        await interaction.response.send_message(
            "Ce giveaway est terminé ou n'existe plus.", ephemeral=True
        )
        return
    membre = interaction.user
    if not isinstance(membre, discord.Member):
        await interaction.response.send_message(
            "Participation impossible : membre introuvable.", ephemeral=True
        )
        return
    if membre.id in gw.get("participants", []):
        await interaction.response.send_message(
            "Vous participez déjà à ce giveaway.", ephemeral=True
        )
        return
    ok, raisons = verifier_eligibilite(interaction.guild, membre, gw)
    if not ok:
        await interaction.response.send_message(
            "Participation impossible.\n"
            "Vous ne remplissez pas les conditions :\n- " + "\n- ".join(raisons),
            ephemeral=True,
        )
        return
    gw.setdefault("participants", []).append(membre.id)
    sauvegarder_giveaways()
    await interaction.response.edit_message(
        embed=build_giveaway_embed(gw), view=build_giveaway_view(gw)
    )
    await interaction.followup.send("Participation confirmée.", ephemeral=True)


async def gw_leave(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Ouvre cette interaction depuis un serveur Discord pour continuer.", ephemeral=True
        )
        return
    _, gw = _trouver_giveaway(interaction.guild_id, interaction.message.id)
    if gw is None:
        await interaction.response.send_message(
            "Ce giveaway est terminé ou n'existe plus.", ephemeral=True
        )
        return
    if not gw.get("retrait_autorise", True):
        await interaction.response.send_message(
            "Le retrait n'est pas autorisé pour ce giveaway.", ephemeral=True
        )
        return
    if interaction.user.id not in gw.get("participants", []):
        await interaction.response.send_message(
            "Vous ne participez pas à ce giveaway.", ephemeral=True
        )
        return
    gw["participants"].remove(interaction.user.id)
    sauvegarder_giveaways()
    await interaction.response.edit_message(
        embed=build_giveaway_embed(gw), view=build_giveaway_view(gw)
    )
    await interaction.followup.send("Participation retirée.", ephemeral=True)



class InfosModal(discord.ui.Modal, title="Informations du giveaway"):

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        d = parent.brouillon
        self.recompense = discord.ui.TextInput(
            label="Récompense", default=d.get("recompense", ""), max_length=100
        )
        self.description = discord.ui.TextInput(
            label="Description", style=discord.TextStyle.paragraph,
            default=d.get("description", ""), max_length=1000, required=False,
        )
        self.duree = discord.ui.TextInput(
            label="Durée en minutes", default=str(d.get("duree_min", 60)),
            placeholder="60 = 1 h, 1440 = 24 h", max_length=6,
        )
        self.gagnants = discord.ui.TextInput(
            label="Nombre de gagnants", default=str(d.get("nb_gagnants", 1)),
            max_length=3,
        )
        self.add_item(self.recompense)
        self.add_item(self.description)
        self.add_item(self.duree)
        self.add_item(self.gagnants)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            duree = int((self.duree.value or "").strip())
            nb = int((self.gagnants.value or "").strip())
            if not (1 <= duree <= 43200 and 1 <= nb <= 50):
                raise ValueError
        except Exception:
            await interaction.response.send_message(
                "Valeurs invalides : durée 1-43200 minutes, gagnants 1-50.",
                ephemeral=True,
            )
            return
        d = self.parent.brouillon
        d["recompense"] = self.recompense.value.strip()
        d["description"] = self.description.value.strip()
        d["duree_min"] = duree
        d["nb_gagnants"] = nb
        await interaction.response.edit_message(
            embed=self.parent.build_embed(), view=self.parent
        )


class ConditionsModal(discord.ui.Modal, title="Conditions du giveaway"):

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        d = parent.brouillon
        self.xp = discord.ui.TextInput(
            label="XP minimum (0 = aucun)", default=str(d.get("xp_min", 0)),
            max_length=7, required=False,
        )
        self.palier = discord.ui.TextInput(
            label="Palier minimum (0 = aucun)", default=str(d.get("palier_min", 0)),
            max_length=3, required=False,
        )
        self.add_item(self.xp)
        self.add_item(self.palier)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            xp = int((self.xp.value or "0").strip() or 0)
            palier = int((self.palier.value or "0").strip() or 0)
            if not (0 <= xp <= 10000000 and 0 <= palier <= 25):
                raise ValueError
        except Exception:
            await interaction.response.send_message(
                "Valeurs invalides : nombres entiers positifs uniquement.",
                ephemeral=True,
            )
            return
        d = self.parent.brouillon
        if palier > 0:
            try:
                mod = importlib.import_module("cogs.niveaux")
                conf = mod.get_conf(self.parent.guild_id)
                utilisable = bool(conf.get("actif")) and bool(conf.get("paliers"))
            except Exception:
                utilisable = False
            if not utilisable:
                await interaction.response.send_message(
                    "Attention : le système de niveaux est inactif ou sans paliers. "
                    "La condition par palier ne pourra pas s'appliquer "
                    "(les membres seront refusés).",
                    ephemeral=True,
                )
                return
        d["xp_min"] = xp
        d["palier_min"] = palier
        await interaction.response.edit_message(
            embed=self.parent.build_embed(), view=self.parent
        )


class SalonGiveawaySelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Salon du giveaway",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1, row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.brouillon["salon_id"] = self.values[0].id
        await interaction.response.edit_message(
            embed=self.view.build_embed(), view=self.view
        )


class RolesGiveawaySelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôles requis (optionnel)",
            min_values=0, max_values=10, row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.brouillon["roles_requis"] = [r.id for r in self.values]
        await interaction.response.edit_message(
            embed=self.view.build_embed(), view=self.view
        )


class GiveawayCreationView(discord.ui.View):

    def __init__(self, guild_id: int, admin_view):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.admin_view = admin_view
        self.brouillon = {
            "recompense": "", "description": "", "duree_min": 60, "nb_gagnants": 1,
            "salon_id": None, "roles_requis": [], "roles_mode": "any",
            "xp_min": 0, "palier_min": 0,
            "retrait_autorise": True,
        }
        self.add_item(SalonGiveawaySelect())
        self.add_item(RolesGiveawaySelect())

    def build_embed(self):
        d = self.brouillon
        salon = f"<#{d['salon_id']}>" if d["salon_id"] else "*non défini*"
        roles = " ".join(f"<@&{r}>" for r in d["roles_requis"]) or "*aucun*"
        mode = "au moins un" if d["roles_mode"] == "any" else "tous"
        return ui.embed(
            titre="Nouveau giveaway",
            description=(
                f"Récompense : **{d['recompense'] or '*non définie*'}**\n"
                f"Durée : **{d['duree_min']}** minutes · Gagnants : **{d['nb_gagnants']}**\n"
                f"Salon : {salon}\n"
                f"Rôles requis ({mode}) : {roles}\n"
                f"XP minimum : **{d['xp_min']}** · Palier minimum : **{d['palier_min']}**\n"
                f"Retrait autorisé : **{'oui' if d['retrait_autorise'] else 'non'}**"
            ),
            sous_titre="Brouillon",
        )

    @discord.ui.button(label="Informations", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=2)
    async def infos(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(InfosModal(self))

    @discord.ui.button(label="Conditions", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=2)
    async def conditions(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(ConditionsModal(self))

    @discord.ui.button(label="Mode : au moins un", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=2)
    async def mode(self, interaction: discord.Interaction, button):
        d = self.brouillon
        d["roles_mode"] = "all" if d["roles_mode"] == "any" else "any"
        button.label = (
            "Mode : tous" if d["roles_mode"] == "all" else "Mode : au moins un"
        )
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Retrait : oui", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=2)
    async def retrait(self, interaction: discord.Interaction, button):
        d = self.brouillon
        d["retrait_autorise"] = not d["retrait_autorise"]
        button.label = f"Retrait : {'oui' if d['retrait_autorise'] else 'non'}"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Publier", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=3)
    async def publier(self, interaction: discord.Interaction, button):
        d = self.brouillon
        if not d["recompense"] or not d["salon_id"]:
            await interaction.response.send_message(
                "Veuillez renseigner au moins la récompense et le salon.",
                ephemeral=True,
            )
            return
        salon = interaction.guild.get_channel(d["salon_id"])
        if salon is None:
            await interaction.response.send_message(
                "Impossible de trouver le salon.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        gw = {
            "id": _nid(),
            "recompense": d["recompense"][:100],
            "description": d["description"][:1000],
            "fin_ts": time.time() + d["duree_min"] * 60,
            "nb_gagnants": d["nb_gagnants"],
            "salon_id": salon.id,
            "message_id": None,
            "roles_requis": list(d["roles_requis"]),
            "roles_mode": d["roles_mode"],
            "xp_min": d["xp_min"],
            "palier_min": d["palier_min"],
            "retrait_autorise": d["retrait_autorise"],
            "statut": "actif",
            "participants": [],
            "gagnants": [],
        }
        try:
            message = await salon.send(
                embed=build_giveaway_embed(gw),
                view=build_giveaway_view(gw),
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                f"Impossible de publier le giveaway.\nErreur : `{message_erreur(e)}`", ephemeral=True
            )
            return
        gw["message_id"] = message.id
        get_guild_giveaways(self.guild_id)[gw["id"]] = gw
        sauvegarder_giveaways()
        await interaction.followup.send(
            f"Giveaway publié dans {salon.mention}.", ephemeral=True
        )
        self.stop()

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=3)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            content="Création annulée.",
            embed=self.admin_view.build_embed(),
            view=self.admin_view,
        )


class GiveawayManageSelect(discord.ui.Select):

    def __init__(self, admin_view):
        self.admin_view = admin_view
        gws = get_guild_giveaways(admin_view.guild_id)
        actifs = [(gid, gw) for gid, gw in gws.items() if gw.get("statut") == "actif"]
        termines = [(gid, gw) for gid, gw in gws.items() if gw.get("statut") == "termine"]
        options = [
            discord.SelectOption(
                label=f"{gw.get('recompense', gid)[:90]}",
                value=gid,
                description=f"{len(gw.get('participants', []))} participant(s)",
            )
            for gid, gw in (actifs + termines)[:25]
        ] or [discord.SelectOption(label="Aucun giveaway", value="none")]
        super().__init__(
            placeholder="Sélectionner un giveaway à gérer…",
            options=options, min_values=1, max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none":
            await interaction.response.send_message(
                "Aucun giveaway à gérer.", ephemeral=True
            )
            return
        vue = GiveawayManageView(self.admin_view, self.values[0])
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)


class GiveawayManageView(discord.ui.View):

    def __init__(self, admin_view, gw_id: str):
        super().__init__(timeout=300)
        self.admin_view = admin_view
        self.guild_id = admin_view.guild_id
        self.gw_id = gw_id

    def _gw(self):
        return get_guild_giveaways(self.guild_id).get(self.gw_id)

    def build_embed(self):
        gw = self._gw()
        if gw is None:
            return ui.embed(titre="Giveaway introuvable")
        gagnants = " ".join(f"<@{u}>" for u in gw.get("gagnants", [])) or "*aucun*"
        return ui.embed(
            titre=f"Gestion — {gw.get('recompense')}",
            description=(
                f"Statut : **{gw.get('statut')}**\n"
                f"Fin : <t:{int(gw.get('fin_ts', 0))}:R>\n"
                f"Participants : **{len(gw.get('participants', []))}**\n"
                f"Gagnants : {gagnants}\n"
                f"Conditions :\n{conditions_texte(gw)}"
            ),
            sous_titre="Gestion",
        )

    @discord.ui.button(label="Participants", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=0)
    async def participants(self, interaction: discord.Interaction, button):
        vue = make_participants_view_giveaway(self.guild_id, self.gw_id)
        await interaction.response.send_message(
            embed=vue.build_embed(), view=vue, ephemeral=True
        )

    @discord.ui.button(label="Terminer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def terminer(self, interaction: discord.Interaction, button):
        gw = self._gw()
        if gw is None or gw.get("statut") != "actif":
            await interaction.response.send_message(
                "Ce giveaway n'est plus actif.", ephemeral=True
            )
            return

        async def _oui(i):
            await terminer_giveaway(i.client.get_guild(self.guild_id), self.gw_id)
            await i.response.edit_message(
                content="Giveaway terminé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(titre="Terminer le giveaway", description="Effectuer le tirage maintenant ?"),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Reroll", emoji=ui.icone("trophy"), style=discord.ButtonStyle.blurple, row=0)
    async def reroll(self, interaction: discord.Interaction, button):
        gw = self._gw()
        if gw is None or gw.get("statut") != "termine":
            await interaction.response.send_message(
                "Le reroll n'est possible que sur un giveaway terminé.", ephemeral=True
            )
            return

        async def _oui(i):
            ok = await reroll_giveaway(i.client.get_guild(self.guild_id), self.gw_id)
            await i.response.edit_message(
                content="Nouveau tirage effectué." if ok else "Plus assez de participants pour un reroll.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(
                titre="Reroll",
                description="Tirer de nouveaux gagnants (anciens exclus) ?",
            ),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def annuler_gw(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await annuler_giveaway(i.client.get_guild(self.guild_id), self.gw_id)
            await i.response.edit_message(
                content="Giveaway annulé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(titre="Annuler le giveaway", description="Confirmer l'annulation ?"),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Supprimer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def supprimer(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await supprimer_giveaway(i.client.get_guild(self.guild_id), self.gw_id)
            await i.response.edit_message(
                content="Giveaway supprimé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )

        await interaction.response.edit_message(
            embed=ui.embed(
                titre="Supprimer le giveaway",
                description="Supprimer définitivement (message et données) ?",
            ),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.admin_view.build_embed(), view=self.admin_view
        )


class GiveawayAdminView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    def build_embed(self):
        gws = get_guild_giveaways(self.guild_id)
        actifs = [gw for gw in gws.values() if gw.get("statut") == "actif"]
        if actifs:
            lignes = "\n".join(
                f"{ui.FLECHE} **{gw.get('recompense')}** — fin <t:{int(gw.get('fin_ts', 0))}:R> "
                f"({len(gw.get('participants', []))} participants)"
                for gw in sorted(actifs, key=lambda g: g.get("fin_ts", 0))[:10]
            )
        else:
            lignes = "*Aucun giveaway actif.*"
        return ui.embed(
            titre="Configuration — Giveaways",
            description=f"**Giveaways actifs : {len(actifs)}**\n\n{lignes}",
            sous_titre="Panneau d'administration",
        )

    @discord.ui.button(label="Créer un giveaway", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def creer(self, interaction: discord.Interaction, button):
        vue = GiveawayCreationView(self.guild_id, self)
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)

    @discord.ui.button(label="Gérer", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=0)
    async def gerer(self, interaction: discord.Interaction, button):
        vue = discord.ui.View(timeout=180)
        vue.add_item(GiveawayManageSelect(self))
        retour = discord.ui.Button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray)

        async def _retour_cb(i: discord.Interaction):
            await i.response.edit_message(embed=self.build_embed(), view=self)

        retour.callback = _retour_cb
        vue.add_item(retour)
        await interaction.response.edit_message(embed=self.build_embed(), view=vue)


async def config_giveaway(interaction: discord.Interaction):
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
    vue = GiveawayAdminView(interaction.guild_id)
    await interaction.response.send_message(embed=vue.build_embed(), view=vue, ephemeral=True)



def _eligibles_tirage(guild, gw: dict) -> list:
    presents = []
    for uid in gw.get("participants", []):
        try:
            if guild.get_member(uid) is not None:
                presents.append(uid)
        except Exception:
            continue
    return presents


async def terminer_giveaway(guild, gw_id: str) -> bool:
    if guild is None:
        return False
    gw = get_guild_giveaways(guild.id).get(gw_id)
    if gw is None or gw.get("statut") != "actif":
        return False
    eligibles = _eligibles_tirage(guild, gw)
    nb = min(max(1, int(gw.get("nb_gagnants", 1))), len(eligibles)) if eligibles else 0
    gw["gagnants"] = random.SystemRandom().sample(eligibles, nb) if nb else []
    gw["statut"] = "termine"
    gw["termine_ts"] = time.time()
    sauvegarder_giveaways()
    salon = guild.get_channel(gw.get("salon_id")) if gw.get("salon_id") else None
    embed_final = build_giveaway_embed(gw)
    if salon is not None and gw.get("message_id"):
        try:
            message = await salon.fetch_message(gw["message_id"])
            await message.edit(embed=embed_final, view=None)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass
    if salon is not None:
        gagnants = " ".join(f"<@{u}>" for u in gw["gagnants"])
        try:
            await salon.send(
                content=gagnants or None,
                embed=ui.embed(
                    titre=f"Giveaway terminé — {gw.get('recompense')}",
                    description=(
                        f"**Gagnants :** {gagnants or '*Aucun participant*'}\n"
                        f"**Participants :** {len(gw.get('participants', []))}"
                    ),
                    sous_titre="Tirage effectué",
                ),
                allowed_mentions=discord.AllowedMentions(
                    users=True, roles=False, everyone=False
                ),
            )
        except (discord.Forbidden, discord.HTTPException):
            pass
    return True


async def reroll_giveaway(guild, gw_id: str) -> bool:
    if guild is None:
        return False
    gw = get_guild_giveaways(guild.id).get(gw_id)
    if gw is None or gw.get("statut") != "termine":
        return False
    anciens = set(gw.get("gagnants", []))
    candidats = [u for u in _eligibles_tirage(guild, gw) if u not in anciens]
    nb = max(1, int(gw.get("nb_gagnants", 1)))
    if not candidats:
        return False
    gw["gagnants"] = random.SystemRandom().sample(candidats, min(nb, len(candidats)))
    sauvegarder_giveaways()
    salon = guild.get_channel(gw.get("salon_id")) if gw.get("salon_id") else None
    if salon is not None:
        if gw.get("message_id"):
            try:
                message = await salon.fetch_message(gw["message_id"])
                await message.edit(embed=build_giveaway_embed(gw), view=None)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
        try:
            await salon.send(
                embed=ui.embed(
                    titre=f"Nouveau tirage — {gw.get('recompense')}",
                    description="Nouveaux gagnants : "
                    + " ".join(f"<@{u}>" for u in gw["gagnants"]),
                )
            )
        except (discord.Forbidden, discord.HTTPException):
            pass
    return True


async def annuler_giveaway(guild, gw_id: str):
    if guild is None:
        return
    gw = get_guild_giveaways(guild.id).get(gw_id)
    if gw is None:
        return
    gw["statut"] = "annule"
    sauvegarder_giveaways()
    salon = guild.get_channel(gw.get("salon_id")) if gw.get("salon_id") else None
    if salon is not None and gw.get("message_id"):
        try:
            message = await salon.fetch_message(gw["message_id"])
            await message.edit(embed=build_giveaway_embed(gw), view=None)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass


async def supprimer_giveaway(guild, gw_id: str):
    if guild is None:
        return
    gws = get_guild_giveaways(guild.id)
    gw = gws.pop(gw_id, None)
    sauvegarder_giveaways()
    if gw is None:
        return
    salon = guild.get_channel(gw.get("salon_id")) if gw.get("salon_id") else None
    if salon is not None and gw.get("message_id"):
        try:
            message = await salon.fetch_message(gw["message_id"])
            await message.delete()
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass



class GiveawayCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="giveaway", description="Créer et gérer les giveaways du serveur")
    @app_commands.guild_only()
    async def giveaway(self, interaction: discord.Interaction):
        await config_giveaway(interaction)

    async def cog_load(self):
        self.bot.add_view(build_giveaway_view())
        self.surveillance.start()

    def cog_unload(self):
        self.surveillance.cancel()

    @tasks.loop(seconds=5)
    async def surveillance(self):
        for guild in self.bot.guilds:
            try:
                for gid, gw in list(get_guild_giveaways(guild.id).items()):
                    if gw.get("statut") == "actif" and gw.get("fin_ts", 0) <= time.time():
                        await terminer_giveaway(guild, gid)
            except Exception as e:
                print(f"⚠️ Giveaways ({guild.name}) : {e}")

    @surveillance.before_loop
    async def avant_surveillance(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(GiveawayCog(bot))
