## By j6hf - absences.py
## Pas de betises avec mon bot

import datetime
import random
import time
import traceback

import discord
from discord.ext import commands

from core import ui
from core.stockage import absences_data, sauvegarder_json, ABSENCES_FILE


async def _check_acces_absences(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        await interaction.response.send_message(
            "Cette action doit être utilisée dans le serveur.", ephemeral=True
        )
        return False
    try:
        from cogs.permissions import acces_panneau
        ok, raison = acces_panneau(interaction, "absences.gerer")
        if not ok:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return False
        return True
    except Exception:
        await interaction.response.send_message(
            "Vérification des droits impossible. Accès refusé.", ephemeral=True
        )
        return False


STATUTS = {
    "en_attente": "En attente de validation",
    "acceptee": "Absence acceptée",
    "refusee": "Absence refusée",
    "active": "Absence active",
    "terminee": "Terminée (retour effectué)",
    "annulee": "Annulée",
}


DEFAUT_PANEL_TITRE = "GESTION DES ABSENCES"
DEFAUT_PANEL_TEXTE = (
    "Tu souhaites signaler une absence au sein du staff ? "
    "Utilise le bouton ci-dessous pour remplir le formulaire.\n\n"
    "Merci de renseigner correctement les dates et les informations "
    "demandées. Ta demande sera ensuite transmise aux responsables "
    "pour validation."
)


def _defaut_conf() -> dict:
    return {
        "actif": False,
        "salon_id": None,
        "role_gerer_id": None,
        "panel_salon_id": None,
        "panel_message_id": None,
        "panel_titre": None,
        "panel_texte": None,
    }


def get_guild_data(guild_id: int) -> dict:
    data = absences_data.setdefault(str(guild_id), {})
    if not isinstance(data, dict):
        data = {}
        absences_data[str(guild_id)] = data
    conf = data.setdefault("config", {})
    if not isinstance(conf, dict):
        conf = {}
        data["config"] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    if not isinstance(data.get("demandes"), dict):
        data["demandes"] = {}
    return data


def get_conf(guild_id: int) -> dict:
    return get_guild_data(guild_id)["config"]


def get_demandes(guild_id: int) -> dict:
    return get_guild_data(guild_id)["demandes"]


def sauvegarder():
    sauvegarder_json(ABSENCES_FILE, absences_data)


def nouveau_id(guild_id: int) -> str:
    demandes = get_demandes(guild_id)
    for _ in range(50):
        did = f"ABS-{random.randint(1000, 9999)}"
        if did not in demandes:
            return did
    return f"ABS-{int(time.time()) % 1000000:06d}"


def parse_date(texte: str) -> datetime.date | None:
    if not texte:
        return None
    t = texte.strip().replace(".", "/").replace("-", "/")
    for fmt in ("%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def fmt_date(iso: str) -> str:
    try:
        return datetime.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except Exception:
        return str(iso)


def ts_midi(iso: str) -> int:
    try:
        d = datetime.date.fromisoformat(iso)
        dt = datetime.datetime(d.year, d.month, d.day, 12, 0, tzinfo=datetime.timezone.utc)
        return int(dt.timestamp())
    except Exception:
        return int(time.time())


def est_admin(membre: discord.Member) -> bool:
    try:
        if membre.id == membre.guild.owner_id:
            return True
        return bool(membre.guild_permissions.administrator)
    except Exception:
        return False


def peut_gerer(membre: discord.Member, conf: dict) -> bool:
    if est_admin(membre):
        return True
    rid = conf.get("role_gerer_id")
    if not rid:
        return False
    try:
        return any(r.id == int(rid) for r in getattr(membre, "roles", []))
    except Exception:
        return False


def _raison_de(d: dict) -> str:
    return str(d.get("raison") or d.get("motif") or "?")[:1024]


def embed_demande(guild: discord.Guild, d: dict) -> discord.Embed:
    try:
        m = guild.get_member(int(d["membre_id"]))
        membre_txt = f"{m} ({m.mention} · `{m.id}`)" if m else f"<@{d['membre_id']}> (`{d['membre_id']}`)"
    except Exception:
        membre_txt = f"`{d.get('membre_id', '?')}`"
    e = ui.embed(f"Absence {d.get('id', '?')}", f"**Membre :** {membre_txt}",
                 sous_titre="Gestion des absences")
    e.add_field(name=ui.champ("Date de début"),
                value=f"{fmt_date(d.get('debut', ''))} (<t:{ts_midi(d.get('debut', ''))}:D>)", inline=True)
    e.add_field(name=ui.champ("Date de fin"),
                value=f"{fmt_date(d.get('fin', ''))} (<t:{ts_midi(d.get('fin', ''))}:D>)", inline=True)
    e.add_field(name=ui.champ("Raison"), value=_raison_de(d), inline=False)
    if d.get("precisions"):
        e.add_field(name=ui.champ("Précisions"), value=str(d["precisions"])[:1024], inline=False)
    try:
        cree = datetime.datetime.fromtimestamp(float(d.get("cree_le", 0)), tz=datetime.timezone.utc)
        e.add_field(name=ui.champ("Date de soumission"), value=f"<t:{int(cree.timestamp())}:F>", inline=True)
    except Exception:
        pass
    e.add_field(name=ui.champ("Statut"), value=STATUTS.get(d.get("statut"), str(d.get("statut"))), inline=True)
    if d.get("decideur"):
        e.add_field(name=ui.champ("Décision par"), value=f"<@{d['decideur']}> (`{d['decideur']}`)", inline=True)
    if d.get("decide_le"):
        try:
            e.add_field(name=ui.champ("Date de décision"), value=f"<t:{int(float(d['decide_le']))}:F>", inline=True)
        except Exception:
            pass
    if d.get("refus_raison"):
        e.add_field(name=ui.champ("Raison du refus"), value=str(d["refus_raison"])[:1024], inline=False)
    return e


def historique(d: dict, quoi: str, par: int | None = None):
    try:
        d.setdefault("historique", []).append({
            "le": datetime.datetime.now(datetime.timezone.utc).strftime("%d/%m/%Y %H:%M"),
            "quoi": quoi,
            "par": par,
        })
    except Exception:
        pass


async def mp_membre(guild: discord.Guild, user_id: int, texte: str):
    try:
        m = guild.get_member(int(user_id))
        if m is None:
            try:
                m = await guild.fetch_member(int(user_id))
            except Exception:
                return
        await m.send(texte)
    except (discord.Forbidden, discord.HTTPException):
        pass
    except Exception:
        traceback.print_exc()


def embed_panel(guild_id: int | None = None) -> discord.Embed:
    titre = DEFAUT_PANEL_TITRE
    texte = DEFAUT_PANEL_TEXTE
    if guild_id is not None:
        try:
            conf = get_conf(int(guild_id))
            titre = conf.get("panel_titre") or titre
            texte = conf.get("panel_texte") or texte
        except Exception:
            pass
    return ui.embed(titre, texte, sous_titre="MonBot")


async def actualiser_panel_message(guild: discord.Guild) -> bool:
    try:
        conf = get_conf(guild.id)
        if not conf.get("panel_message_id"):
            return False
        salon = guild.get_channel(int(conf.get("panel_salon_id") or 0))
        if not isinstance(salon, discord.TextChannel):
            return False
        msg = await salon.fetch_message(int(conf["panel_message_id"]))
        await msg.edit(embed=embed_panel(guild.id), view=PanelView())
        return True
    except Exception:
        return False


class PanelMessageModal(discord.ui.Modal, title="Message du panel absences"):
    def __init__(self, titre_defaut: str, texte_defaut: str, guild_id: int, user_id: int):
        super().__init__()
        self.guild_id = guild_id
        self.user_id = user_id
        self.titre_input = discord.ui.TextInput(label="Titre du panel", default=titre_defaut,
                                                required=True, max_length=256)
        self.texte_input = discord.ui.TextInput(label="Message du panel", default=texte_defaut,
                                                 required=True, style=discord.TextStyle.paragraph,
                                                 max_length=2000)
        self.add_item(self.titre_input)
        self.add_item(self.texte_input)

    async def on_submit(self, interaction: discord.Interaction):
        if (interaction.guild_id != self.guild_id or interaction.user.id != self.user_id
                or not await _check_acces_absences(interaction)):
            return
        conf = get_conf(self.guild_id)
        conf["panel_titre"] = self.titre_input.value.strip() or None
        conf["panel_texte"] = self.texte_input.value.strip() or None
        sauvegarder()
        ok = await actualiser_panel_message(interaction.guild)
        v = AbsencesMainView(interaction.guild)
        await interaction.response.edit_message(
            content="Message du panel enregistré." + (" Panel mis à jour." if ok else " Il sera utilisé au prochain déploiement."),
            embed=v.build_embed(), view=v)


class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        bouton = discord.ui.Button(label="Déclarer une absence", emoji=ui.icone("calendar"),
                                   style=discord.ButtonStyle.green,
                                   custom_id="absences:panel:declarer")
        bouton.callback = self._declarer
        self.add_item(bouton)

    async def _declarer(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        conf = get_conf(guild.id)
        if not conf.get("actif"):
            await interaction.response.send_message(
                "Les demandes d’absence sont désactivées sur ce serveur. Demande à un administrateur de vérifier /config → Absences.",
                ephemeral=True)
            return
        if interaction.user.bot:
            await interaction.response.send_message("Les bots ne peuvent pas déposer de demande d’absence.", ephemeral=True)
            return
        await interaction.response.send_modal(DeclarationModal())


class DemandeView(discord.ui.View):
    def __init__(self, demande_id: str):
        super().__init__(timeout=None)
        self.demande_id = demande_id
        self._verrou = False
        ok = discord.ui.Button(label="Accepter", emoji=ui.icone("check"),
                               style=discord.ButtonStyle.green,
                               custom_id=f"absences:accepter:{demande_id}")
        ko = discord.ui.Button(label="Refuser", emoji=ui.icone("cross"),
                               style=discord.ButtonStyle.red,
                               custom_id=f"absences:refuser:{demande_id}")
        ok.callback = self._accepter
        ko.callback = self._refuser
        self.add_item(ok)
        self.add_item(ko)

    async def _garde(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return None
        conf = get_conf(guild.id)
        if not peut_gerer(interaction.user, conf):
            await interaction.response.send_message(
                "Tu ne fais pas partie des responsables autorisés à traiter cette demande.", ephemeral=True)
            return None
        d = get_demandes(guild.id).get(self.demande_id)
        if d is None:
            await interaction.response.send_message("Demande introuvable.", ephemeral=True)
            return None
        if d.get("membre_id") == interaction.user.id and not est_admin(interaction.user):
            await interaction.response.send_message(
                "Tu ne peux pas traiter ta propre demande.", ephemeral=True)
            return None
        if d.get("statut") != "en_attente":
            try:
                await interaction.response.edit_message(
                    content=f"Déjà traitée : **{STATUTS.get(d.get('statut'), d.get('statut'))}**.",
                    embed=embed_demande(guild, d), view=None)
            except Exception:
                await interaction.response.send_message("Demande déjà traitée.", ephemeral=True)
            return None
        return guild, conf, d

    async def _accepter(self, interaction: discord.Interaction):
        if self._verrou:
            await interaction.response.send_message("Traitement déjà en cours.", ephemeral=True)
            return
        self._verrou = True
        try:
            res = await self._garde(interaction)
            if res is None:
                return
            guild, conf, d = res
            d["statut"] = "acceptee"
            d["decideur"] = interaction.user.id
            d["decide_le"] = time.time()
            historique(d, f"Acceptée par {interaction.user}", interaction.user.id)
            sauvegarder()
            try:
                await interaction.response.edit_message(
                    content=f"Absence acceptée par {interaction.user.mention}.",
                    embed=embed_demande(guild, d), view=None)
            except Exception:
                pass
            await mp_membre(guild, d["membre_id"],
                            f"Ta demande d'absence **{d['id']}** ({fmt_date(d['debut'])} → {fmt_date(d['fin'])}) "
                            f"a été **acceptée** par {interaction.user}.")
        finally:
            self._verrou = False

    async def _refuser(self, interaction: discord.Interaction):
        res = await self._garde(interaction)
        if res is None:
            return
        await interaction.response.send_modal(RefusModal(self.demande_id))


class RefusModal(discord.ui.Modal):
    def __init__(self, demande_id: str):
        super().__init__(title="Refuser la demande")
        self.demande_id = demande_id
        self.raison = discord.ui.TextInput(label="Raison du refus", placeholder="Explique pourquoi...",
                                           required=True, style=discord.TextStyle.paragraph, max_length=500)
        self.add_item(self.raison)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        conf = get_conf(guild.id)
        if not peut_gerer(interaction.user, conf):
            await interaction.response.send_message("Responsables uniquement.", ephemeral=True)
            return
        d = get_demandes(guild.id).get(self.demande_id)
        if d is None or d.get("statut") != "en_attente":
            await interaction.response.send_message("Demande déjà traitée.", ephemeral=True)
            return
        if d.get("membre_id") == interaction.user.id and not est_admin(interaction.user):
            await interaction.response.send_message("Tu ne peux pas traiter ta propre demande.", ephemeral=True)
            return
        d["statut"] = "refusee"
        d["decideur"] = interaction.user.id
        d["decide_le"] = time.time()
        d["refus_raison"] = str(self.raison.value).strip()[:500]
        historique(d, f"Refusée par {interaction.user} : {d['refus_raison']}", interaction.user.id)
        sauvegarder()
        try:
            salon = guild.get_channel(int(d.get("salon_id") or 0))
            if isinstance(salon, discord.TextChannel) and d.get("message_id"):
                msg = await salon.fetch_message(int(d["message_id"]))
                await msg.edit(content=f"Absence refusée par {interaction.user.mention}.",
                               embed=embed_demande(guild, d), view=None)
        except Exception:
            pass
        await interaction.response.send_message(f"Demande **{d['id']}** refusée.", ephemeral=True)
        await mp_membre(guild, d["membre_id"],
                        f"Ta demande d'absence **{d['id']}** a été **refusée** par {interaction.user}.\n"
                        f"Raison : {d['refus_raison']}")


class DeclarationModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Déclarer une absence")
        self.debut = discord.ui.TextInput(label="Date de début (JJ/MM/AAAA)", placeholder="20/10/2026",
                                          required=True, max_length=10)
        self.fin = discord.ui.TextInput(label="Date de fin (JJ/MM/AAAA)", placeholder="25/10/2026",
                                        required=True, max_length=10)
        self.raison = discord.ui.TextInput(label="Raison", placeholder="Motif de l'absence",
                                           required=True, max_length=200)
        self.precisions = discord.ui.TextInput(label="Précisions (facultatif)", required=False,
                                               style=discord.TextStyle.paragraph, max_length=500)
        self.add_item(self.debut)
        self.add_item(self.fin)
        self.add_item(self.raison)
        self.add_item(self.precisions)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        conf = get_conf(guild.id)
        if not conf.get("actif"):
            await interaction.response.send_message(
                "Les demandes d’absence sont désactivées sur ce serveur. Demande à un administrateur de vérifier /config → Absences.", ephemeral=True)
            return
        dd = parse_date(str(self.debut.value))
        ff = parse_date(str(self.fin.value))
        if dd is None or ff is None:
            await interaction.response.send_message(
                "Dates invalides. Format attendu : **JJ/MM/AAAA** (ex : 20/10/2026). "
                "Aucune demande n'a été créée.", ephemeral=True)
            return
        if ff < dd:
            await interaction.response.send_message(
                "La date de fin ne peut pas être antérieure à la date de début. "
                "Aucune demande n'a été créée.", ephemeral=True)
            return
        salon = guild.get_channel(int(conf["salon_id"])) if conf.get("salon_id") else None
        if not isinstance(salon, discord.TextChannel):
            await interaction.response.send_message(
                "Aucun salon de journalisation valide n’est configuré pour les absences. Demande à un administrateur de vérifier /config → Absences.",
                ephemeral=True)
            return
        did = nouveau_id(guild.id)
        d = {
            "id": did, "membre_id": interaction.user.id,
            "debut": dd.isoformat(), "fin": ff.isoformat(),
            "raison": str(self.raison.value).strip()[:200],
            "precisions": str(self.precisions.value or "").strip()[:500],
            "statut": "en_attente", "cree_le": time.time(),
            "decideur": None, "decide_le": None, "refus_raison": None,
            "salon_id": salon.id, "message_id": None, "historique": [],
        }
        historique(d, "Créée", interaction.user.id)
        get_demandes(guild.id)[did] = d
        sauvegarder()
        try:
            msg = await salon.send(embed=embed_demande(guild, d), view=DemandeView(did),
                                   allowed_mentions=discord.AllowedMentions.none())
            d["message_id"] = msg.id
            sauvegarder()
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                "Le bot n’a pas accès au salon des journaux. Vérifie les permissions de son rôle.",
                ephemeral=True)
            return
        await interaction.response.send_message(
            f"Demande **{did}** envoyée aux responsables.", ephemeral=True)


class AbsencesConfigView(discord.ui.View):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild.id:
            await interaction.response.send_message(
                "Ce panneau appartient à un autre serveur.", ephemeral=True
            )
            return False
        return await _check_acces_absences(interaction)


class SalonLogsView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_SalonLogsSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class _SalonLogsSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon des logs des absences",
                         channel_types=[discord.ChannelType.text], row=0,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_absences(interaction):
            return
        get_conf(interaction.guild.id)["salon_id"] = self.values[0].id
        sauvegarder()
        v = AbsencesMainView(interaction.guild)
        await interaction.response.edit_message(
            content=f"Salon des logs : {self.values[0].mention}.",
            embed=v.build_embed(), view=v)


class SalonPanelView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_SalonPanelSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class _SalonPanelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon du panel des absences",
                         channel_types=[discord.ChannelType.text], row=0,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_absences(interaction):
            return
        conf = get_conf(interaction.guild.id)
        ancien_salon = conf.get("panel_salon_id")
        ancien_msg = conf.get("panel_message_id")
        conf["panel_salon_id"] = self.values[0].id
        if ancien_msg and ancien_salon and int(ancien_salon) != self.values[0].id:
            try:
                vieux = interaction.guild.get_channel(int(ancien_salon))
                if isinstance(vieux, discord.TextChannel):
                    msg = await vieux.fetch_message(int(ancien_msg))
                    await msg.delete()
            except Exception:
                pass
            conf["panel_message_id"] = None
        sauvegarder()
        v = AbsencesMainView(interaction.guild)
        await interaction.response.edit_message(
            content=f"Salon du panel : {self.values[0].mention}. Pense à **Déployer le panel**.",
            embed=v.build_embed(), view=v)


class RoleGererView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=180)
        self.guild = guild
        self.add_item(_RoleGererSelect())

    @discord.ui.button(label="Retirer le rôle", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=1)
    async def retirer(self, interaction, button):
        if not await _check_acces_absences(interaction):
            return
        get_conf(self.guild.id)["role_gerer_id"] = None
        sauvegarder()
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(
            content="Rôle retiré (seuls les administrateurs pourront gérer).",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class _RoleGererSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle autorisé à accepter / refuser",
                         min_values=0, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_absences(interaction):
            return
        get_conf(interaction.guild.id)["role_gerer_id"] = self.values[0].id if self.values else None
        sauvegarder()
        v = AbsencesMainView(interaction.guild)
        txt = f"Rôle autorisé : {self.values[0].mention}." if self.values else "Rôle retiré."
        await interaction.response.edit_message(content=txt, embed=v.build_embed(), view=v)


class ResetConfirmView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=60)
        self.guild = guild

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not await _check_acces_absences(interaction):
            return
        get_guild_data(self.guild.id)["config"] = _defaut_conf()
        sauvegarder()
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(
            content="Configuration réinitialisée (demandes et salons conservés).",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = AbsencesMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class ConfirmRedeployView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=120)
        self.guild = guild

    @discord.ui.button(label="Garder l'actuel", emoji=ui.icone("check"), style=discord.ButtonStyle.gray)
    async def garder(self, interaction, button):
        await interaction.response.edit_message(content="Panel existant conservé.", view=None)

    @discord.ui.button(label="Publier un nouveau", emoji=ui.icone("check"), style=discord.ButtonStyle.green)
    async def republier(self, interaction, button):
        await publier_panel(interaction)


async def publier_panel(interaction: discord.Interaction):
    guild = interaction.guild
    conf = get_conf(guild.id)
    salon = guild.get_channel(int(conf["panel_salon_id"])) if conf.get("panel_salon_id") else None
    if not isinstance(salon, discord.TextChannel):
        salon = guild.get_channel(int(conf["salon_id"])) if conf.get("salon_id") else None
    if not isinstance(salon, discord.TextChannel):
        await interaction.response.edit_message(
            content="Sélectionne d'abord le **salon du panel** (bouton Salon du panel), puis redéploie.",
            view=SalonPanelView(guild))
        return
    if conf.get("panel_message_id"):
        try:
            ancien_salon = guild.get_channel(int(conf.get("panel_salon_id") or 0))
            if isinstance(ancien_salon, discord.TextChannel):
                await ancien_salon.fetch_message(int(conf["panel_message_id"]))
                await interaction.response.edit_message(
                    content="Un panel existe déjà. Le garder ou en publier un nouveau ?",
                    view=ConfirmRedeployView(guild))
                return
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError):
            pass
    try:
        msg = await salon.send(embed=embed_panel(guild.id), view=PanelView(),
                               allowed_mentions=discord.AllowedMentions.none())
    except (discord.Forbidden, discord.HTTPException):
        await interaction.response.send_message(
            "Le bot n’a pas la permission d’écrire dans ce salon. Vérifie les permissions de son rôle.", ephemeral=True)
        return
    conf["panel_salon_id"] = salon.id
    conf["panel_message_id"] = msg.id
    sauvegarder()
    try:
        await interaction.response.edit_message(
            content=f"Panel publié dans {salon.mention}.",
            embed=AbsencesMainView(guild).build_embed(), view=AbsencesMainView(guild))
    except Exception:
        pass


class AbsencesMainView(AbsencesConfigView):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self._maj()

    def _maj(self):
        conf = get_conf(self.guild.id)
        self.toggle.label = "Désactiver" if conf.get("actif") else "Activer"
        self.toggle.style = discord.ButtonStyle.red if conf.get("actif") else discord.ButtonStyle.green

    def build_embed(self):
        conf = get_conf(self.guild.id)
        salon = f"<#{conf['salon_id']}>" if conf.get("salon_id") else "*non défini*"
        panel_salon = f"<#{conf['panel_salon_id']}>" if conf.get("panel_salon_id") else "*non défini*"
        try:
            role = self.guild.get_role(int(conf["role_gerer_id"]))
            role_txt = role.mention if role else "*rôle supprimé*"
        except Exception:
            role_txt = "*non défini*"
        panel_txt = "*non déployé*"
        if conf.get("panel_message_id"):
            panel_txt = "déployé"
        msg_txt = "personnalisé" if conf.get("panel_texte") or conf.get("panel_titre") else "par défaut"
        return ui.embed(
            "Configuration — Absences",
            f"**1. État :** {'Activé' if conf.get('actif') else 'Désactivé'}\n"
            f"**2. Panel :** {panel_txt} (salon : {panel_salon}, message : {msg_txt})\n"
            f"**3. Salon des logs :** {salon}\n"
            f"**4. Rôle autorisé :** {role_txt}\n",
            sous_titre="Panneau d'administration")

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction, button):
        if not await _check_acces_absences(interaction):
            return
        conf = get_conf(self.guild.id)
        conf["actif"] = not conf.get("actif", False)
        sauvegarder()
        self._maj()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Déployer le panel", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def deployer(self, interaction, button):
        if not await _check_acces_absences(interaction):
            return
        await publier_panel(interaction)

    @discord.ui.button(label="Salon du panel", emoji=ui.icone("ticket"), style=discord.ButtonStyle.gray, row=1)
    async def salon_panel(self, interaction, button):
        await interaction.response.edit_message(
            content="Sélectionne le salon où sera publié le panel des absences.",
            view=SalonPanelView(self.guild))

    @discord.ui.button(label="Salon des logs", emoji=ui.icone("file_text"), style=discord.ButtonStyle.gray, row=1)
    async def salon(self, interaction, button):
        await interaction.response.edit_message(
            content="Sélectionne le salon où seront envoyées les demandes.",
            view=SalonLogsView(self.guild))

    @discord.ui.button(label="Rôle pour gérer", emoji=ui.icone("badge_check"), style=discord.ButtonStyle.gray, row=1)
    async def role(self, interaction, button):
        await interaction.response.edit_message(
            content="Sélectionne le rôle autorisé à accepter / refuser.",
            view=RoleGererView(self.guild))

    @discord.ui.button(label="Message du panel", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=1)
    async def message_panel(self, interaction, button):
        if not await _check_acces_absences(interaction):
            return
        conf = get_conf(self.guild.id)
        await interaction.response.send_modal(PanelMessageModal(
            conf.get("panel_titre") or DEFAUT_PANEL_TITRE,
            conf.get("panel_texte") or DEFAUT_PANEL_TEXTE,
            self.guild.id, interaction.user.id))

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=2)
    async def reset(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed("Réinitialiser les absences",
                           "Remet la configuration à zéro (état, salon, rôle, panel). "
                           "**Les demandes, messages et salons sont conservés.** Confirmer ?",
                           sous_titre="Confirmation"),
            view=ResetConfirmView(self.guild))


async def config_absences(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not await _check_acces_absences(interaction):
        return
    v = AbsencesMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


class AbsencesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._vues_ok = False

    async def cog_load(self):
        if self._vues_ok:
            return
        self._vues_ok = True
        try:
            self.bot.add_view(PanelView())
        except Exception:
            traceback.print_exc()
        try:
            for data in list(absences_data.values()):
                if not isinstance(data, dict):
                    continue
                for did, d in list((data.get("demandes") or {}).items()):
                    if isinstance(d, dict) and d.get("statut") == "en_attente":
                        try:
                            self.bot.add_view(DemandeView(did))
                        except Exception:
                            pass
        except Exception:
            traceback.print_exc()


async def setup(bot):
    await bot.add_cog(AbsencesCog(bot))
