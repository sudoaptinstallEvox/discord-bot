## By j6hf - evenements.py
## Pas de betises avec mon bot

import importlib
import secrets
import time
import traceback
from datetime import datetime

import discord
from discord.ext import commands, tasks

from core import ui
from core.stockage import evenements_data, sauvegarder_json, EVENEMENTS_FILE
from cogs.evenements_communs import (
    conditions_texte_events as conditions_texte,
    verifier_eligibilite_events as verifier_eligibilite,
    ConfirmView,
    make_participants_view_events,
)
from core.erreurs import message_erreur

try:
    from zoneinfo import ZoneInfo
    _PARIS = ZoneInfo("Europe/Paris")
except Exception:
    _PARIS = None

RAPPELS_DEFAUT = [1440, 60, 15]
ID_PREFIX = "EV-"


def get_guild_events(guild_id: int) -> dict:
    return evenements_data.setdefault(str(guild_id), {})


def sauvegarder_events():
    sauvegarder_json(EVENEMENTS_FILE, evenements_data)


def _nid() -> str:
    return ID_PREFIX + secrets.token_hex(3).upper()


def parse_datetime(date_txt: str, heure_txt: str):
    try:
        naive = datetime.strptime(
            f"{date_txt.strip()} {heure_txt.strip()}", "%d/%m/%Y %H:%M"
        )
    except (ValueError, AttributeError):
        return None
    try:
        if _PARIS is not None:
            return naive.replace(tzinfo=_PARIS).timestamp()
        return naive.timestamp()
    except Exception:
        return None


def _compteur_texte(ev: dict) -> str:
    n = len(ev.get("participants", []))
    maxi = ev.get("max_participants", 0)
    return f"{n}/{maxi}" if maxi > 0 else str(n)


def build_event_embed(ev: dict, guild: discord.Guild) -> discord.Embed:
    statut = ev.get("statut", "actif")
    titre = ev.get("nom", "Événement") + (" (terminé)" if statut != "actif" else "")

    embed = ui.embed(
        titre=titre,
        description=ev.get("description") or "*Aucune description.*",
        sous_titre="Événement",
    )
    embed.add_field(
        name=ui.champ("Date"),
        value=f"<t:{int(ev['debut_ts'])}:F> (<t:{int(ev['debut_ts'])}:R>)",
        inline=False,
    )
    if ev.get("duree_min", 0) > 0:
        embed.add_field(
            name=ui.champ("Durée"),
            value=f"**{ev['duree_min']}** minutes",
            inline=True,
        )
    embed.add_field(
        name=ui.champ("Participants"),
        value=f"**{_compteur_texte(ev)}**",
        inline=True,
    )
    embed.add_field(
        name=ui.champ("Conditions"),
        value=conditions_texte(ev),
        inline=False,
    )
    orga = ev.get("organisateur_id")
    if orga:
        embed.add_field(name=ui.champ("Organisateur"), value=f"<@{orga}>", inline=True)
    image = ev.get("image_url")
    if image:
        embed.set_image(url=image)
    return embed


def build_event_view(ev: dict | None = None) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    label = "Participer"
    if ev is not None:
        label = f"Participer ({_compteur_texte(ev)})"

    b_join = discord.ui.Button(
        label=label, emoji=ui.icone("check"), style=discord.ButtonStyle.success, custom_id="event_join"
    )
    b_join.callback = event_join
    b_leave = discord.ui.Button(
        label="Se désinscrire", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, custom_id="event_leave"
    )
    b_leave.callback = event_leave
    b_list = discord.ui.Button(
        label="Participants", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, custom_id="event_list"
    )
    b_list.callback = event_list
    view.add_item(b_join)
    view.add_item(b_leave)
    view.add_item(b_list)
    return view


def _trouver_event(guild_id: int, message_id: int):
    for eid, ev in get_guild_events(guild_id).items():
        if ev.get("message_id") == message_id and ev.get("statut") == "actif":
            return eid, ev
    return None, None


async def event_join(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Participation impossible en message privé.", ephemeral=True
        )
        return
    _, ev = _trouver_event(interaction.guild_id, interaction.message.id)
    if ev is None:
        await interaction.response.send_message(
            "Cet événement est terminé ou n'existe plus.", ephemeral=True
        )
        return
    membre = interaction.user
    if not isinstance(membre, discord.Member):
        await interaction.response.send_message(
            "Participation impossible : membre introuvable.", ephemeral=True
        )
        return
    if membre.id in ev.get("participants", []):
        await interaction.response.send_message(
            "Vous participez déjà à cet événement.", ephemeral=True
        )
        return
    maxi = ev.get("max_participants", 0)
    if maxi > 0 and len(ev.get("participants", [])) >= maxi:
        await interaction.response.send_message(
            "Cet événement est complet.", ephemeral=True
        )
        return
    ok, raisons = verifier_eligibilite(interaction.guild, membre, ev)
    if not ok:
        await interaction.response.send_message(
            "Participation impossible.\nVous ne remplissez pas les conditions :\n- "
            + "\n- ".join(raisons),
            ephemeral=True,
        )
        return
    ev.setdefault("participants", []).append(membre.id)
    sauvegarder_events()
    await interaction.response.edit_message(
        embed=build_event_embed(ev, interaction.guild), view=build_event_view(ev)
    )
    await interaction.followup.send(
        f"Inscription confirmée : **{ev.get('nom')}**.", ephemeral=True
    )


async def event_leave(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Ouvre cette interaction depuis un serveur Discord pour continuer.", ephemeral=True
        )
        return
    _, ev = _trouver_event(interaction.guild_id, interaction.message.id)
    if ev is None:
        await interaction.response.send_message(
            "Cet événement est terminé ou n'existe plus.", ephemeral=True
        )
        return
    if interaction.user.id not in ev.get("participants", []):
        await interaction.response.send_message(
            "Tu n’es pas inscrit à cet événement.", ephemeral=True
        )
        return
    ev["participants"].remove(interaction.user.id)
    sauvegarder_events()
    await interaction.response.edit_message(
        embed=build_event_embed(ev, interaction.guild), view=build_event_view(ev)
    )
    await interaction.followup.send("Désinscription confirmée.", ephemeral=True)


async def event_list(interaction: discord.Interaction):
    if interaction.guild is None or interaction.message is None:
        await interaction.response.send_message(
            "Ouvre cette interaction depuis un serveur Discord pour continuer.", ephemeral=True
        )
        return
    eid, ev = _trouver_event(interaction.guild_id, interaction.message.id)
    if ev is None:
        for eid, cand in get_guild_events(interaction.guild_id).items():
            if cand.get("message_id") == interaction.message.id:
                ev = cand
                break
        if ev is None:
            await interaction.response.send_message(
                "Événement introuvable.", ephemeral=True
            )
            return
    vue = make_participants_view_events(
        interaction.guild_id, eid, page=0
    )
    await interaction.response.send_message(
        embed=vue.build_embed(), view=vue, ephemeral=True
    )


class HubButton(discord.ui.Button):

    def __init__(self, label, icone, module, fonction):
        super().__init__(label=label, emoji=ui.icone(icone), style=ui.GRIS)
        self.module = module
        self.fonction = fonction

    async def callback(self, interaction: discord.Interaction):
        try:
            from cogs.permissions import acces_panneau, PANNEAU_MAP
            action = PANNEAU_MAP.get((self.module, self.fonction))
            if action is None:
                await interaction.response.send_message(
                    f"⛔ Section **{self.label}** non répertoriée : accès refusé.",
                    ephemeral=True,
                )
                return
            ok, raison = acces_panneau(interaction, action)
            if not ok:
                await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
                return
        except Exception:
            traceback.print_exc()
            try:
                await interaction.response.send_message(
                    "⛔ Vérification impossible : accès refusé.", ephemeral=True)
            except Exception:
                pass
            return

        try:
            module = importlib.import_module(self.module)
            ouvrir = getattr(module, self.fonction)
        except Exception as e:
            traceback.print_exc()
            await interaction.response.send_message(
                f"Le système **{self.label}** est indisponible : `{message_erreur(e)}`",
                ephemeral=True,
            )
            return
        await ouvrir(interaction)


class EvenementsHubView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(HubButton("Événements", "calendar", "cogs.evenements", "config_event_system"))
        self.add_item(HubButton("Giveaways", "gift", "cogs.concours", "config_giveaway"))
        self.add_item(HubButton("Sondages", "chart", "cogs.sondages", "config_poll"))

    def build_embed(self):
        return ui.embed(
            titre="Événements",
            description="Gérez les événements, giveaways et sondages de votre serveur.",
            sous_titre="Centre d'activités",
        )


async def config_evenements(interaction: discord.Interaction):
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
    vue = EvenementsHubView()
    await interaction.response.send_message(embed=vue.build_embed(), view=vue, ephemeral=True)


class InfosModal(discord.ui.Modal, title="Informations de l'événement"):

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        d = parent.brouillon
        self.nom = discord.ui.TextInput(
            label="Nom de l'événement", default=d.get("nom", ""), max_length=100
        )
        self.description = discord.ui.TextInput(
            label="Description", style=discord.TextStyle.paragraph,
            default=d.get("description", ""), max_length=1000, required=False,
        )
        self.date = discord.ui.TextInput(
            label="Date (JJ/MM/AAAA)", default=d.get("date", ""),
            placeholder="25/12/2026", max_length=10,
        )
        self.heure = discord.ui.TextInput(
            label="Heure (HH:MM)", default=d.get("heure", ""),
            placeholder="20:30", max_length=5,
        )
        self.add_item(self.nom)
        self.add_item(self.description)
        self.add_item(self.date)
        self.add_item(self.heure)

    async def on_submit(self, interaction: discord.Interaction):
        self.parent.brouillon["nom"] = self.nom.value.strip()
        self.parent.brouillon["description"] = self.description.value.strip()
        self.parent.brouillon["date"] = self.date.value.strip()
        self.parent.brouillon["heure"] = self.heure.value.strip()
        await interaction.response.edit_message(
            embed=self.parent.build_embed(), view=self.parent
        )


class OptionsModal(discord.ui.Modal, title="Options de l'événement"):

    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        d = parent.brouillon
        self.duree = discord.ui.TextInput(
            label="Durée en minutes (0 = sans)", default=str(d.get("duree_min", 0)),
            max_length=5,
        )
        self.maxi = discord.ui.TextInput(
            label="Participants max (0 = illimité)", default=str(d.get("max_participants", 0)),
            max_length=5,
        )
        self.xp = discord.ui.TextInput(
            label="XP minimum (0 = aucun)", default=str(d.get("xp_min", 0)),
            max_length=7, required=False,
        )
        self.palier = discord.ui.TextInput(
            label="Palier minimum (0 = aucun)", default=str(d.get("palier_min", 0)),
            max_length=3, required=False,
        )
        self.image = discord.ui.TextInput(
            label="URL de l'image (optionnel)", default=d.get("image_url", ""),
            max_length=500, required=False,
        )
        self.add_item(self.duree)
        self.add_item(self.maxi)
        self.add_item(self.xp)
        self.add_item(self.palier)
        self.add_item(self.image)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            duree = int((self.duree.value or "0").strip())
            maxi = int((self.maxi.value or "0").strip())
            xp = int((self.xp.value or "0").strip() or 0)
            palier = int((self.palier.value or "0").strip() or 0)
            if not (0 <= duree <= 43200 and 0 <= maxi <= 10000):
                raise ValueError
            if not (0 <= xp <= 10000000 and 0 <= palier <= 25):
                raise ValueError
        except Exception:
            await interaction.response.send_message(
                "Valeurs invalides : nombres entiers positifs uniquement.",
                ephemeral=True,
            )
            return
        image = (self.image.value or "").strip()
        if image and not (image.startswith("http://") or image.startswith("https://")):
            await interaction.response.send_message(
                "URL d'image invalide (doit commencer par http).", ephemeral=True
            )
            return
        d = self.parent.brouillon
        d["duree_min"] = duree
        d["max_participants"] = maxi
        d["xp_min"] = xp
        d["palier_min"] = palier
        d["image_url"] = image
        await interaction.response.edit_message(
            embed=self.parent.build_embed(), view=self.parent
        )


class SalonEventSelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Salon de l'événement",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1, row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.brouillon["salon_id"] = self.values[0].id
        await interaction.response.edit_message(
            embed=self.view.build_embed(), view=self.view
        )


class RolesRequisSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôles requis (tous requis, optionnel)",
            min_values=0, max_values=10, row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        self.view.brouillon["roles_requis"] = [r.id for r in self.values]
        await interaction.response.edit_message(
            embed=self.view.build_embed(), view=self.view
        )


class EventCreationView(discord.ui.View):
    def __init__(self, guild_id: int, admin_view):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.admin_view = admin_view
        self.brouillon = {
            "nom": "", "description": "", "date": "", "heure": "",
            "duree_min": 0, "max_participants": 0, "xp_min": 0,
            "palier_min": 0, "image_url": "", "salon_id": None, "roles_requis": [],
        }
        self.add_item(SalonEventSelect())
        self.add_item(RolesRequisSelect())

    def build_embed(self):
        d = self.brouillon
        salon = f"<#{d['salon_id']}>" if d["salon_id"] else "*non défini*"
        roles = " ".join(f"<@&{r}>" for r in d["roles_requis"]) or "*aucun*"
        return ui.embed(
            titre="Nouvel événement",
            description=(
                f"Nom : **{d['nom'] or '*non défini*'}**\n"
                f"Date : **{d['date'] or '*non définie*'} {d['heure'] or ''}**\n"
                f"Durée : **{d['duree_min']}** minutes\n"
                f"Salon : {salon}\n"
                f"Participants max : **{d['max_participants'] or 'illimité'}**\n"
                f"Rôles requis : {roles}\n"
                f"XP minimum : **{d['xp_min']}** · Palier minimum : **{d['palier_min']}**\n"
                f"Image : **{'définie' if d['image_url'] else 'aucune'}**"
            ),
            sous_titre="Brouillon",
        )

    @discord.ui.button(label="Informations", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=2)
    async def infos(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(InfosModal(self))

    @discord.ui.button(label="Options", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=2)
    async def options(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(OptionsModal(self))

    @discord.ui.button(label="Publier", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=2)
    async def publier(self, interaction: discord.Interaction, button):
        d = self.brouillon
        if not d["nom"] or not d["date"] or not d["heure"] or not d["salon_id"]:
            await interaction.response.send_message(
                "Veuillez renseigner au moins le nom, la date, l'heure et le salon.",
                ephemeral=True,
            )
            return
        debut = parse_datetime(d["date"], d["heure"])
        if debut is None:
            await interaction.response.send_message(
                "Date ou heure invalide (format JJ/MM/AAAA et HH:MM).", ephemeral=True
            )
            return
        if debut <= time.time():
            await interaction.response.send_message(
                "La date de l'événement doit être dans le futur.", ephemeral=True
            )
            return
        salon = interaction.guild.get_channel(d["salon_id"])
        if salon is None:
            await interaction.response.send_message(
                "Impossible de trouver le salon.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        ev = {
            "id": _nid(),
            "nom": d["nom"][:100],
            "description": d["description"][:1000],
            "debut_ts": debut,
            "duree_min": d["duree_min"],
            "salon_id": salon.id,
            "message_id": None,
            "image_url": d["image_url"],
            "organisateur_id": interaction.user.id,
            "max_participants": d["max_participants"],
            "roles_requis": list(d["roles_requis"]),
            "xp_min": d["xp_min"],
            "palier_min": d["palier_min"],
            "rappels": True,
            "rappels_envoyes": [],
            "annonce_fin": True,
            "statut": "actif",
            "participants": [],
        }
        try:
            message = await salon.send(
                embed=build_event_embed(ev, interaction.guild),
                view=build_event_view(ev),
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                f"Impossible de publier l'événement.\nErreur : `{message_erreur(e)}`", ephemeral=True
            )
            return
        ev["message_id"] = message.id
        get_guild_events(self.guild_id)[ev["id"]] = ev
        sauvegarder_events()
        await interaction.followup.send(
            f"Événement publié dans {salon.mention}.", ephemeral=True
        )
        self.stop()

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=2)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            content="Création annulée.",
            embed=self.admin_view.build_embed(),
            view=self.admin_view,
        )


class EventManageSelect(discord.ui.Select):

    def __init__(self, admin_view):
        self.admin_view = admin_view
        events = get_guild_events(admin_view.guild_id)
        actifs = [(eid, ev) for eid, ev in events.items() if ev.get("statut") == "actif"]
        options = [
            discord.SelectOption(
                label=ev.get("nom", eid)[:100],
                value=eid,
                description=f"{len(ev.get('participants', []))} inscrit(s)",
            )
            for eid, ev in sorted(actifs, key=lambda kv: kv[1].get("debut_ts", 0))[:25]
        ] or [discord.SelectOption(label="Aucun événement actif", value="none")]
        super().__init__(
            placeholder="Sélectionner un événement à gérer…",
            options=options, min_values=1, max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none":
            await interaction.response.send_message(
                "Aucun événement actif.", ephemeral=True
            )
            return
        vue = EventManageView(self.admin_view, self.values[0])
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)


class EventManageView(discord.ui.View):

    def __init__(self, admin_view, event_id: str):
        super().__init__(timeout=300)
        self.admin_view = admin_view
        self.guild_id = admin_view.guild_id
        self.event_id = event_id

    def _ev(self):
        return get_guild_events(self.guild_id).get(self.event_id)

    def build_embed(self):
        ev = self._ev()
        if ev is None:
            return ui.embed(titre="Événement introuvable")
        return ui.embed(
            titre=f"Gestion — {ev.get('nom')}",
            description=(
                f"Date : <t:{int(ev['debut_ts'])}:F>\n"
                f"Inscrits : **{_compteur_texte(ev)}**\n"
                f"Rappels : **{'activés' if ev.get('rappels') else 'désactivés'}**\n"
                f"Annonce de fin : **{'activée' if ev.get('annonce_fin') else 'désactivée'}**"
            ),
            sous_titre="Gestion",
        )

    @discord.ui.button(label="Rappels ON / OFF", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def rappels(self, interaction: discord.Interaction, button):
        ev = self._ev()
        if ev is None:
            return
        ev["rappels"] = not ev.get("rappels", True)
        sauvegarder_events()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Participants", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=0)
    async def participants(self, interaction: discord.Interaction, button):
        ev = self._ev()
        if ev is None:
            return
        vue = make_participants_view_events(
            self.guild_id, self.event_id, page=0
        )
        await interaction.response.send_message(
            embed=vue.build_embed(), view=vue, ephemeral=True
        )

    @discord.ui.button(label="Terminer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=1)
    async def terminer(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await terminer_event(i.client.get_guild(self.guild_id), self.event_id, manuel=True)
            await i.response.edit_message(
                content="Événement terminé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )
        await interaction.response.edit_message(
            embed=ui.embed(titre="Terminer l'événement", description="Confirmer la clôture ?"),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Annuler l'événement", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def annuler_ev(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await annuler_event(i.client.get_guild(self.guild_id), self.event_id)
            await i.response.edit_message(
                content="Événement annulé.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )
        await interaction.response.edit_message(
            embed=ui.embed(titre="Annuler l'événement", description="Confirmer l'annulation ?"),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Supprimer", emoji=ui.icone("trash"), style=discord.ButtonStyle.red, row=2)
    async def supprimer_ev(self, interaction: discord.Interaction, button):
        async def _oui(i):
            await supprimer_event(i.client.get_guild(self.guild_id), self.event_id)
            await i.response.edit_message(
                content="Événement supprimé définitivement.",
                embed=self.admin_view.build_embed(),
                view=self.admin_view,
            )
        async def _non(i):
            await i.response.edit_message(
                embed=self.build_embed(), view=self
            )
        await interaction.response.edit_message(
            embed=ui.embed(
                titre="Supprimer l'événement",
                description="⚠️ Suppression **définitive** (pas de retour possible). Confirmer ?",
                couleur=ui.ERREUR
            ),
            view=ConfirmView(_oui, _non),
        )

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=2)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.admin_view.build_embed(), view=self.admin_view
        )


class EventAdminView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    def build_embed(self):
        events = get_guild_events(self.guild_id)
        actifs = [ev for ev in events.values() if ev.get("statut") == "actif"]
        if actifs:
            lignes = "\n".join(
                f"{ui.FLECHE} **{ev.get('nom')}** — <t:{int(ev['debut_ts'])}:R> "
                f"({_compteur_texte(ev)} inscrits)"
                for ev in sorted(actifs, key=lambda e: e.get("debut_ts", 0))[:10]
            )
        else:
            lignes = "*Aucun événement actif.*"
        return ui.embed(
            titre="Configuration — Événements",
            description=f"**Événements actifs : {len(actifs)}**\n\n{lignes}",
            sous_titre="Panneau d'administration",
        )

    @discord.ui.button(label="Créer un événement", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def creer(self, interaction: discord.Interaction, button):
        vue = EventCreationView(self.guild_id, self)
        await interaction.response.edit_message(embed=vue.build_embed(), view=vue)

    @discord.ui.button(label="Gérer", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=0)
    async def gerer(self, interaction: discord.Interaction, button):
        vue = discord.ui.View(timeout=180)
        vue.add_item(EventManageSelect(self))

        retour = discord.ui.Button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray)

        async def _retour_cb(i: discord.Interaction):
            await i.response.edit_message(embed=self.build_embed(), view=self)

        retour.callback = _retour_cb
        vue.add_item(retour)
        await interaction.response.edit_message(embed=self.build_embed(), view=vue)


async def config_event_system(interaction: discord.Interaction):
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
    vue = EventAdminView(interaction.guild_id)
    await interaction.response.send_message(embed=vue.build_embed(), view=vue, ephemeral=True)


async def terminer_event(guild, event_id: str, manuel: bool = False):
    if guild is None:
        return
    ev = get_guild_events(guild.id).get(event_id)
    if ev is None or ev.get("statut") != "actif":
        return
    ev["statut"] = "termine"
    sauvegarder_events()
    salon = guild.get_channel(ev.get("salon_id")) if ev.get("salon_id") else None
    if salon is not None and ev.get("message_id"):
        try:
            message = await salon.fetch_message(ev["message_id"])
            await message.edit(embed=build_event_embed(ev, guild), view=None)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass
    if ev.get("annonce_fin", True) and salon is not None and not manuel:
        try:
            await salon.send(
                embed=ui.embed(
                    titre=f"Événement terminé — {ev.get('nom')}",
                    description=f"Participants : **{len(ev.get('participants', []))}**.",
                )
            )
        except (discord.Forbidden, discord.HTTPException):
            pass


async def annuler_event(guild, event_id: str):
    if guild is None:
        return
    ev = get_guild_events(guild.id).get(event_id)
    if ev is None:
        return
    ev["statut"] = "annule"
    sauvegarder_events()
    salon = guild.get_channel(ev.get("salon_id")) if ev.get("salon_id") else None
    if salon is not None and ev.get("message_id"):
        try:
            message = await salon.fetch_message(ev["message_id"])
            await message.edit(
                embed=ui.embed(
                    titre=f"Événement annulé — {ev.get('nom')}",
                    description="Cet événement a été annulé.",
                ),
                view=None,
            )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass


async def supprimer_event(guild, event_id: str):
    if guild is None:
        return
    events = get_guild_events(guild.id)
    if event_id not in events:
        return
    events.pop(event_id)
    sauvegarder_events()


async def nettoyer_participants_absents(guild):
    modifie = False
    for ev in get_guild_events(guild.id).values():
        if ev.get("statut") != "actif":
            continue
        participants = ev.get("participants", [])
        if not participants:
            continue
        presents = [uid for uid in participants if guild.get_member(uid) is not None]
        if len(presents) != len(participants):
            ev["participants"] = presents
            modifie = True
    if modifie:
        sauvegarder_events()


class EventsCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self._cleanup_counter = 0

    async def cog_load(self):
        self.bot.add_view(build_event_view())
        self.surveillance.start()

    def cog_unload(self):
        self.surveillance.cancel()

    @tasks.loop(minutes=1)
    async def surveillance(self):
        self._cleanup_counter += 1
        for guild in self.bot.guilds:
            try:
                await self._traiter_guilde(guild)
                if self._cleanup_counter % 60 == 0:
                    await nettoyer_participants_absents(guild)
            except Exception as e:
                print(f"⚠️ Événements ({guild.name}) : {e}")

    async def _traiter_guilde(self, guild: discord.Guild):
        maintenant = time.time()
        modifie = False
        for eid, ev in get_guild_events(guild.id).items():
            if ev.get("statut") != "actif":
                continue
            debut = ev.get("debut_ts", 0)
            if ev.get("rappels", True):
                envoyes = ev.setdefault("rappels_envoyes", [])
                for minutes in RAPPELS_DEFAUT:
                    if minutes not in envoyes and debut - minutes * 60 <= maintenant < debut:
                        await self._envoyer_rappel(guild, ev, minutes)
                        envoyes.append(minutes)
                        modifie = True
            fin = debut + ev.get("duree_min", 0) * 60 if ev.get("duree_min", 0) > 0 else debut
            if fin <= maintenant:
                await terminer_event(guild, eid)
        if modifie:
            sauvegarder_events()

    async def _envoyer_rappel(self, guild: discord.Guild, ev: dict, minutes: int):
        salon = guild.get_channel(ev.get("salon_id")) if ev.get("salon_id") else None
        if salon is None:
            return
        if minutes >= 1440:
            dans = "dans 24 heures"
        elif minutes >= 60:
            dans = f"dans {minutes // 60} heure(s)"
        else:
            dans = f"dans {minutes} minutes"
        try:
            await salon.send(
                embed=ui.embed(
                    titre=f"Rappel — {ev.get('nom')}",
                    description=(
                        f"L'événement commence {dans} : "
                        f"<t:{int(ev['debut_ts'])}:F>.\n"
                        f"Inscrits : **{_compteur_texte(ev)}**."
                    ),
                )
            )
        except (discord.Forbidden, discord.HTTPException):
            pass

    @surveillance.before_loop
    async def avant_surveillance(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(EventsCog(bot))
