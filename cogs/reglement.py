## By j6hf - reglement.py
## Pas de betises avec mon bot

import discord
from core import ui
from discord.ext import commands

from core.stockage import reglement_config, sauvegarder_json, REGLEMENT_FILE
from core.erreurs import message_erreur


COULEUR_MAP = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


ICONES_SYSTEME_REGLEMENT = {1: "doc", 2: "gear", 3: "star"}

def _cache_systeme(guild_id: int, num: int = 1) -> dict:
    conf = reglement_config.setdefault(str(guild_id), {})
    try:
        num = int(num)
    except (TypeError, ValueError):
        num = 1
    if num not in (2, 3):
        conf.setdefault("roles_ajout", [])
        conf.setdefault("roles_retrait", [])
        return conf
    sous = conf.get("systemes")
    if not isinstance(sous, dict):
        sous = {}
        conf["systemes"] = sous
    sysd = sous.get(str(num))
    if not isinstance(sysd, dict):
        sysd = {
            "titre": None,
            "description": None,
            "couleur": "success",
            "salon": None,
            "roles_ajout": [],
            "roles_retrait": [],
            "acceptations": [],
        }
        sous[str(num)] = sysd
    return sysd


CUSTOM_ID_ACCEPTATION = {
    1: "reglement_accept_button",
    2: "reglement_accept_button_2",
    3: "reglement_accept_button_3",
}


def _numero_depuis_custom_id(custom_id: str) -> int:
    if custom_id == CUSTOM_ID_ACCEPTATION[2]:
        return 2
    if custom_id == CUSTOM_ID_ACCEPTATION[3]:
        return 3
    return 1


async def accepter_reglement(
    interaction: discord.Interaction,
    num: int = 1
):

    if interaction.guild is None:
        await interaction.response.send_message(
            "Ouvre ce message dans le serveur pour utiliser le bouton.",
            ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)

    guild_key = str(interaction.guild_id)
    data = _cache_systeme(interaction.guild_id, num)

    if not (data.get("titre") or data.get("description") or data.get("salon")):
        await interaction.followup.send(
            "Règlement non configuré.",
            ephemeral=True
        )
        return


    roles_ajout = [
        interaction.guild.get_role(rid)
        for rid in data.get("roles_ajout", [])
    ]

    roles_ajout = [
        role for role in roles_ajout
        if role is not None
    ]


    roles_retrait = [
        interaction.guild.get_role(rid)
        for rid in data.get("roles_retrait", [])
    ]

    roles_retrait = [
        role for role in roles_retrait
        if role is not None
    ]


    a_ajouter = [
        role
        for role in roles_ajout
        if role not in interaction.user.roles
    ]

    a_retirer = [
        role
        for role in roles_retrait
        if role in interaction.user.roles
    ]


    try:

        if a_ajouter:
            await interaction.user.add_roles(*a_ajouter)

        if a_retirer:
            await interaction.user.remove_roles(*a_retirer)

    except discord.Forbidden:

        await interaction.followup.send(
            "Permissions insuffisantes "
            "pour gérer ces rôles.\n\n"
            "Veuillez vérifier que le rôle du bot est placé au-dessus "
            "des rôles à gérer.",
            ephemeral=True
        )

        return

    except discord.HTTPException as e:

        await interaction.followup.send(
            f"Discord a refusé la modification des rôles.\n"
            f"Erreur : `{message_erreur(e)}`",
            ephemeral=True
        )

        return


    acceptations = data.setdefault(
        "acceptations",
        []
    )

    user_id = str(interaction.user.id)

    nouveau = user_id not in acceptations

    if nouveau:

        acceptations.append(user_id)

        sauvegarder_json(
            REGLEMENT_FILE,
            reglement_config
        )

    nb = len(acceptations)


    style = COULEUR_MAP.get(
        data.get("couleur", "success"),
        discord.ButtonStyle.success
    )

    try:


        await interaction.message.edit(
            view=build_accept_view(
                style,
                nb,
                num
            )
        )

    except discord.NotFound:
        pass

    except discord.HTTPException:
        pass


    if nouveau:

        await interaction.followup.send(
            f"Règlement accepté.\n"
            f"Nombre d'acceptations : {nb}.",
            ephemeral=True
        )

    else:

        await interaction.followup.send(
            f"Vous aviez déjà accepté le règlement.\n"
            f"Nombre d'acceptations : {nb}.",
            ephemeral=True
        )


def build_accept_view(
    style: discord.ButtonStyle,
    nb_acceptations: int = 0,
    num: int = 1
):

    view = discord.ui.View(
        timeout=None
    )

    bouton = discord.ui.Button(
        label=f"J'accepte le règlement ({nb_acceptations})",
        style=style,
        custom_id=CUSTOM_ID_ACCEPTATION.get(num, "reglement_accept_button")
    )

    bouton.callback = _fabriquer_callback_acceptation(num)

    view.add_item(bouton)

    return view


def _fabriquer_callback_acceptation(num: int):
    if num == 2:
        async def cb(interaction: discord.Interaction):
            await accepter_reglement(interaction, 2)
    elif num == 3:
        async def cb(interaction: discord.Interaction):
            await accepter_reglement(interaction, 3)
    else:
        async def cb(interaction: discord.Interaction):
            await accepter_reglement(interaction, 1)
    return cb


class TitreDescriptionModal(
    discord.ui.Modal,
    title="Titre et description du règlement"
):

    def __init__(self, view_parent):

        super().__init__()

        self.view_parent = view_parent

        self.titre_input = discord.ui.TextInput(
            label="Titre",
            default=view_parent.titre or "",
            max_length=256
        )

        self.description_input = discord.ui.TextInput(
            label="Description",
            style=discord.TextStyle.paragraph,
            default=view_parent.description or "",
            max_length=4000
        )

        self.add_item(
            self.titre_input
        )

        self.add_item(
            self.description_input
        )

    async def on_submit(
        self,
        interaction: discord.Interaction
    ):

        self.view_parent.titre = (
            self.titre_input.value
        )

        self.view_parent.description = (
            self.description_input.value
        )

        await self.view_parent.update_message(
            interaction
        )


class CouleurSelect(discord.ui.Select):

    def __init__(self, view_parent):

        options = [
            discord.SelectOption(label="🔵 Bleu", value="primary"),
            discord.SelectOption(label="⚫ Gris", value="secondary"),
            discord.SelectOption(label="🟢 Vert", value="success"),
            discord.SelectOption(label="🔴 Rouge", value="danger"),
        ]

        super().__init__(
            placeholder="Couleur du bouton",
            options=options,
            row=0
        )

        self.view_parent = view_parent

    async def callback(
        self,
        interaction: discord.Interaction
    ):

        self.view_parent.couleur = (
            self.values[0]
        )

        await self.view_parent.update_message(
            interaction
        )


class SalonReglementSelect(
    discord.ui.ChannelSelect
):

    def __init__(self, view_parent):

        super().__init__(
            placeholder="Salon du règlement",
            channel_types=[
                discord.ChannelType.text
            ],
            row=1
        )

        self.view_parent = view_parent

    async def callback(
        self,
        interaction: discord.Interaction
    ):

        self.view_parent.salon = (
            self.values[0]
        )

        await self.view_parent.update_message(
            interaction
        )


class RoleAjoutSelect(
    discord.ui.RoleSelect
):

    def __init__(self, view_parent):

        super().__init__(
            placeholder=(
                "Rôle(s) ajouté(s) "
                "(optionnel, plusieurs possibles)"
            ),
            min_values=0,
            max_values=25,
            row=2
        )

        self.view_parent = view_parent

    async def callback(
        self,
        interaction: discord.Interaction
    ):

        self.view_parent.roles_ajout = list(
            self.values
        )

        await self.view_parent.update_message(
            interaction
        )


class RoleRetraitSelect(
    discord.ui.RoleSelect
):

    def __init__(self, view_parent):

        super().__init__(
            placeholder=(
                "Rôle(s) retiré(s) "
                "(optionnel, plusieurs possibles)"
            ),
            min_values=0,
            max_values=25,
            row=3
        )

        self.view_parent = view_parent

    async def callback(
        self,
        interaction: discord.Interaction
    ):

        self.view_parent.roles_retrait = list(
            self.values
        )

        await self.view_parent.update_message(
            interaction
        )


class ReglementSetupView(
    discord.ui.View
):

    def __init__(self, guild_id: int, num: int = 1, user_id=None):

        super().__init__(
            timeout=300
        )

        self.guild_id = guild_id
        self.num = 1 if num not in (1, 2, 3) else num
        self.user_id = user_id

        existant = _cache_systeme(
            guild_id,
            self.num
        )

        self.titre = existant.get(
            "titre"
        )

        self.description = existant.get(
            "description"
        )

        self.couleur = existant.get(
            "couleur",
            "success"
        )

        self.salon = None

        self.roles_ajout = []
        self.roles_retrait = []

        self.setup_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if (interaction.guild_id != self.guild_id
                or (self.user_id and interaction.user.id != self.user_id)):
            await interaction.response.send_message(
                "Ce panneau ne correspond pas à ton serveur ou à ton compte.",
                ephemeral=True)
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "config.reglement")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return False
        if self.num != 1:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier ces systèmes.",
                    ephemeral=True)
                return False
        return True


    def setup_components(self):

        self.clear_items()

        self.add_item(
            CouleurSelect(self)
        )

        self.add_item(
            SalonReglementSelect(self)
        )

        self.add_item(
            RoleAjoutSelect(self)
        )

        self.add_item(
            RoleRetraitSelect(self)
        )


        btn_texte = discord.ui.Button(
            label="Titre & description",
            emoji=ui.icone("doc"),
            style=discord.ButtonStyle.blurple,
            row=4
        )

        btn_texte.callback = (
            self.editer_texte_cb
        )


        btn_publier = discord.ui.Button(
            label="Publier",
            emoji=ui.icone("check"),
            style=discord.ButtonStyle.green,
            row=4
        )

        btn_publier.callback = (
            self.publier_cb
        )


        btn_reset = discord.ui.Button(
            label="Réinitialiser",
            emoji=ui.icone("gear"),
            style=discord.ButtonStyle.gray,
            row=4
        )

        btn_reset.callback = (
            self.reinitialiser_cb
        )

        self.add_item(btn_texte)
        self.add_item(btn_publier)
        self.add_item(btn_reset)


    async def editer_texte_cb(
        self,
        interaction: discord.Interaction
    ):

        await interaction.response.send_modal(
            TitreDescriptionModal(self)
        )


    async def publier_cb(
        self,
        interaction: discord.Interaction
    ):

        if not (
            self.titre
            and self.description
            and self.salon
        ):

            await interaction.response.send_message(
                "Veuillez renseigner au moins le titre, "
                "la description et le salon.",
                ephemeral=True
            )

            return

        await interaction.response.defer(
            ephemeral=True
        )

        if self.num != 1:
            try:
                from cogs.premium import premium_editeur_autorise
                if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                    await interaction.followup.send(
                        "Seul le compte Premium lié à ce serveur peut modifier ces systèmes.",
                        ephemeral=True
                    )
                    return
            except Exception:
                await interaction.followup.send(
                    "Vérification Premium indisponible : publication annulée.",
                    ephemeral=True
                )
                return

        guild_key = str(
            self.guild_id
        )


        cible = _cache_systeme(
            self.guild_id,
            self.num
        )

        cible["titre"] = self.titre
        cible["description"] = self.description
        cible["couleur"] = self.couleur
        cible["salon"] = self.salon.id
        cible["roles_ajout"] = [
            role.id
            for role in self.roles_ajout
        ]
        cible["roles_retrait"] = [
            role.id
            for role in self.roles_retrait
        ]

        sauvegarder_json(
            REGLEMENT_FILE,
            reglement_config
        )


        salon_reel = interaction.guild.get_channel(
            self.salon.id
        )

        if salon_reel is None:

            await interaction.followup.send(
                "Impossible de trouver le salon.",
                ephemeral=True
            )

            return


        embed = ui.embed(
            description=(
                f"# {ui.habiller(self.titre)}\n\n"
                f"{ui.habiller(self.description)}"
            ),
            color=ui.VIOLET,
            brut=True,
        )


        try:

            await salon_reel.send(
                embed=embed,
                view=build_accept_view(
                    COULEUR_MAP.get(
                        self.couleur,
                        discord.ButtonStyle.success
                    ),
                    len(cible.get("acceptations") or []),
                    self.num
                )
            )

        except discord.Forbidden:

            await interaction.followup.send(
                "Permissions insuffisantes pour "
                "envoyer un message dans ce salon.",
                ephemeral=True
            )

            return

        except discord.HTTPException as e:

            await interaction.followup.send(
                f"Impossible de publier le règlement.\n"
                f"Erreur : `{message_erreur(e)}`",
                ephemeral=True
            )

            return


        for item in self.children:
            item.disabled = True


        await interaction.edit_original_response(
            content="Règlement publié.",
            embed=None,
            view=self
        )

        self.stop()


    async def reinitialiser_cb(
        self,
        interaction: discord.Interaction
    ):

        self.titre = None
        self.description = None
        self.couleur = "success"
        self.salon = None

        self.roles_ajout = []
        self.roles_retrait = []

        self.setup_components()

        await self.update_message(
            interaction
        )


    async def update_message(
        self,
        interaction: discord.Interaction
    ):
        if self.num != 1:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier ces systèmes.",
                    ephemeral=True)
                return

        await interaction.response.edit_message(
            embed=self.build_embed(),
            view=self
        )


    def build_embed(self):

        roles_ajout_txt = (
            ", ".join(
                role.mention
                for role in self.roles_ajout
            )
            if self.roles_ajout
            else "*aucun*"
        )

        roles_retrait_txt = (
            ", ".join(
                role.mention
                for role in self.roles_retrait
            )
            if self.roles_retrait
            else "*aucun*"
        )

        desc = (
            f"**Système {self.num}**"
            + (" (principal)" if self.num == 1 else "") + "\n"
            f"Titre : "
            f"{self.titre or '*non défini*'}\n"
            f"Salon : "
            f"{self.salon.mention if self.salon else '*non défini*'}\n"
            f"Rôle(s) ajouté(s) : "
            f"{roles_ajout_txt}\n"
            f"Rôle(s) retiré(s) : "
            f"{roles_retrait_txt}"
        )

        return ui.embed(
            title="Configuration du règlement",
            description=desc,
            color=ui.VIOLET
        )


def _reglement_serveur_configure(guild_id: int, num: int) -> bool:
    try:
        slot = _cache_systeme(guild_id, num)
        return bool(slot.get("titre") or slot.get("description")
                    or slot.get("salon") or slot.get("roles_ajout")
                    or slot.get("roles_retrait"))
    except Exception:
        return False


_LABELS_SYSTEMES = {1: "Système de règlement 1", 2: "Système de règlement 2", 3: "Système de règlement 3"}


class _ReglementConfigBouton(discord.ui.Button):
    def __init__(self, vue, num: int):
        super().__init__(
            label="Configurer",
            emoji=ui.icone("check"),
            style=discord.ButtonStyle.primary,
        )
        self._vue = vue
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        vue = self._vue

        if self.num != 1:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(vue.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    ui.embed_erreur(
                        "Avantage Premium",
                        "Seul le compte Premium lié à ce serveur peut configurer les "
                        "systèmes 2 et 3.",
                    ),
                    ephemeral=True,
                )
                return

        setup = ReglementSetupView(vue.guild_id, self.num, user_id=interaction.user.id)
        await interaction.response.send_message(
            embed=setup.build_embed(),
            view=setup,
            ephemeral=True,
        )


class ReglementChoixView(discord.ui.LayoutView):
    def __init__(self, guild_id: int, user_id=None):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.user_id = user_id

        pan = ui.panneau()
        pan.add_item(discord.ui.TextDisplay(
            f"{ui.icone('doc')} Configuration du règlement"))
        pan.add_item(discord.ui.TextDisplay(
            "Choisis le **système** de règlement à configurer.\n"
            "Chaque système est indépendant (titre, salon, rôles, acceptations) "
            "et reçoit son propre bouton « J'accepte le règlement ».\n\n"
            "*Les serveurs Premium disposent de 3 systèmes ; les autres d'un seul.*"))
        pan.add_item(ui.separateur())

        for num in (1, 2, 3):
            icone = ui.icone(ICONES_SYSTEME_REGLEMENT.get(num, "doc"))
            configure = _reglement_serveur_configure(guild_id, num)
            etat = "déjà configuré" if configure else "non configuré"
            ligne_titre = (f"### {icone} Système de règlement {num}"
                           if icone else f"### Système de règlement {num}")
            pan.add_item(discord.ui.Section(
                discord.ui.TextDisplay(f"{ligne_titre}\n-# {etat}"),
                accessory=_ReglementConfigBouton(self, num)))

        self.add_item(pan)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        uid = getattr(self, "user_id", None)
        gid = getattr(self, "guild_id", None)
        if (uid and interaction.user.id != uid) or (gid and interaction.guild_id != gid):
            try:
                await interaction.response.send_message(
                    "Ce panneau ne correspond pas à ton serveur ou à ton compte.",
                    ephemeral=True)
            except Exception:
                pass
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "config.reglement")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            try:
                await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            except Exception:
                pass
            return False
        return True


async def config_reglement(
    interaction: discord.Interaction
):
    if interaction.guild is None:
        await interaction.response.send_message(
            "Lance ce panneau depuis un serveur Discord.",
            ephemeral=True,
        )
        return

    try:
        from cogs.premium import premium_actif
        est_premium = premium_actif(interaction.guild.id)
    except Exception:
        est_premium = False

    if not est_premium:
        view = ReglementSetupView(interaction.guild.id, 1, user_id=interaction.user.id)
        await interaction.response.send_message(
            embed=view.build_embed(),
            view=view,
            ephemeral=True,
        )
        return

    vue = ReglementChoixView(interaction.guild.id,
                             user_id=interaction.user.id)
    await interaction.response.send_message(view=vue, ephemeral=True)


class ReglementCog(
    commands.Cog
):

    def __init__(self, bot):

        self.bot = bot

    async def cog_load(self):

        for num, style_tax in ((1, discord.ButtonStyle.success),
                               (2, discord.ButtonStyle.success),
                               (3, discord.ButtonStyle.success)):
            try:
                self.bot.add_view(
                    build_accept_view(
                        style_tax,
                        0,
                        num
                    )
                )
            except Exception as e:
                print(f"⚠️ Vue persistante règlement système {num} : {e}")


async def setup(bot):

    await bot.add_cog(
        ReglementCog(bot)
    )
