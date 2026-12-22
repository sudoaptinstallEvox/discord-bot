## By j6hf - prise_de_service.py
## Pas de betises avec mon bot

import asyncio

import discord
from core import ui
from discord import app_commands
from discord.ext import commands, tasks

from core.stockage import prise_service_data, sauvegarder_json, PRISE_SERVICE_FILE
from core.groupes_slash import prise_group
from core.erreurs import gerer_erreur_permission


def get_ps_conf(guild_id: int) -> dict:

    conf = prise_service_data.setdefault(str(guild_id), {})

    conf.setdefault("salon_id", None)
    conf.setdefault("message_id", None)
    conf.setdefault("membres", {})
    conf.setdefault("panel_titre", None)
    conf.setdefault("panel_texte", None)

    return conf


def get_membre(conf: dict, user_id: int, nom: str = "?") -> dict:

    m = conf["membres"].setdefault(str(user_id), {})

    m.setdefault("nom", nom)
    m.setdefault("etat", "hors_service")
    m.setdefault("depuis", None)
    m.setdefault("total", 0)

    return m


def sauvegarder_ps():
    sauvegarder_json(PRISE_SERVICE_FILE, prise_service_data)


def now_ts() -> float:
    return discord.utils.utcnow().timestamp()


def format_duree(secondes) -> str:

    secondes = int(max(secondes, 0))
    heures = secondes // 3600
    minutes = (secondes % 3600) // 60

    return f"{heures}h {minutes:02d}min"


def temps_service_actuel(m: dict) -> float:
    if m["etat"] == "en_service" and m["depuis"]:
        return now_ts() - m["depuis"]

    return 0


def temps_pause_actuel(m: dict) -> float:
    if m["etat"] == "en_pause" and m["depuis"]:
        return now_ts() - m["depuis"]

    return 0


def temps_total_cumule(m: dict) -> float:
    return m["total"] + temps_service_actuel(m)


def build_panel_embed(guild: discord.Guild, conf: dict) -> discord.Embed:

    en_service = []
    en_pause = []

    for uid, m in conf.get("membres", {}).items():
        if not isinstance(m, dict):
            continue
        if m.get("etat") == "en_service":
            en_service.append((uid, m))
        elif m.get("etat") == "en_pause":
            en_pause.append((uid, m))

    en_service.sort(key=lambda couple: temps_service_actuel(couple[1]), reverse=True)
    en_pause.sort(key=lambda couple: temps_pause_actuel(couple[1]), reverse=True)

    def nom_affichage(uid, m):
        try:
            membre = guild.get_member(int(uid))
        except Exception:
            membre = None
        return membre.mention if membre else f"**{m.get('nom', '?')}**"

    def _depuis(m) -> int:
        try:
            return int(m.get("depuis") or 0)
        except (TypeError, ValueError):
            return 0

    lignes_service = [
        f"🟢 {nom_affichage(uid, m)} — en service depuis <t:{_depuis(m)}:R>"
        for uid, m in en_service if _depuis(m) > 0
    ] or [f"🟢 {nom_affichage(uid, m)} — en service" for uid, m in en_service if _depuis(m) <= 0]

    desc = f"**👥 Utilisateurs en service ({len(en_service)})**\n"
    desc += "\n".join(lignes_service) if lignes_service else "*Personne sur le terrain actuellement.*"

    lignes_pause = [
        f"🟡 {nom_affichage(uid, m)} — en pause depuis <t:{_depuis(m)}:R>"
        for uid, m in en_pause if _depuis(m) > 0
    ] or [f"🟡 {nom_affichage(uid, m)} — en pause" for uid, m in en_pause if _depuis(m) <= 0]

    desc += f"\n\n**⏸️ En pause ({len(en_pause)})**\n"
    desc += "\n".join(lignes_pause) if lignes_pause else "*Personne en pause actuellement.*"

    titre = (conf.get("panel_titre") or "").strip() or "Prise de service"
    intro = (conf.get("panel_texte") or "").strip()
    if intro:
        desc = f"{intro}\n\n{desc}"

    embed = ui.embed(
        title=titre,
        description=desc,
        color=ui.SUCCES if en_service else ui.VIOLET_PROFOND,
        brut=True,
    )
    embed.set_footer(text="Utilisez les boutons ci-dessous pour démarrer, mettre en pause ou terminer votre service.")

    return embed


async def demarrer_callback(interaction: discord.Interaction):

    conf = get_ps_conf(interaction.guild_id)
    m = get_membre(conf, interaction.user.id, interaction.user.display_name)

    if m["etat"] != "hors_service":
        await interaction.response.send_message("Vous êtes déjà en service ou en pause.", ephemeral=True)
        return

    m["etat"] = "en_service"
    m["depuis"] = now_ts()
    m["nom"] = interaction.user.display_name
    sauvegarder_ps()

    await interaction.response.edit_message(embed=build_panel_embed(interaction.guild, conf), view=build_panel_view())
    await interaction.followup.send("Service démarré.", ephemeral=True)


async def pause_callback(interaction: discord.Interaction):

    conf = get_ps_conf(interaction.guild_id)
    m = get_membre(conf, interaction.user.id, interaction.user.display_name)

    if m["etat"] == "hors_service":
        await interaction.response.send_message("Vous n'êtes pas en service.", ephemeral=True)
        return

    if m["etat"] == "en_service":
        m["total"] += now_ts() - m["depuis"]
        m["etat"] = "en_pause"
        m["depuis"] = now_ts()
        message = "Pause en cours."
    else:
        m["etat"] = "en_service"
        m["depuis"] = now_ts()
        message = "Service repris."

    m["nom"] = interaction.user.display_name
    sauvegarder_ps()

    await interaction.response.edit_message(embed=build_panel_embed(interaction.guild, conf), view=build_panel_view())
    await interaction.followup.send(message, ephemeral=True)


async def terminer_callback(interaction: discord.Interaction):

    conf = get_ps_conf(interaction.guild_id)
    m = get_membre(conf, interaction.user.id, interaction.user.display_name)

    if m["etat"] == "hors_service":
        await interaction.response.send_message("Vous n'êtes pas en service.", ephemeral=True)
        return

    if m["etat"] == "en_service":
        m["total"] += now_ts() - m["depuis"]

    m["etat"] = "hors_service"
    m["depuis"] = None
    m["nom"] = interaction.user.display_name
    sauvegarder_ps()

    await interaction.response.edit_message(embed=build_panel_embed(interaction.guild, conf), view=build_panel_view())
    await interaction.followup.send(
        f"Service terminé. Temps total cumulé : **{format_duree(m['total'])}**.",
        ephemeral=True
    )


async def stats_callback(interaction: discord.Interaction):

    conf = get_ps_conf(interaction.guild_id)
    m = conf["membres"].get(str(interaction.user.id))

    if not m:
        await interaction.response.send_message("Vous n'avez jamais pris de service.", ephemeral=True)
        return

    if m["etat"] == "en_service":
        etat_txt = f"🟢 En service depuis {format_duree(temps_service_actuel(m))}"
    elif m["etat"] == "en_pause":
        etat_txt = f"🟡 En pause depuis {format_duree(temps_pause_actuel(m))}"
    else:
        etat_txt = "⚪ Hors service"

    embed = ui.embed(title="Mes statistiques — Prise de service", color=ui.VIOLET)
    embed.add_field(name=ui.champ("État actuel"), value=etat_txt, inline=False)
    embed.add_field(name=ui.champ("Temps de service cumulé"), value=format_duree(temps_total_cumule(m)), inline=False)

    await interaction.response.send_message(embed=embed, ephemeral=True)


async def classement_callback(interaction: discord.Interaction):

    conf = get_ps_conf(interaction.guild_id)

    classement = [
        (uid, m) for uid, m in conf["membres"].items() if temps_total_cumule(m) > 0
    ]
    classement.sort(key=lambda couple: temps_total_cumule(couple[1]), reverse=True)

    if not classement:
        await interaction.response.send_message(
            "Personne n'a encore de temps de service enregistré.",
            ephemeral=True
        )
        return

    medailles = ["🥇", "🥈", "🥉"]
    lignes = []

    for i, (uid, m) in enumerate(classement[:20]):
        membre = interaction.guild.get_member(int(uid))
        nom = membre.mention if membre else f"**{m.get('nom', '?')}**"
        prefixe = medailles[i] if i < 3 else f"**{i + 1}.**"
        lignes.append(f"{prefixe} {nom} — {format_duree(temps_total_cumule(m))}")

    embed = ui.embed(
        title="Classement — Prise de service",
        description="\n".join(lignes),
        color=ui.VIOLET
    )
    embed.set_footer(text="Ce message se supprime automatiquement après 45 secondes.")

    await interaction.response.send_message(embed=embed)

    async def _auto_suppression():
        await asyncio.sleep(45)
        try:
            await interaction.delete_original_response()
        except Exception:
            pass

    asyncio.create_task(_auto_suppression())


def build_panel_view() -> discord.ui.View:

    view = discord.ui.View(timeout=None)

    demarrer_btn = discord.ui.Button(label="Démarrer le service", emoji=ui.icone("check"), style=discord.ButtonStyle.green, custom_id="ps_demarrer")
    pause_btn = discord.ui.Button(label="Pause / Reprendre", emoji=ui.icone("clock"), style=discord.ButtonStyle.blurple, custom_id="ps_pause")
    terminer_btn = discord.ui.Button(label="Terminer le service", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, custom_id="ps_terminer")
    stats_btn = discord.ui.Button(label="Mes stats", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, custom_id="ps_stats", row=1)
    classement_btn = discord.ui.Button(label="Classement", emoji=ui.icone("trophy"), style=discord.ButtonStyle.gray, custom_id="ps_classement", row=1)

    demarrer_btn.callback = demarrer_callback
    pause_btn.callback = pause_callback
    terminer_btn.callback = terminer_callback
    stats_btn.callback = stats_callback
    classement_btn.callback = classement_callback

    for bouton in (demarrer_btn, pause_btn, terminer_btn, stats_btn, classement_btn):
        view.add_item(bouton)

    return view


class PriseServiceSalonSelect(discord.ui.ChannelSelect):

    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez le salon où déployer le panel",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        salon = interaction.guild.get_channel(self.values[0].id)

        if salon is None:
            await interaction.response.send_message("Salon introuvable.", ephemeral=True)
            return

        conf = get_ps_conf(self.setup_view.guild_id)

        try:
            message = await salon.send(embed=build_panel_embed(interaction.guild, conf), view=build_panel_view())
        except discord.Forbidden:
            await interaction.response.send_message(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True
            )
            return

        conf["salon_id"] = salon.id
        conf["message_id"] = message.id
        sauvegarder_ps()

        await interaction.response.edit_message(
            content=f"Panel déployé dans {salon.mention}.",
            embed=self.setup_view.build_embed(),
            view=self.setup_view
        )


class PriseServiceDeployView(discord.ui.View):

    def __init__(self, setup_view):
        super().__init__(timeout=180)
        self.setup_view = setup_view
        self.add_item(PriseServiceSalonSelect(setup_view))

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, embed=self.setup_view.build_embed(), view=self.setup_view
        )


class PriseServiceResetConfirmView(discord.ui.View):

    def __init__(self, setup_view):
        super().__init__(timeout=60)
        self.setup_view = setup_view

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red, row=0)
    async def confirmer(self, interaction, button):

        guild_id = self.setup_view.guild_id
        ancienne_conf = get_ps_conf(guild_id)
        ancien_salon_id = ancienne_conf.get("salon_id")
        ancien_message_id = ancienne_conf.get("message_id")

        prise_service_data[str(guild_id)] = {"salon_id": None, "message_id": None, "membres": {}}
        sauvegarder_ps()

        if ancien_salon_id and ancien_message_id:
            salon = interaction.guild.get_channel(ancien_salon_id)
            if salon is not None:
                try:
                    ancien_message = await salon.fetch_message(ancien_message_id)
                    await ancien_message.edit(
                        content="Ce panel a été réinitialisé, il n'est plus actif.",
                        embed=None,
                        view=None
                    )
                except Exception:
                    pass

        await interaction.response.edit_message(
            content="Toutes les données de prise de service ont été réinitialisées.",
            embed=self.setup_view.build_embed(),
            view=self.setup_view
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=0)
    async def annuler(self, interaction, button):
        await interaction.response.edit_message(
            content=None, embed=self.setup_view.build_embed(), view=self.setup_view
        )


class PriseServiceTexteModal(discord.ui.Modal, title="Texte du panel"):
    def __init__(self, guild_id: int):
        super().__init__()
        conf = get_ps_conf(guild_id)
        self.titre_input = discord.ui.TextInput(label="Titre du panel", default=conf.get("panel_titre") or "",
                                                required=False, max_length=100)
        self.texte_input = discord.ui.TextInput(label="Texte d'intro (facultatif)", default=conf.get("panel_texte") or "",
                                                required=False, style=discord.TextStyle.paragraph,
                                                max_length=1000)
        self.add_item(self.titre_input)
        self.add_item(self.texte_input)
        self.guild_id = guild_id

    async def on_submit(self, interaction: discord.Interaction):
        conf = get_ps_conf(self.guild_id)
        conf["panel_titre"] = self.titre_input.value.strip() or None
        conf["panel_texte"] = self.texte_input.value.strip() or None
        sauvegarder_ps()
        try:
            await actualiser_panel(interaction.guild)
            note = " Texte enregistré et panel mis à jour."
        except Exception:
            note = " Texte enregistré."
        view = PriseServiceSetupView(self.guild_id)
        await interaction.response.edit_message(content=note.strip(), embed=view.build_embed(), view=view)


async def actualiser_panel(guild: discord.Guild) -> bool:
    try:
        conf = get_ps_conf(guild.id)
        if not conf.get("message_id"):
            return False
        salon = guild.get_channel(int(conf.get("salon_id") or 0))
        if not isinstance(salon, discord.TextChannel):
            return False
        msg = await salon.fetch_message(int(conf["message_id"]))
        await msg.edit(embed=build_panel_embed(guild, conf), view=build_panel_view())
        return True
    except Exception:
        return False


class PriseServiceSetupView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    def build_embed(self):

        conf = get_ps_conf(self.guild_id)
        salon_txt = f"<#{conf['salon_id']}>" if conf["salon_id"] else "*non défini*"
        texte_txt = "personnalisé" if conf.get("panel_titre") or conf.get("panel_texte") else "par défaut"

        return ui.embed(
            title="Configuration — Prise de service",
            description=(
                f"**Salon du panel :** {salon_txt}\n"
                f"**Membres suivis :** {len(conf['membres'])}\n"
                f"**Texte du panel :** {texte_txt}\n\n"
                "Déploie le panel public pour que les membres puissent "
                "démarrer, mettre en pause ou terminer leur service."
            ),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Déployer le panel", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def deployer(self, interaction, button):

        view = PriseServiceDeployView(self)
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed(
                title="Déployer le panel",
                description="Veuillez sélectionner le salon où envoyer le panel de prise de service.",
                color=ui.VIOLET
            ),
            view=view
        )

    @discord.ui.button(label="Texte du panel", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=0)
    async def texte(self, interaction, button):
        await interaction.response.send_modal(PriseServiceTexteModal(self.guild_id))

    @discord.ui.button(label="Aperçu", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=1)
    async def apercu(self, interaction, button):
        conf = get_ps_conf(self.guild_id)
        try:
            await interaction.response.send_message(embed=build_panel_embed(interaction.guild, conf),
                                                    ephemeral=True)
        except Exception:
            pass

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=1)
    async def reinitialiser(self, interaction, button):

        await interaction.response.edit_message(
            content=None,
            embed=ui.embed(
                title="Réinitialiser la prise de service",
                description=(
                    "Cela supprime **toutes** les données de prise de service "
                    "(temps cumulés de tous les membres) et désactive le panel "
                    "actuellement déployé. Confirmer ?"
                ),
                color=ui.ERREUR
            ),
            view=PriseServiceResetConfirmView(self)
        )


@prise_group.command(
    name="stop",
    description="Forcer l'arrêt du service d'un membre (admin)"
)
@app_commands.describe(membre="Le membre dont il faut arrêter le service")
async def prise_service_stop(interaction: discord.Interaction, membre: discord.Member):

    conf = get_ps_conf(interaction.guild_id)
    m = conf["membres"].get(str(membre.id))

    if not m or m["etat"] == "hors_service":
        await interaction.response.send_message(
            f"{membre.mention} n'est pas en service actuellement.",
            ephemeral=True
        )
        return

    etait_en_pause = m["etat"] == "en_pause"

    if m["etat"] == "en_service":
        m["total"] += now_ts() - m["depuis"]

    m["etat"] = "hors_service"
    m["depuis"] = None
    sauvegarder_ps()

    salon_id = conf.get("salon_id")
    message_id = conf.get("message_id")

    if salon_id and message_id:
        salon = interaction.guild.get_channel(salon_id)
        if salon is not None:
            try:
                message = await salon.fetch_message(message_id)
                await message.edit(embed=build_panel_embed(interaction.guild, conf))
            except Exception:
                pass

    await interaction.response.send_message(
        f"Service de {membre.mention} arrêté de force "
        f"(précédemment {'en pause' if etait_en_pause else 'en service'}). "
        f"Temps total cumulé : **{format_duree(m['total'])}**.",
        ephemeral=True
    )


prise_service_stop.error(gerer_erreur_permission)


async def prise_service_setup(interaction: discord.Interaction):

    view = PriseServiceSetupView(interaction.guild_id)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


class PriseServiceCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(build_panel_view())
        self.rafraichir_panels.start()

    def cog_unload(self):
        self.rafraichir_panels.cancel()

    @tasks.loop(minutes=2)
    async def rafraichir_panels(self):

        for guild_id_str, conf in list(prise_service_data.items()):

            salon_id = conf.get("salon_id")
            message_id = conf.get("message_id")

            if not salon_id or not message_id:
                continue

            guild = self.bot.get_guild(int(guild_id_str))
            if guild is None:
                continue

            salon = guild.get_channel(salon_id)
            if salon is None:
                continue

            try:
                message = await salon.fetch_message(message_id)
                await message.edit(embed=build_panel_embed(guild, conf))
            except Exception:
                pass

    @rafraichir_panels.before_loop
    async def before_rafraichir_panels(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(PriseServiceCog(bot))
