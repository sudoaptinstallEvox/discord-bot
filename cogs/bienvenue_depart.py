## By j6hf - bienvenue_depart.py
## Pas de betises avec mon bot

import os
import logging
import discord
from core import ui
from discord.ext import commands

from core.chemins import ROOT
from core.langue import LANGUES, catalogue, t
from core.stockage import arrivee_depart_config, sauvegarder_json, ARRIVEE_DEPART_FILE


LOGGER = logging.getLogger("mybot.bienvenue_depart")

MESSAGES_DEFAUT = {
    "arrivee": "Salut {user}, sur {server} !",
    "depart": "À très vite {user.username} ! 👋",
}
ANCIENS_MESSAGES_DEFAUT = {
    "arrivee": (
        "Bienvenue {user.name} sur {server.name} !\n\n"
        "Nous sommes désormais {member.count} grâce à toi !",
        "Welcome {user.name} to {server.name}!\n\n"
        "We now have {member.count} members thanks to you!",
    ),
    "depart": (
        "À bientôt {user.name} !\n\n"
        "Nous sommes désormais {member.count}",
        "See you soon, {user.name}!\n\n"
        "We now have {member.count} members.",
    ),
}

COULEURS_AD = {
    "vert": ("Vert", "🟢", discord.Color(0x2ECC71), (46, 204, 113)),
    "rouge": ("Rouge", "🔴", discord.Color(0xE74C3C), (231, 76, 60)),
    "argent": ("Argent", "⚪", discord.Color(0xB7BEC8), (183, 190, 200)),
    "violet": ("Violet", "🟣", discord.Color(0x963CFF), (150, 60, 255)),
    "orange": ("Orange", "🟠", discord.Color(0xF39C12), (243, 156, 18)),
    "gris": ("Gris", "⚪", discord.Color(0x747F8D), (116, 127, 141)),
    "bleu": ("Bleu", "🔵", discord.Color(0x203044), (32, 48, 68)),
}
COULEUR_CLES = {
    "vert": "green",
    "rouge": "red",
    "argent": "silver",
    "violet": "purple",
    "orange": "orange",
    "gris": "gray",
    "bleu": "blue",
}


def _cle_traduction(cle: str) -> str:
    return "join" if cle == "arrivee" else "leave"


def _message_defaut(guild_id: int, cle: str) -> str:
    traduction = f"welcome.default.{_cle_traduction(cle)}"
    message = t(guild_id, traduction)
    return MESSAGES_DEFAUT[cle] if message == traduction else message


def _est_message_defaut(message: str, cle: str) -> bool:
    traduction = f"welcome.default.{_cle_traduction(cle)}"
    for langue in LANGUES:
        valeur = catalogue(langue).get(traduction)
        if isinstance(valeur, str):
            try:
                if valeur.format() == message:
                    return True
            except (KeyError, ValueError):
                continue
    return message in (MESSAGES_DEFAUT[cle], *ANCIENS_MESSAGES_DEFAUT[cle])


def _normaliser_salon_id(valeur):
    if valeur in (None, "", 0, "0"):
        return None
    try:
        salon_id = int(str(valeur).strip())
    except (TypeError, ValueError):
        return None
    return salon_id if salon_id > 0 else None


def _normaliser_bool(valeur, defaut=False):
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)) and valeur in (0, 1):
        return bool(valeur)
    if isinstance(valeur, str):
        texte = valeur.strip().lower()
        if texte in {"1", "true", "oui", "yes", "on"}:
            return True
        if texte in {"0", "false", "non", "no", "off", ""}:
            return False
    return defaut


def get_ad_conf(guild_id: int) -> dict:

    if guild_id is None:
        return {
            cle: {"message": MESSAGES_DEFAUT[cle],
                  "message_personnalise": False, "salon_id": None,
                  "actif": False, "image": True, "image_file": None,
                  "couleur": "gris"}
            for cle in ("arrivee", "depart")
        }

    conf = arrivee_depart_config.setdefault(str(int(guild_id)), {})

    for cle in ("arrivee", "depart"):
        entree = conf.get(cle)
        if not isinstance(entree, dict):
            entree = {}
            conf[cle] = entree
        message = entree.get("message")
        personnalise = entree.get("message_personnalise")
        if not isinstance(personnalise, bool):
            personnalise = (
                isinstance(message, str)
                and _est_message_defaut(message, cle) is False
            )
        if not personnalise or not isinstance(message, str):
            message = _message_defaut(guild_id, cle)
            personnalise = False
        entree["message"] = message
        entree["message_personnalise"] = personnalise
        entree["salon_id"] = _normaliser_salon_id(entree.get("salon_id"))
        entree["actif"] = _normaliser_bool(entree.get("actif"), False)
        entree["image"] = _normaliser_bool(entree.get("image"), True)
        if "image_file" not in entree:
            entree["image_file"] = None
        if entree.get("couleur") not in COULEURS_AD:
            entree["couleur"] = "gris"

    return conf


def sauvegarder_ad_config():
    sauvegarder_json(ARRIVEE_DEPART_FILE, arrivee_depart_config)


def remplacer_placeholders(texte: str, member: discord.Member) -> str:

    return (
        texte
        .replace("{user.mention}", member.mention)
        .replace("{user.username}", member.name)
        .replace("{user}", member.mention)
        .replace("{user.name}", member.name)
        .replace("{member}", member.display_name)
        .replace("{server}", member.guild.name)
        .replace("{server.name}", member.guild.name)
        .replace("{members}", str(member.guild.member_count or 0))
        .replace("{member_count}", str(member.guild.member_count or 0))
        .replace("{member.count}", str(member.guild.member_count or 0))
        .replace("{membre}", member.mention)
        .replace("{pseudo}", member.display_name)
        .replace("{utilisateur}", str(member))
        .replace("{serveur}", member.guild.name)
        .replace("{nombre_membres}", str(member.guild.member_count))
    )


async def _image_styled(member: discord.Member, cle: str):
    moment = cle if cle in ("arrivee", "depart") else "arrivee"
    conf = get_ad_conf(member.guild.id)[cle]
    if not conf.get("image"):
        return None
    image_file = conf.get("image_file")
    if image_file:
        nom = str(image_file)
        if nom == os.path.basename(nom):
            chemin = (ROOT / "temp_v2" / str(member.guild.id)
                      / "arrivee_depart" / nom)
            if chemin.is_file():
                return discord.File(chemin, filename=chemin.name)
    try:
        from core.image_bienvenue import rendu_banniere, disponible
    except Exception:
        return None
    if not disponible():
        return None
    try:
        avatar = None
        if getattr(member, "display_avatar", None):
            avatar = await member.display_avatar.read()
    except Exception:
        avatar = None
    try:
        buf = rendu_banniere(
            avatar,
            getattr(member, "display_name", None) or member.name,
            member.guild.name,
            member.guild.member_count,
            moment=moment,
            couleur=COULEURS_AD.get(conf.get("couleur"), COULEURS_AD["gris"])[3],
            guild_id=member.guild.id,
        )
    except Exception:
        return None
    if buf is None:
        return None
    return discord.File(buf, filename=f"{moment}.png")


async def _construire_message_ad(member: discord.Member, cle: str,
                                 texte: str, couleur: discord.Color):
    fichier = await _image_styled(member, cle)
    titre = t(
        member.guild.id,
        f"welcome.title.{_cle_traduction(cle)}",
    )
    embed = ui.embed(
        titre,
        ui.habiller(texte),
        sous_titre=member.guild.name,
        couleur=couleur,
        brut=True,
        timestamp=discord.utils.utcnow(),
    )
    if member.guild.icon:
        embed.set_author(name=member.guild.name, icon_url=member.guild.icon.url)
    if fichier is not None:
        embed.set_image(url=f"attachment://{fichier.filename}")
    else:
        embed.set_thumbnail(url=member.display_avatar.url)
    return embed, fichier


async def envoyer_message_arrivee(member: discord.Member):
    await _envoyer_message_ad(member, "arrivee")


async def envoyer_message_depart(member: discord.Member):
    await _envoyer_message_ad(member, "depart")


def _couleur_configuree(conf: dict) -> discord.Color:
    return COULEURS_AD.get(
        conf.get("couleur"), COULEURS_AD["gris"])[2]


async def _envoyer_message_ad(member: discord.Member, cle: str):
    conf = get_ad_conf(member.guild.id)[cle]

    if not conf["actif"] or not conf["salon_id"] or not conf["message"]:
        return

    salon = member.guild.get_channel(int(conf["salon_id"]))

    if salon is None:
        return

    if not isinstance(salon, discord.TextChannel):
        return
    perms = salon.permissions_for(member.guild.me)
    if not perms.send_messages or not perms.embed_links:
        return

    texte = remplacer_placeholders(conf["message"], member)

    embed, fichier = await _construire_message_ad(
        member, cle, texte, _couleur_configuree(conf))

    try:
        if fichier is not None:
            await salon.send(content=member.mention, embed=embed, file=fichier)
        else:
            await salon.send(content=member.mention, embed=embed)
    except discord.Forbidden:
        LOGGER.error(
            "Permission d’envoi refusée pour l’annonce %s (serveur %s).",
            cle,
            member.guild.id,
        )
    except discord.HTTPException:
        LOGGER.exception(
            "Échec de l’envoi de l’annonce %s (serveur %s).",
            cle,
            member.guild.id,
        )


async def tester_message_ad(interaction: discord.Interaction, cle: str):

    conf = get_ad_conf(interaction.guild_id)[cle]

    if not conf["salon_id"] or not conf["message"]:
        await interaction.response.send_message(
            t(interaction.guild_id, "welcome.response.choose_before_test"),
            ephemeral=True
        )
        return

    salon = interaction.guild.get_channel(int(conf["salon_id"]))

    if salon is None:
        await interaction.response.send_message(
            t(interaction.guild_id, "welcome.response.channel_missing"),
            ephemeral=True
        )
        return

    texte = remplacer_placeholders(conf["message"], interaction.user)
    couleur = _couleur_configuree(conf)

    embed, fichier = await _construire_message_ad(
        interaction.user, cle, texte, couleur)

    try:
        if fichier is not None:
            await salon.send(content=interaction.user.mention,
                             embed=embed, file=fichier)
        else:
            await salon.send(content=interaction.user.mention, embed=embed)
    except discord.Forbidden:
        await interaction.response.send_message(
            t(interaction.guild_id, "welcome.response.no_send_permission"),
            ephemeral=True
        )
        return
    except discord.HTTPException:
        LOGGER.exception(
            "Échec du test arrivée/départ (serveur %s, système %s).",
            interaction.guild_id,
            cle,
        )
        await interaction.response.send_message(
            t(interaction.guild_id, "welcome.response.test_error"),
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        t(
            interaction.guild_id,
            "welcome.response.test_sent",
            channel=salon.mention,
        ),
        ephemeral=True
    )


class ADMessageModal(discord.ui.Modal, title="Message"):

    def __init__(self, setup_view, cle: str):

        super().__init__(
            title=t(setup_view.guild_id, "welcome.modal.title"))
        self.setup_view = setup_view
        self.cle = cle

        conf = get_ad_conf(setup_view.guild_id)[cle]

        self.message_input = discord.ui.TextInput(
            label=t(setup_view.guild_id, "welcome.modal.message"),
            style=discord.TextStyle.paragraph,
            default=conf["message"] or "",
            max_length=1000
        )
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):

        conf = get_ad_conf(self.setup_view.guild_id)
        conf[self.cle]["message"] = self.message_input.value
        conf[self.cle]["message_personnalise"] = True
        sauvegarder_ad_config()

        sous_vue = ADSousView(self.setup_view, self.cle)
        await interaction.response.edit_message(embed=sous_vue.build_embed(), view=sous_vue)


class ADSalonSelect(discord.ui.ChannelSelect):

    def __init__(self, setup_view, cle: str):
        super().__init__(
            placeholder=t(setup_view.guild_id, "welcome.select.channel"),
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            row=0
        )
        self.setup_view = setup_view
        self.cle = cle

    async def callback(self, interaction: discord.Interaction):

        conf = get_ad_conf(self.setup_view.guild_id)
        conf[self.cle]["salon_id"] = self.values[0].id
        sauvegarder_ad_config()

        sous_vue = ADSousView(self.setup_view, self.cle)
        await interaction.response.edit_message(embed=sous_vue.build_embed(), view=sous_vue)


class ADCouleurSelect(discord.ui.Select):

    def __init__(self, setup_view, cle: str):
        self.setup_view = setup_view
        self.cle = cle
        conf = get_ad_conf(setup_view.guild_id)[cle]
        super().__init__(
            placeholder=t(setup_view.guild_id, "welcome.select.color"),
            options=[
                discord.SelectOption(
                    label=t(
                        setup_view.guild_id,
                        f"welcome.color.{COULEUR_CLES[code]}",
                    ),
                    value=code, emoji=emoji,
                    default=(code == conf.get("couleur")))
                for code, (_nom, emoji, _color, _rgb) in COULEURS_AD.items()
            ],
            min_values=1, max_values=1, row=3,
        )

    async def callback(self, interaction: discord.Interaction):
        conf = get_ad_conf(self.setup_view.guild_id)[self.cle]
        conf["couleur"] = self.values[0]
        sauvegarder_ad_config()
        sous_vue = ADSousView(self.setup_view, self.cle)
        await interaction.response.edit_message(
            content=None, embed=sous_vue.build_embed(), view=sous_vue)


class ADSousView(discord.ui.View):

    def __init__(self, setup_view, cle: str):
        super().__init__(timeout=180)
        self.setup_view = setup_view
        self.cle = cle
        self.add_item(ADSalonSelect(setup_view, cle))
        self.add_item(ADCouleurSelect(setup_view, cle))
        for bouton, cle_traduction in (
            (self.message, "welcome.button.message"),
            (self.image_stylee, "welcome.button.image"),
            (self.image_personnelle, "welcome.button.custom_image"),
            (self.image_par_defaut, "welcome.button.default_image"),
            (self.toggle, "welcome.button.toggle"),
            (self.tester, "welcome.button.test"),
            (self.reinitialiser, "welcome.button.reset"),
            (self.retour, "welcome.button.back"),
        ):
            bouton.label = t(setup_view.guild_id, cle_traduction)

    def build_embed(self):

        guild_id = self.setup_view.guild_id
        conf = get_ad_conf(guild_id)[self.cle]

        salon_txt = (f"<#{conf['salon_id']}>" if conf["salon_id"]
                     else f"*{t(guild_id, 'welcome.value.undefined')}*")
        etat_txt = t(
            guild_id,
            "welcome.state.enabled" if conf["actif"] else "welcome.state.disabled",
        )
        image_txt = t(
            guild_id,
            "welcome.image.enabled" if conf.get("image")
            else "welcome.image.disabled",
        )
        image_perso = t(
            guild_id,
            "welcome.image.custom" if conf.get("image_file")
            else "welcome.image.default",
        )
        _couleur_nom, couleur_emoji, _couleur, _rgb = COULEURS_AD.get(
            conf.get("couleur"), COULEURS_AD["gris"])
        couleur_nom = t(
            guild_id,
            f"welcome.color.{COULEUR_CLES.get(conf.get('couleur'), 'purple')}",
        )
        message = conf["message"] or f"*{t(guild_id, 'welcome.value.undefined')}*"

        desc = (
            f"**{t(guild_id, 'welcome.panel.state')}:** {etat_txt}\n"
            f"**{t(guild_id, 'welcome.panel.channel')}:** {salon_txt}\n"
            f"**{t(guild_id, 'welcome.panel.message')}:** {message}\n"
            f"**{t(guild_id, 'welcome.panel.color')}:** "
            f"{couleur_emoji} {couleur_nom}\n"
            f"**{t(guild_id, 'welcome.panel.image')}:** {image_txt}\n\n"
            f"**{t(guild_id, 'welcome.panel.visual')}:** {image_perso}\n\n"
            f"**{t(guild_id, 'welcome.placeholders.title')}:**\n"
            f"{t(guild_id, 'welcome.placeholders.description')}\n"
            f"{t(guild_id, 'welcome.placeholders.legacy')}\n\n"
            f"*{t(guild_id, 'welcome.banner.description')}*"
        )

        return ui.embed(
            f"{t(guild_id, 'welcome.panel.title')} — "
            f"{t(guild_id, f'welcome.button.{_cle_traduction(self.cle)}')}",
            desc,
            color=_couleur_configuree(conf),
            brut=True,
        )

    @discord.ui.button(label="Message", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=1)
    async def message(self, interaction, button):
        await interaction.response.send_modal(ADMessageModal(self.setup_view, self.cle))

    @discord.ui.button(label="Image MonBot", emoji=ui.icone("mail_plus"),
                       style=discord.ButtonStyle.primary, row=1)
    async def image_stylee(self, interaction, button):
        conf = get_ad_conf(self.setup_view.guild_id)[self.cle]
        conf["image"] = not conf.get("image")
        sauvegarder_ad_config()

        reponse = t(
            self.setup_view.guild_id,
            "welcome.response.image_enabled" if conf["image"]
            else "welcome.response.image_disabled",
        )
        await interaction.response.edit_message(
            content=reponse,
            embed=self.build_embed(), view=self)

    @discord.ui.button(label="Image personnelle", emoji=ui.icone("file_text"),
                       style=discord.ButtonStyle.primary, row=2)
    async def image_personnelle(self, interaction, button):
        from cogs.premium import premium_editeur_autorise

        if not premium_editeur_autorise(
            self.setup_view.guild_id,
            interaction.user.id,
        ):
            await interaction.response.send_message(
                "⛔ L’image personnalisée est réservée au compte Premium lié à ce serveur.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            t(self.setup_view.guild_id, "welcome.response.image_prompt"),
            ephemeral=True)

        def verifier(message):
            return (message.author.id == interaction.user.id
                    and message.channel.id == interaction.channel.id
                    and bool(message.attachments))

        try:
            message = await interaction.client.wait_for(
                "message", timeout=60, check=verifier)
        except TimeoutError:
            await interaction.followup.send(
                t(self.setup_view.guild_id, "welcome.response.image_timeout"),
                ephemeral=True,
            )
            return

        piece = message.attachments[0]
        extension = os.path.splitext(piece.filename)[1].lower()
        if extension not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            await interaction.followup.send(
                t(self.setup_view.guild_id, "welcome.response.image_invalid_type"),
                ephemeral=True)
            return
        if piece.size > 10 * 1024 * 1024:
            await interaction.followup.send(
                t(self.setup_view.guild_id, "welcome.response.image_too_large"),
                ephemeral=True)
            return

        from core.image_bienvenue import optimiser_image_personnalisee

        try:
            original = await piece.read()
            if len(original) > 10 * 1024 * 1024:
                await interaction.followup.send(
                    t(self.setup_view.guild_id, "welcome.response.image_too_large"),
                    ephemeral=True)
                return
            contenu = optimiser_image_personnalisee(original)
        except (RuntimeError, ValueError):
            await interaction.followup.send(
                "L’image est invalide ou trop lourde après optimisation (limite : 1 Mo).",
                ephemeral=True,
            )
            return
        except discord.HTTPException:
            LOGGER.exception(
                "Lecture de l’image d’accueil impossible (serveur %s).",
                self.setup_view.guild_id,
            )
            await interaction.followup.send(
                t(self.setup_view.guild_id, "welcome.response.image_save_error"),
                ephemeral=True)
            return

        dossier = (ROOT / "temp_v2" / str(self.setup_view.guild_id)
                   / "arrivee_depart")
        nom = f"{self.setup_view.guild_id}_{self.cle}_{os.urandom(4).hex()}.webp"
        chemin = dossier / nom
        temporaire = dossier / f"{nom}.tmp"
        conf = get_ad_conf(self.setup_view.guild_id)[self.cle]
        ancien = conf.get("image_file")
        try:
            dossier.mkdir(parents=True, exist_ok=True)
            temporaire.write_bytes(contenu)
            os.replace(temporaire, chemin)
            conf["image_file"] = nom
            conf["image"] = True
            sauvegarder_ad_config()
        except (OSError, ValueError):
            conf["image_file"] = ancien
            LOGGER.exception(
                "Échec de sauvegarde de l’image d’accueil (serveur %s).",
                self.setup_view.guild_id,
            )
            try:
                chemin.unlink(missing_ok=True)
                temporaire.unlink(missing_ok=True)
            except OSError:
                LOGGER.exception(
                    "Nettoyage de l’image d’accueil impossible (serveur %s).",
                    self.setup_view.guild_id,
                )
            await interaction.followup.send(
                t(self.setup_view.guild_id, "welcome.response.image_save_error"),
                ephemeral=True)
            return

        if ancien and ancien != nom:
            ancien_nom = str(ancien)
            if ancien_nom == os.path.basename(ancien_nom):
                ancien_chemin = dossier / ancien_nom
                try:
                    ancien_chemin.unlink(missing_ok=True)
                except OSError:
                    LOGGER.exception(
                        "Impossible de remplacer l’ancienne image d’accueil (serveur %s).",
                        self.setup_view.guild_id,
                    )
        message_resultat = t(
            self.setup_view.guild_id, "welcome.response.image_saved")
        try:
            await message.delete()
        except discord.HTTPException:
            LOGGER.exception(
                "Impossible de supprimer le message contenant l’image (serveur %s).",
                self.setup_view.guild_id,
            )
            message_resultat += " " + t(
                self.setup_view.guild_id,
                "welcome.response.image_delete_failed",
            )

        try:
            await interaction.message.edit(embed=self.build_embed(), view=self)
        except discord.HTTPException:
            LOGGER.exception(
                "Impossible d’actualiser le panneau arrivée/départ (serveur %s).",
                self.setup_view.guild_id,
            )
            message_resultat += " " + t(
                self.setup_view.guild_id,
                "welcome.response.panel_update_failed",
            )
        await interaction.followup.send(message_resultat, ephemeral=True)

    @discord.ui.button(label="Image MonBot par défaut", emoji=ui.icone("refresh"),
                       style=discord.ButtonStyle.gray, row=2)
    async def image_par_defaut(self, interaction, button):
        conf = get_ad_conf(self.setup_view.guild_id)[self.cle]
        ancien = conf.get("image_file")
        conf["image_file"] = None
        conf["image"] = True
        sauvegarder_ad_config()
        if ancien:
            ancien_nom = str(ancien)
            if ancien_nom == os.path.basename(ancien_nom):
                chemin = (ROOT / "temp_v2" / str(self.setup_view.guild_id)
                          / "arrivee_depart" / ancien_nom)
                try:
                    chemin.unlink(missing_ok=True)
                except OSError:
                    LOGGER.exception(
                        "Impossible de supprimer l’ancienne image d’accueil (serveur %s).",
                        self.setup_view.guild_id,
                    )
        await interaction.response.edit_message(
            content=t(
                self.setup_view.guild_id,
                "welcome.response.default_image_enabled",
            ),
            embed=self.build_embed(), view=self)

    @discord.ui.button(label="Activer / Désactiver", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=1)
    async def toggle(self, interaction, button):

        conf = get_ad_conf(self.setup_view.guild_id)[self.cle]

        if not conf["actif"] and (not conf["salon_id"] or not conf["message"]):
            await interaction.response.send_message(
                t(self.setup_view.guild_id, "welcome.response.choose_before_enable"),
                ephemeral=True
            )
            return

        conf["actif"] = not conf["actif"]
        sauvegarder_ad_config()

        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Tester", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=1)
    async def tester(self, interaction, button):
        await tester_message_ad(interaction, self.cle)

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=2)
    async def reinitialiser(self, interaction, button):

        conf = get_ad_conf(self.setup_view.guild_id)
        conf[self.cle] = {"message": None, "salon_id": None,
                          "message_personnalise": False,
                          "actif": False, "image": True, "image_file": None}
        sauvegarder_ad_config()

        await interaction.response.edit_message(
            content=t(self.setup_view.guild_id, "welcome.response.reset"),
            embed=self.build_embed(),
            view=self
        )

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=2)
    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=self.setup_view.build_embed(),
            view=self.setup_view
        )


class ADSetupView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.systeme_arrivee.label = t(guild_id, "welcome.button.join")
        self.systeme_depart.label = t(guild_id, "welcome.button.leave")

    def build_embed(self):

        conf = get_ad_conf(self.guild_id)

        lignes = []
        for cle in ("arrivee", "depart"):
            c = conf[cle]
            etat = t(
                self.guild_id,
                "welcome.state.enabled" if c["actif"]
                else "welcome.state.disabled",
            )
            salon = (
                f"<#{c['salon_id']}>" if c["salon_id"]
                else f"*{t(self.guild_id, 'welcome.value.undefined')}*"
            )
            lignes.append(
                f"**{t(self.guild_id, f'welcome.button.{_cle_traduction(cle)}')}** "
                f"— {etat} — {t(self.guild_id, 'welcome.panel.channel')}: {salon}"
            )

        return ui.embed(
            title=t(self.guild_id, "welcome.panel.title"),
            description="\n".join(lignes),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Système arrivée", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def systeme_arrivee(self, interaction, button):
        sous_vue = ADSousView(self, "arrivee")
        await interaction.response.edit_message(content=None, embed=sous_vue.build_embed(), view=sous_vue)

    @discord.ui.button(label="Système départ", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=0)
    async def systeme_depart(self, interaction, button):
        sous_vue = ADSousView(self, "depart")
        await interaction.response.edit_message(content=None, embed=sous_vue.build_embed(), view=sous_vue)


async def config_arrivee_depart(interaction: discord.Interaction):

    view = ADSetupView(interaction.guild_id)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


class ArriveeDepartCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        await envoyer_message_arrivee(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if member.bot:
            return
        await envoyer_message_depart(member)


async def setup(bot):
    await bot.add_cog(ArriveeDepartCog(bot))
