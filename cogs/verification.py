## By j6hf - verification.py
## Pas de betises avec mon bot

import io
import random
import secrets
import time
import uuid

import discord
from core import ui
from discord.ext import commands, tasks

from core.stockage import verification_config, sauvegarder_json, VERIFICATION_FILE
from core.erreurs import message_erreur
from core.langue import langue_serveur

try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_DISPONIBLE = True
except ImportError:
    PIL_DISPONIBLE = False

ALPHABET_CAPTCHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

TITRE_DEFAUT = "Vérification"
DESCRIPTION_DEFAUT = (
    "Bienvenue sur le serveur.\n\n"
    "Afin d'accéder à l'intégralité du serveur, "
    "vous devez effectuer une vérification.\n\n"
    "Cliquez sur le bouton ci-dessous pour commencer."
)

LONGUEUR_MIN, LONGUEUR_MAX = 3, 8
TENTATIVES_MIN, TENTATIVES_MAX = 1, 10
DELAI_MIN, DELAI_MAX = 1, 15
COOLDOWN_MIN, COOLDOWN_MAX = 0, 300

MAX_SESSIONS = 2000


def get_verif_conf(guild_id: int) -> dict:

    conf = verification_config.setdefault(str(guild_id), {})
    conf.setdefault("actif", False)
    conf.setdefault("salon_id", None)
    conf.setdefault("message_id", None)
    conf.setdefault("titre", TITRE_DEFAUT)
    conf.setdefault("description", DESCRIPTION_DEFAUT)
    conf.setdefault("roles_ajout", [])
    conf.setdefault("roles_retrait", [])
    conf.setdefault("roles_non_verifies", [])
    conf.setdefault("verification_arrivee", False)
    conf.setdefault("captcha_actif", True)
    conf.setdefault("longueur", 6)
    conf.setdefault("tentatives_max", 3)
    conf.setdefault("delai_minutes", 5)
    conf.setdefault("cooldown_secondes", 30)
    conf.setdefault("captcha_salon_actif", False)
    conf.setdefault("captcha_categorie_id", None)
    conf.setdefault("captcha_anti_double_compte", False)
    conf.setdefault("captcha_liens", {})
    return conf


def sauvegarder_verif():
    sauvegarder_json(VERIFICATION_FILE, verification_config)


def reset_verif_config(guild_id: int) -> dict:
    verification_config[str(guild_id)] = {
        "actif": False,
        "salon_id": None,
        "message_id": None,
        "titre": TITRE_DEFAUT,
        "description": DESCRIPTION_DEFAUT,
        "roles_ajout": [],
        "roles_retrait": [],
        "roles_non_verifies": [],
        "verification_arrivee": False,
        "captcha_actif": True,
        "longueur": 6,
        "tentatives_max": 3,
        "delai_minutes": 5,
        "cooldown_secondes": 30,
        "captcha_salon_actif": False,
        "captcha_categorie_id": None,
        "captcha_anti_double_compte": False,
        "captcha_liens": {},
    }
    sauvegarder_verif()
    return verification_config[str(guild_id)]


_sessions = {}
_cooldowns = {}


def _purger_sessions():
    maintenant = time.time()
    for cle, sess in list(_sessions.items()):
        if sess.get("expires_at", 0) <= maintenant:
            del _sessions[cle]
    while len(_sessions) > MAX_SESSIONS:
        plus_vieille = min(_sessions.items(), key=lambda kv: kv[1].get("created_at", 0))[0]
        del _sessions[plus_vieille]
    for cle in [k for k, t in _cooldowns.items() if maintenant - t > 86400]:
        del _cooldowns[cle]


def generer_code(longueur: int) -> str:
    longueur = max(LONGUEUR_MIN, min(LONGUEUR_MAX, int(longueur)))
    return "".join(secrets.choice(ALPHABET_CAPTCHA) for _ in range(longueur))


def _charger_police(taille: int):
    for nom in ("DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(nom, taille)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=taille)
    except Exception:
        return ImageFont.load_default()


def generer_image_captcha(code: str) -> io.BytesIO:
    if not PIL_DISPONIBLE:
        raise RuntimeError("Pillow n'est pas installé (ajoutez pillow à requirements.txt).")

    n = len(code)
    largeur = 40 + n * 44
    hauteur = 110

    fond = (235, 238, 245)
    image = Image.new("RGB", (largeur, hauteur), fond)
    dessin = ImageDraw.Draw(image)

    for _ in range(4):
        x1, y1 = random.randint(0, largeur), random.randint(0, hauteur)
        x2, y2 = random.randint(0, largeur), random.randint(0, hauteur)
        dessin.line(
            [(x1, y1), (x2, y2)],
            fill=(random.randint(150, 200), random.randint(150, 200), random.randint(150, 200)),
            width=random.randint(1, 2),
        )

    for _ in range(160):
        dessin.point(
            (random.randint(0, largeur - 1), random.randint(0, hauteur - 1)),
            fill=(random.randint(120, 190), random.randint(120, 190), random.randint(120, 190)),
        )

    for _ in range(2):
        x1, y1 = random.randint(0, largeur), random.randint(0, hauteur)
        x2, y2 = random.randint(0, largeur), random.randint(0, hauteur)
        dessin.line([(x1, y1), (x2, y2)], fill=(90, 100, 160), width=1)

    x = 20
    for caractere in code:
        taille = random.randint(40, 46)
        police = _charger_police(taille)
        calque = Image.new("RGBA", (44, 70), (0, 0, 0, 0))
        d = ImageDraw.Draw(calque)
        limites = d.textbbox((0, 0), caractere, font=police)
        largeur_texte = limites[2] - limites[0]
        hauteur_texte = limites[3] - limites[1]
        d.text(
            ((44 - largeur_texte) / 2 - limites[0], (70 - hauteur_texte) / 2 - limites[1]),
            caractere,
            font=police,
            fill=(
                random.randint(20, 55),
                random.randint(25, 65),
                random.randint(70, 125),
            ),
        )
        calque = calque.rotate(random.randint(-6, 6), resample=Image.BICUBIC)
        y = random.randint(14, 24)
        image.paste(calque, (x, y), calque)
        x += 44

    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    tampon.seek(0)
    return tampon


def creer_session(guild_id: int, user_id: int, conf: dict):
    _purger_sessions()
    maintenant = time.time()

    cooldown = max(COOLDOWN_MIN, min(COOLDOWN_MAX, int(conf.get("cooldown_secondes", 30))))
    dernier = _cooldowns.get((guild_id, user_id), 0)
    restant = dernier + cooldown - maintenant
    if restant > 0:
        return None, int(restant) + 1

    code = generer_code(conf.get("longueur", 6))
    delai = max(DELAI_MIN, min(DELAI_MAX, int(conf.get("delai_minutes", 5))))
    session = {
        "code": code,
        "created_at": maintenant,
        "expires_at": maintenant + delai * 60,
        "tentatives": 0,
    }
    _sessions[(guild_id, user_id)] = session
    _cooldowns[(guild_id, user_id)] = maintenant
    return session, 0


def session_valide(guild_id: int, user_id: int):
    session = _sessions.get((guild_id, user_id))
    if session is None:
        return None
    if session.get("expires_at", 0) <= time.time():
        _sessions.pop((guild_id, user_id), None)
        return None
    return session


def invalider_session(guild_id: int, user_id: int):
    _sessions.pop((guild_id, user_id), None)


def est_verifie(membre: discord.Member, conf: dict) -> bool:
    ajouts = [r for r in conf.get("roles_ajout", []) if isinstance(r, int)]
    if not ajouts:
        return False
    roles_membre = {r.id for r in getattr(membre, "roles", [])}
    return any(rid in roles_membre for rid in ajouts)


def _duree_texte(secondes: int) -> str:
    secondes = max(0, int(secondes))
    return f"{secondes // 60:02d}:{secondes % 60:02d}"


def build_public_embed(conf: dict) -> discord.Embed:

    return ui.embed(
        title=conf.get("titre") or TITRE_DEFAUT,
        description=conf.get("description") or DESCRIPTION_DEFAUT,
        color=ui.VIOLET,
    )


def build_public_view() -> discord.ui.View:

    view = discord.ui.View(timeout=None)
    bouton = discord.ui.Button(
        label="Se vérifier",
        emoji=ui.icone("shield_check"),
        style=discord.ButtonStyle.success,
        custom_id="verification_start_button",
    )
    bouton.callback = demarrer_verification
    view.add_item(bouton)
    return view


async def demarrer_verification(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            "Ouvre ce message dans le serveur pour utiliser le bouton.",
            ephemeral=True,
        )
        return

    guild = interaction.guild
    membre = interaction.user
    conf = get_verif_conf(guild.id)

    if not conf.get("actif"):
        await interaction.response.send_message(
            "La vérification n'est pas activée sur ce serveur.",
            ephemeral=True,
        )
        return

    if not isinstance(membre, discord.Member):
        await interaction.response.send_message(
            "Vérification impossible : membre introuvable.",
            ephemeral=True,
        )
        return

    if est_verifie(membre, conf):
        await interaction.response.send_message(
            "Vous êtes déjà vérifié sur ce serveur.",
            ephemeral=True,
        )
        return

    if not conf.get("captcha_actif", True):
        await interaction.response.defer(ephemeral=True)
        ok = await appliquer_roles_verifies(guild, membre, conf)
        if ok:
            await interaction.followup.send(
                "Vérification réussie.\nVous avez maintenant accès au serveur.",
                ephemeral=True,
            )
        return

    if not PIL_DISPONIBLE:
        await interaction.response.send_message(
            "Vérification temporairement indisponible (module image manquant).",
            ephemeral=True,
        )
        return

    session, attente = creer_session(guild.id, membre.id, conf)
    if session is None:
        await interaction.response.send_message(
            f"Veuillez patienter {attente} seconde(s) avant de recommencer.",
            ephemeral=True,
        )
        return

    try:
        image = generer_image_captcha(session["code"])
    except Exception:
        invalider_session(guild.id, membre.id)
        await interaction.response.send_message(
            "Impossible de générer le CAPTCHA. Veuillez réessayer.",
            ephemeral=True,
        )
        return

    fichier = discord.File(image, filename="captcha.png")
    embed = ui.embed(
        "Vérification",
        (
            "Recopiez les caractères affichés sur l'image ci-dessous.\n\n"
            f"Temps restant : **{_duree_texte(session['expires_at'] - time.time())}**\n"
            f"Tentatives restantes : **{conf.get('tentatives_max', 3)}**"
        ),
        sous_titre="MonBot",
    )
    embed.set_image(url="attachment://captcha.png")

    delai_sec = conf.get("delai_minutes", 5) * 60
    vue = SaisieCodeView(guild.id, membre.id, timeout=delai_sec)
    await interaction.response.send_message(
        embed=embed, file=fichier, view=vue, ephemeral=True
    )


class SaisieCodeView(discord.ui.View):
    def __init__(self, guild_id: int, user_id: int, timeout: float = 300):
        super().__init__(timeout=timeout)
        self.guild_id = guild_id
        self.user_id = user_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Vérification invalide.\nCette vérification ne vous appartient pas.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Entrer le code", emoji=ui.icone("check"), style=discord.ButtonStyle.primary)
    async def entrer_code(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(CodeModal(self.guild_id, self.user_id))


class CodeModal(discord.ui.Modal, title="Vérification"):
    def __init__(self, guild_id: int, user_id: int):
        super().__init__()
        self.guild_id = guild_id
        self.user_id = user_id
        self.code_input = discord.ui.TextInput(
            label="Entrez le code affiché sur l'image",
            max_length=12,
        )
        self.add_item(self.code_input)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None or interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Vérification invalide.\nCette vérification ne vous appartient pas.",
                ephemeral=True,
            )
            return

        membre = guild.get_member(self.user_id)
        if membre is None:
            invalider_session(self.guild_id, self.user_id)
            await interaction.response.send_message(
                "Vérification impossible : vous n'êtes plus sur le serveur.",
                ephemeral=True,
            )
            return

        conf = get_verif_conf(guild.id)
        if est_verifie(membre, conf):
            invalider_session(self.guild_id, self.user_id)
            await interaction.response.send_message(
                "Vous êtes déjà vérifié sur ce serveur.",
                ephemeral=True,
            )
            return

        session = session_valide(self.guild_id, self.user_id)
        if session is None:
            await interaction.response.send_message(
                "CAPTCHA expiré.\nLe temps maximum est écoulé. "
                "Veuillez recommencer une nouvelle vérification.",
                ephemeral=True,
            )
            return

        saisi = (self.code_input.value or "").strip()
        attendu = session.get("code", "")
        tentatives_max = max(TENTATIVES_MIN, min(TENTATIVES_MAX, int(conf.get("tentatives_max", 3))))

        if saisi and saisi.upper() == attendu.upper():
            invalider_session(self.guild_id, self.user_id)
            await interaction.response.defer(ephemeral=True)
            ok = await appliquer_roles_verifies(guild, membre, conf)
            if ok:
                await interaction.followup.send(
                    "Vérification réussie.\n"
                    "Votre vérification a été effectuée avec succès.\n"
                    "Vous avez maintenant accès au serveur.",
                    ephemeral=True,
                )
            return

        session["tentatives"] = session.get("tentatives", 0) + 1
        restantes = tentatives_max - session["tentatives"]

        if restantes <= 0:
            invalider_session(self.guild_id, self.user_id)
            await interaction.response.send_message(
                "Nombre maximum de tentatives atteint.\n"
                "Vous avez utilisé toutes les tentatives disponibles.\n"
                "Veuillez recommencer une nouvelle vérification.",
                ephemeral=True,
            )
            return

        session["code"] = generer_code(conf.get("longueur", 6))
        try:
            image = generer_image_captcha(session["code"])
        except Exception:
            invalider_session(self.guild_id, self.user_id)
            await interaction.response.send_message(
                "Impossible de générer un nouveau CAPTCHA. Veuillez recommencer.",
                ephemeral=True,
            )
            return

        fichier = discord.File(image, filename="captcha.png")
        embed = ui.embed(
            "Code incorrect",
            (
                "Le CAPTCHA entré est incorrect.\n\n"
                f"Tentatives restantes : **{restantes}**\n"
                "Un nouveau CAPTCHA vient d'être généré.\n\n"
                f"Temps restant : **{_duree_texte(session['expires_at'] - time.time())}**"
            ),
            sous_titre="MonBot",
            couleur=ui.ERREUR,
        )
        embed.set_image(url="attachment://captcha.png")
        delai_sec = conf.get("delai_minutes", 5) * 60
        vue = SaisieCodeView(self.guild_id, self.user_id, timeout=delai_sec)
        await interaction.response.send_message(
            embed=embed, file=fichier, view=vue, ephemeral=True
        )


async def appliquer_roles_verifies(
    guild: discord.Guild, membre: discord.Member, conf: dict
) -> bool:
    def roles_existants(ids):
        roles = [guild.get_role(rid) for rid in ids if isinstance(rid, int)]
        return [r for r in roles if r is not None]

    a_retirer = roles_existants(conf.get("roles_retrait", []))
    a_retirer += roles_existants(conf.get("roles_non_verifies", []))
    a_ajouter = roles_existants(conf.get("roles_ajout", []))

    a_retirer = [r for r in a_retirer if r in membre.roles]
    a_ajouter = [r for r in a_ajouter if r not in membre.roles]

    try:
        from cogs.permissions import role_est_privilegie
        a_ajouter = [r for r in a_ajouter if not role_est_privilegie(r)]
    except Exception:
        pass

    try:
        if a_retirer:
            await membre.remove_roles(*a_retirer, reason=f"Vérification de {membre}")
        if a_ajouter:
            await membre.add_roles(*a_ajouter, reason=f"Vérification de {membre}")
    except discord.Forbidden:
        print(f"⚠️ Vérification ({guild.name}) : permissions insuffisantes pour les rôles.")
        return False
    except discord.HTTPException as e:
        print(f"⚠️ Vérification ({guild.name}) : Discord a refusé les rôles : {e}")
        return False
    return True


class TitreMessageModal(discord.ui.Modal, title="Titre et message de vérification"):

    def __init__(self, view_parent):
        super().__init__()
        self.view_parent = view_parent
        conf = get_verif_conf(view_parent.guild_id)
        self.titre_input = discord.ui.TextInput(
            label="Titre",
            default=conf.get("titre") or "",
            max_length=256,
        )
        self.description_input = discord.ui.TextInput(
            label="Description",
            style=discord.TextStyle.paragraph,
            default=conf.get("description") or "",
            max_length=2000,
        )
        self.add_item(self.titre_input)
        self.add_item(self.description_input)

    async def on_submit(self, interaction: discord.Interaction):
        conf = get_verif_conf(self.view_parent.guild_id)
        conf["titre"] = self.titre_input.value.strip() or TITRE_DEFAUT
        conf["description"] = self.description_input.value.strip() or DESCRIPTION_DEFAUT
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view_parent.build_embed(), view=self.view_parent
        )


class CaptchaParamsModal(discord.ui.Modal, title="Paramètres du CAPTCHA"):

    def __init__(self, view_parent):
        super().__init__()
        self.view_parent = view_parent
        conf = get_verif_conf(view_parent.guild_id)
        self.longueur = discord.ui.TextInput(
            label="Longueur du code (3 à 8)",
            default=str(conf.get("longueur", 6)),
            max_length=2,
        )
        self.tentatives = discord.ui.TextInput(
            label="Tentatives maximales (1 à 10)",
            default=str(conf.get("tentatives_max", 3)),
            max_length=2,
        )
        self.delai = discord.ui.TextInput(
            label="Temps maximum en minutes (1 à 15)",
            default=str(conf.get("delai_minutes", 5)),
            max_length=2,
        )
        self.cooldown = discord.ui.TextInput(
            label="Cooldown en secondes (0 à 300)",
            default=str(conf.get("cooldown_secondes", 30)),
            max_length=3,
        )
        self.add_item(self.longueur)
        self.add_item(self.tentatives)
        self.add_item(self.delai)
        self.add_item(self.cooldown)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            longueur = int(self.longueur.value.strip())
            tentatives = int(self.tentatives.value.strip())
            delai = int(self.delai.value.strip())
            cooldown = int(self.cooldown.value.strip())
            if not (LONGUEUR_MIN <= longueur <= LONGUEUR_MAX):
                raise ValueError
            if not (TENTATIVES_MIN <= tentatives <= TENTATIVES_MAX):
                raise ValueError
            if not (DELAI_MIN <= delai <= DELAI_MAX):
                raise ValueError
            if not (COOLDOWN_MIN <= cooldown <= COOLDOWN_MAX):
                raise ValueError
        except Exception:
            await interaction.response.send_message(
                "Valeurs invalides. Bornes : longueur 3-8, tentatives 1-10, "
                "temps 1-15 min, cooldown 0-300 s.",
                ephemeral=True,
            )
            return
        conf = get_verif_conf(self.view_parent.guild_id)
        conf["longueur"] = longueur
        conf["tentatives_max"] = tentatives
        conf["delai_minutes"] = delai
        conf["cooldown_secondes"] = cooldown
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view_parent.build_embed(), view=self.view_parent
        )


class SalonRolesView(discord.ui.View):
    def __init__(self, main_view):
        super().__init__(timeout=180)
        self.main_view = main_view
        self.guild_id = main_view.guild_id
        self.add_item(SalonVerificationSelect())
        self.add_item(RolesAjoutSelect())
        self.add_item(RolesRetraitSelect())
        self.add_item(RolesNonVerifiesSelect())

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=4)
    async def retour(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.main_view.build_embed(), view=self.main_view
        )


class SalonVerificationSelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Salon de vérification",
            channel_types=[discord.ChannelType.text],
            min_values=1, max_values=1, row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        conf = get_verif_conf(self.view.guild_id)
        conf["salon_id"] = self.values[0].id
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view.main_view.build_embed(), view=self.view
        )


class RolesAjoutSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôles ajoutés après vérification",
            min_values=0, max_values=25, row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        conf = get_verif_conf(self.view.guild_id)
        conf["roles_ajout"] = [r.id for r in self.values]
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view.main_view.build_embed(), view=self.view
        )


class RolesRetraitSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôles retirés après vérification",
            min_values=0, max_values=25, row=2,
        )

    async def callback(self, interaction: discord.Interaction):
        conf = get_verif_conf(self.view.guild_id)
        conf["roles_retrait"] = [r.id for r in self.values]
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view.main_view.build_embed(), view=self.view
        )


class RolesNonVerifiesSelect(discord.ui.RoleSelect):

    def __init__(self):
        super().__init__(
            placeholder="Rôles donnés aux membres non vérifiés",
            min_values=0, max_values=25, row=3,
        )

    async def callback(self, interaction: discord.Interaction):
        conf = get_verif_conf(self.view.guild_id)
        conf["roles_non_verifies"] = [r.id for r in self.values]
        sauvegarder_verif()
        await interaction.response.edit_message(
            embed=self.view.main_view.build_embed(), view=self.view
        )


class ResetConfirmView(discord.ui.View):

    def __init__(self, main_view):
        super().__init__(timeout=60)
        self.main_view = main_view

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction: discord.Interaction, button):
        reset_verif_config(self.main_view.guild_id)
        await interaction.response.edit_message(
            content="Configuration réinitialisée.",
            embed=self.main_view.build_embed(),
            view=self.main_view,
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=self.main_view.build_embed(),
            view=self.main_view,
        )


class VerificationSetupView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=300)
        self.guild_id = guild_id

    def build_embed(self):
        conf = get_verif_conf(self.guild_id)

        def statut(valeur: bool) -> str:
            return "Activé" if valeur else "Désactivé"

        def mentions(ids) -> str:
            roles = [f"<@&{rid}>" for rid in ids if isinstance(rid, int)]
            return ", ".join(roles) if roles else "*aucun*"

        salon = f"<#{conf['salon_id']}>" if conf.get("salon_id") else "*non défini*"
        desc = (
            f"Statut : **{statut(conf.get('actif', False))}**\n"
            f"Salon : {salon}\n"
            f"Rôles ajoutés : {mentions(conf.get('roles_ajout', []))}\n"
            f"Rôles retirés : {mentions(conf.get('roles_retrait', []))}\n"
            f"Rôles non vérifiés : {mentions(conf.get('roles_non_verifies', []))}\n"
            f"CAPTCHA : **{statut(conf.get('captcha_actif', True))}**\n"
            f"Tentatives maximales : **{conf.get('tentatives_max', 3)}**\n"
            f"Temps maximum : **{conf.get('delai_minutes', 5)} minutes**\n"
            f"Cooldown : **{conf.get('cooldown_secondes', 30)} secondes**\n"
            f"Vérification à l'arrivée : **{statut(conf.get('verification_arrivee', False))}**"
        )
        return ui.embed(
            "Configuration de la vérification",
            desc,
            sous_titre="Vérification",
        )

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction: discord.Interaction, button):
        conf = get_verif_conf(self.guild_id)
        conf["actif"] = not conf.get("actif", False)
        sauvegarder_verif()
        button.label = "Désactiver" if conf["actif"] else "Activer"
        button.style = discord.ButtonStyle.red if conf["actif"] else discord.ButtonStyle.green
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="CAPTCHA : ON / OFF", emoji=ui.icone("shield"), style=discord.ButtonStyle.blurple, row=0)
    async def toggle_captcha(self, interaction: discord.Interaction, button):
        conf = get_verif_conf(self.guild_id)
        conf["captcha_actif"] = not conf.get("captcha_actif", True)
        sauvegarder_verif()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Arrivée : ON / OFF", emoji=ui.icone("log_in"), style=discord.ButtonStyle.blurple, row=0)
    async def toggle_arrivee(self, interaction: discord.Interaction, button):
        conf = get_verif_conf(self.guild_id)
        conf["verification_arrivee"] = not conf.get("verification_arrivee", False)
        sauvegarder_verif()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Salon & rôles", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=1)
    async def salon_roles(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=self.build_embed(), view=SalonRolesView(self)
        )

    @discord.ui.button(label="Titre & message", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=1)
    async def titre_message(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(TitreMessageModal(self))

    @discord.ui.button(label="Paramètres CAPTCHA", emoji=ui.icone("gear"), style=discord.ButtonStyle.blurple, row=1)
    async def params_captcha(self, interaction: discord.Interaction, button):
        await interaction.response.send_modal(CaptchaParamsModal(self))

    @discord.ui.button(label="Déployer le panel", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=2)
    async def deployer(self, interaction: discord.Interaction, button):
        conf = get_verif_conf(self.guild_id)
        salon = interaction.guild.get_channel(conf["salon_id"]) if conf.get("salon_id") else None
        if salon is None:
            await interaction.response.send_message(
                "Veuillez d'abord configurer un salon de vérification.",
                ephemeral=True,
            )
            return
        if not PIL_DISPONIBLE and conf.get("captcha_actif", True):
            await interaction.response.send_message(
                "Le module image est manquant sur l'hébergeur "
                "(ajoutez pillow à requirements.txt puis redémarrez).",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            message = await salon.send(embed=build_public_embed(conf), view=build_public_view())
        except discord.Forbidden:
            await interaction.followup.send(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                f"Impossible de déployer le panel.\nErreur : `{message_erreur(e)}`",
                ephemeral=True,
            )
            return
        conf["message_id"] = message.id
        sauvegarder_verif()
        await interaction.followup.send(
            f"Panel déployé dans {salon.mention}.",
            ephemeral=True,
        )

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=2)
    async def reinitialiser(self, interaction: discord.Interaction, button):
        await interaction.response.edit_message(
            embed=ui.embed(
                "Réinitialiser la vérification",
                (
                    "Cela remet à zéro toute la configuration "
                    "(statut, salon, rôles et paramètres CAPTCHA). Confirmer ?"
                ),
                sous_titre="Vérification",
                couleur=ui.ERREUR,
            ),
            view=ResetConfirmView(self),
        )


async def config_verification(interaction: discord.Interaction):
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
    view = VerificationSetupView(interaction.guild_id)
    conf = get_verif_conf(interaction.guild_id)
    for enfant in view.children:
        if isinstance(enfant, discord.ui.Button) and getattr(enfant.callback, "__name__", "") == "toggle":
            enfant.label = "Désactiver" if conf.get("actif") else "Activer"
            enfant.style = discord.ButtonStyle.red if conf.get("actif") else discord.ButtonStyle.green
            break
    await interaction.response.send_message(
        embed=ui.vignette_bot(interaction, view.build_embed()), view=view, ephemeral=True
    )


class VerificationCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(build_public_view())
        self.bot.add_view(CaptchaEntryView())
        self.nettoyer_liens_captcha.start()

    def cog_unload(self):
        self.nettoyer_liens_captcha.cancel()

    @tasks.loop(hours=1)
    async def nettoyer_liens_captcha(self):
        maintenant = time.time()
        for guild in self.bot.guilds:
            conf = get_verif_conf(guild.id)
            liens = conf.get("captcha_liens", {})
            if not isinstance(liens, dict):
                continue
            expires = [
                (user_id, entry)
                for user_id, entry in liens.items()
                if not conf.get("captcha_salon_actif")
                or not isinstance(entry, dict)
                or not isinstance(entry.get("token"), str)
                or not isinstance(entry.get("channel_id"), int)
                or isinstance(entry.get("expires_at"), bool)
                or not isinstance(entry.get("expires_at"), (int, float))
            ]
            changed = bool(expires)
            for user_id, entry in expires:
                liens.pop(user_id, None)
                if isinstance(entry, dict):
                    channel = guild.get_channel(entry.get("channel_id"))
                    if isinstance(channel, discord.TextChannel):
                        try:
                            await channel.delete(reason="Expiration du lien captcha")
                        except discord.HTTPException:
                            print(f"⚠️ Vérification ({guild.name}) : suppression du salon captcha expiré impossible.")
            if conf.get("captcha_salon_actif"):
                for entry in liens.values():
                    if entry.get("expires_at", 0) <= maintenant:
                        entry["token"] = str(uuid.uuid4())
                        entry["expires_at"] = maintenant + 24 * 60 * 60
                        changed = True
            if changed:
                sauvegarder_verif()

    @nettoyer_liens_captcha.before_loop
    async def attendre_bot(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        conf = get_verif_conf(member.guild.id)
        if conf.get("captcha_salon_actif"):
            await creer_salon_captcha(self.bot, member, conf)

        if not (
            conf.get("verification_arrivee")
            and (conf.get("actif") or conf.get("captcha_salon_actif"))
        ):
            return
        ids = [rid for rid in conf.get("roles_non_verifies", []) if isinstance(rid, int)]
        if not ids:
            return
        roles = [member.guild.get_role(rid) for rid in ids]
        roles = [r for r in roles if r is not None and r not in member.roles]
        try:
            from cogs.permissions import role_est_privilegie
            roles = [r for r in roles if not role_est_privilegie(r)]
        except Exception:
            pass
        if not roles:
            return
        try:
            await member.add_roles(*roles, reason="Vérification : rôle non vérifié à l'arrivée")
        except (discord.Forbidden, discord.HTTPException) as e:
            print(f"⚠️ Vérification ({member.guild.name}) : rôles non vérifiés impossibles : {e}")
        except Exception as e:
            print(f"⚠️ Vérification ({member.guild.name}) : {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        conf = get_verif_conf(member.guild.id)
        entry = conf.get("captcha_liens", {}).pop(str(member.id), None)
        if entry:
            sauvegarder_verif()
            channel = member.guild.get_channel(entry.get("channel_id"))
            if isinstance(channel, discord.TextChannel):
                try:
                    await channel.delete(reason="Le membre a quitté le serveur")
                except discord.HTTPException:
                    print(f"⚠️ Vérification ({member.guild.name}) : suppression du salon captcha impossible.")


async def creer_salon_captcha(bot, member: discord.Member, conf: dict):
    dashboard = getattr(bot, "_dashboard", None)
    category_id = conf.get("captcha_categorie_id")
    category = member.guild.get_channel(category_id) if isinstance(category_id, int) else None
    if dashboard is None or not isinstance(category, discord.CategoryChannel):
        print(f"⚠️ Vérification ({member.guild.name}) : dashboard ou catégorie captcha indisponible.")
        return

    token = str(uuid.uuid4())
    overwrites = {
        member.guild.default_role: discord.PermissionOverwrite(view_channel=False),
        member: discord.PermissionOverwrite(
            view_channel=True,
            read_message_history=True,
            send_messages=False,
        ),
    }
    if member.guild.me is not None:
        overwrites[member.guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            read_message_history=True,
            send_messages=True,
            embed_links=True,
            manage_channels=True,
        )
    channel = None
    previous = None
    try:
        channel = await member.guild.create_text_channel(
            name=f"captcha-{member.id}",
            category=category,
            topic=f"Salons captcha de {member.name}"[:1024],
            overwrites=overwrites,
            reason="Création du salon privé de vérification captcha",
        )
        links = conf.setdefault("captcha_liens", {})
        previous = links.get(str(member.id))
        links[str(member.id)] = {
            "token": token,
            "channel_id": channel.id,
            "expires_at": time.time() + 24 * 60 * 60,
        }
        sauvegarder_verif()
        if isinstance(previous, dict):
            old_channel = member.guild.get_channel(previous.get("channel_id"))
            if isinstance(old_channel, discord.TextChannel) and old_channel.id != channel.id:
                try:
                    await old_channel.delete(reason="Renouvellement du salon captcha")
                except discord.HTTPException:
                    print(f"⚠️ Vérification ({member.guild.name}) : ancien salon captcha non supprimé.")

        embed = discord.Embed(
            description="Cliquez sur le bouton ci-dessous pour accéder au serveur.",
            color=discord.Color.blurple(),
        )
        embed.set_author(name=f"[/] Captcha - {member.id} [/]")
        await channel.send(embed=embed, view=CaptchaEntryView())
    except (discord.Forbidden, discord.HTTPException, OSError, ValueError) as exc:
        if previous is None:
            conf.get("captcha_liens", {}).pop(str(member.id), None)
        else:
            conf.setdefault("captcha_liens", {})[str(member.id)] = previous
        sauvegarder_verif()
        if channel is not None:
            try:
                await channel.delete(reason="Échec de création du salon captcha")
            except discord.HTTPException:
                pass
        print(f"⚠️ Vérification ({member.guild.name}) : création du salon captcha impossible : {exc}")


class CaptchaEntryView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Se vérifier",
        style=discord.ButtonStyle.success,
        custom_id="captcha_entry_button",
    )
    async def open_verification(self, interaction: discord.Interaction, button):
        if interaction.guild is None:
            await interaction.response.send_message(
                "Ouvre ce message dans le serveur pour continuer.", ephemeral=True
            )
            return
        conf = get_verif_conf(interaction.guild.id)
        entry = conf.get("captcha_liens", {}).get(str(interaction.user.id))
        dashboard = getattr(interaction.client, "_dashboard", None)
        if not isinstance(entry, dict) or dashboard is None or not conf.get("captcha_salon_actif"):
            await interaction.response.send_message(
                "Ce lien de vérification n’est plus disponible. Demande à l’équipe du serveur.",
                ephemeral=True,
            )
            return
        expires_at = entry.get("expires_at")
        if (
            isinstance(expires_at, bool)
            or not isinstance(expires_at, (int, float))
            or expires_at <= time.time()
        ):
            entry["token"] = str(uuid.uuid4())
            entry["expires_at"] = time.time() + 24 * 60 * 60
            sauvegarder_verif()
        url = (
            f"{dashboard.public_url}/{langue_serveur(interaction.guild.id)}/verify?t={interaction.guild.id}"
            f"&u={interaction.user.id}&k={entry['token']}"
        )
        await interaction.response.send_message(
            f"Clique sur ce lien pour terminer la vérification : {url}",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(VerificationCog(bot))
