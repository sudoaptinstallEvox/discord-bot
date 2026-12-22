## By j6hf - pingvocal.py
## Pas de betises avec mon bot

import uuid

import discord
from core import ui
from core.langue import t
from discord.ext import commands

from core.stockage import (
    CONFIG_FILE,
    PING_VOCAL_FILE,
    config,
    pingvocal_data,
    sauvegarder_json,
)
from core.erreurs import message_erreur

MAX_ALERTES = 1


def _alertes_pour(guild_id: int) -> list:
    guild_key = str(int(guild_id))
    if guild_key in pingvocal_data:
        alertes = pingvocal_data[guild_key]
        if not isinstance(alertes, list):
            raise TypeError(f"Les alertes Ping vocal du serveur {guild_key} ne sont pas une liste.")
        alertes_nettoyees = _dedupliquer_alertes(alertes)[:MAX_ALERTES]
        if len(alertes_nettoyees) != len(alertes):
            pingvocal_data[guild_key] = alertes_nettoyees
            sauvegarder_json(PING_VOCAL_FILE, pingvocal_data)
        return alertes_nettoyees

    legacy = config.get(guild_key)
    if isinstance(legacy, list):
        alertes = _dedupliquer_alertes(legacy)[:MAX_ALERTES]
        pingvocal_data[guild_key] = alertes
        sauvegarder_json(PING_VOCAL_FILE, pingvocal_data)
        config[guild_key] = {}
        sauvegarder_json(CONFIG_FILE, config)
        return alertes
    return []


def _signature_alerte(alerte: object) -> tuple[int, int, int] | None:
    if not isinstance(alerte, dict):
        return None
    try:
        return (
            int(alerte["salon_vocal"]),
            int(alerte["role"]),
            int(alerte["salon_texte"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _dedupliquer_alertes(alertes: list) -> list:
    signatures = set()
    resultat = []
    for alerte in alertes:
        signature = _signature_alerte(alerte)
        if signature is not None and signature in signatures:
            continue
        if signature is not None:
            signatures.add(signature)
        resultat.append(alerte)
    return resultat


def _sauvegarder_alertes(guild_id: int, alertes: list) -> None:
    pingvocal_data[str(int(guild_id))] = alertes
    sauvegarder_json(PING_VOCAL_FILE, pingvocal_data)


def _alerte_identique(alerte: object, nouvelle: dict) -> bool:
    return _signature_alerte(alerte) == (
        nouvelle["salon_vocal"],
        nouvelle["role"],
        nouvelle["salon_texte"],
    )


class SelectAlerteReset(discord.ui.Select):

    def __init__(self, guild: discord.Guild, auteur_id: int):

        self.guild = guild
        self.auteur_id = auteur_id

        alertes = _alertes_pour(guild.id)

        options = []

        for alerte in alertes:

            try:
                salon_vocal = guild.get_channel(int(alerte["salon_vocal"]))
                role = guild.get_role(int(alerte["role"]))

                nom_vocal = salon_vocal.name if salon_vocal else "Salon supprimé"
                nom_role = role.name if role else "Rôle supprimé"

                label = f"{nom_vocal} → {nom_role}"

                options.append(
                    discord.SelectOption(label=label[:100], value=str(alerte["id"]))
                )
                if len(options) == MAX_ALERTES:
                    break

            except Exception as e:
                print(f"⚠️ Erreur lecture alerte : {e}")

        if not options:
            options = [discord.SelectOption(label="Aucune alerte", value="none")]

        super().__init__(
            placeholder="Sélectionnez l'alerte à supprimer...",
            options=options,
            disabled=not alertes,
            row=0
        )

    async def callback(self, interaction: discord.Interaction):

        alerte_id = self.values[0]

        if alerte_id == "none":
            await interaction.response.send_message(
                "Aucune alerte disponible.",
                ephemeral=True
            )
            return

        alertes = _alertes_pour(self.guild.id)

        nouvelles_alertes = [
            alerte for alerte in alertes
            if str(alerte.get("id")) != str(alerte_id)
        ]

        _sauvegarder_alertes(self.guild.id, nouvelles_alertes)

        await interaction.response.edit_message(
            content="Alerte supprimée.",
            embed=None,
            view=ResetPingView(self.guild, self.auteur_id)
        )


class ResetPingView(discord.ui.View):

    def __init__(self, guild: discord.Guild, auteur_id: int):
        super().__init__(timeout=180)
        self.guild = guild
        self.auteur_id = auteur_id
        self.add_item(SelectAlerteReset(guild, auteur_id))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await _autoriser(interaction, self.auteur_id)

    @discord.ui.button(label="Tout supprimer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=1)
    async def tout_supprimer(self, interaction, button):

        _sauvegarder_alertes(self.guild.id, [])

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(
            content="Toutes les alertes du serveur ont été supprimées.",
            embed=None,
            view=self
        )
        self.stop()

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=1)
    async def retour(self, interaction, button):

        view = PingVocalMainView(self.guild, self.auteur_id)
        await interaction.response.edit_message(
            content=None,
            embed=view.build_embed(),
            view=view
        )


class PingVocalMainView(discord.ui.View):

    def __init__(self, guild: discord.Guild, auteur_id: int):

        super().__init__(timeout=180)

        self.guild = guild
        self.guild_id = guild.id
        self.auteur_id = auteur_id

        self.salon_vocal = None
        self.role = None
        self.salon_texte = None

        self.setup_selectors()
        self.valider.label = t(guild.id, "pingvocal.validate")
        self.retour_vocal_support.label = t(guild.id, "vocal.back_to_support")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await _autoriser(interaction, self.auteur_id)

    def setup_selectors(self):

        select_vocal = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.voice],
            placeholder="Sélectionnez le salon vocal",
            row=0
        )
        select_vocal.callback = self.select_vocal_cb

        select_role = discord.ui.RoleSelect(
            placeholder="Sélectionnez le rôle à notifier",
            row=1
        )
        select_role.callback = self.select_role_cb

        select_texte = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="Sélectionnez le salon d'alerte",
            row=2
        )
        select_texte.callback = self.select_texte_cb

        self.add_item(select_vocal)
        self.add_item(select_role)
        self.add_item(select_texte)

    async def select_vocal_cb(self, interaction: discord.Interaction):
        try:
            self.salon_vocal = int(self._get_selected_value(interaction))
        except ValueError:
            await interaction.response.send_message(
                "Ce choix n’est pas valide. Ouvre le menu à nouveau et sélectionne une option.", ephemeral=True
            )
            return
        await self._selection_modifiee(interaction)

    async def select_role_cb(self, interaction: discord.Interaction):
        try:
            self.role = int(self._get_selected_value(interaction))
        except ValueError:
            await interaction.response.send_message(
                "Ce choix n’est pas valide. Ouvre le menu à nouveau et sélectionne une option.", ephemeral=True
            )
            return
        await self._selection_modifiee(interaction)

    async def select_texte_cb(self, interaction: discord.Interaction):
        try:
            self.salon_texte = int(self._get_selected_value(interaction))
        except ValueError:
            await interaction.response.send_message(
                "Ce choix n’est pas valide. Ouvre le menu à nouveau et sélectionne une option.", ephemeral=True
            )
            return
        await self._selection_modifiee(interaction)

    async def _selection_modifiee(self, interaction: discord.Interaction):
        self.valider.disabled = False
        self.valider.label = t(self.guild_id, "pingvocal.validate")
        await interaction.response.edit_message(
            content=None,
            embed=self.build_embed(),
            view=self,
        )

    @staticmethod
    def _get_selected_value(interaction: discord.Interaction):
        values = interaction.data.get("values", [])
        if not values:
            raise ValueError("Aucune valeur sélectionnée.")
        return values[0]

    @discord.ui.button(label="Valider", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=3)
    async def valider(self, interaction, button):

        if not (self.salon_vocal and self.role and self.salon_texte):
            await interaction.response.send_message(
                "Veuillez remplir les 3 champs ci-dessus.",
                ephemeral=True
            )
            return

        alertes = _alertes_pour(self.guild_id)

        nouvelle_alerte = {
            "id": uuid.uuid4().hex[:8],
            "salon_vocal": int(self.salon_vocal),
            "role": int(self.role),
            "salon_texte": int(self.salon_texte),
            "actif": True,
        }

        if any(_alerte_identique(alerte, nouvelle_alerte) for alerte in alertes):
            self.valider.disabled = True
            self.valider.label = t(self.guild_id, "pingvocal.saved_button")
            await interaction.response.edit_message(
                content=t(self.guild_id, "pingvocal.already_saved"),
                embed=self.build_embed(),
                view=self,
            )
            return

        _sauvegarder_alertes(self.guild_id, [nouvelle_alerte])

        self.valider.disabled = True
        self.valider.label = t(self.guild_id, "pingvocal.saved_button")

        await interaction.response.edit_message(
            content=t(self.guild_id, "pingvocal.saved"),
            embed=self.build_embed(),
            view=self
        )

    @discord.ui.button(label="Voir les alertes", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=3)
    async def voir_alertes(self, interaction, button):

        alertes = _alertes_pour(self.guild_id)

        if not alertes:
            await interaction.response.send_message(
                "Aucune alerte enregistrée pour l'instant.",
                ephemeral=True
            )
            return

        lignes = []

        for i, alerte in enumerate(alertes, start=1):
            try:
                salon_vocal = self.guild.get_channel(int(alerte["salon_vocal"]))
                role = self.guild.get_role(int(alerte["role"]))
                salon_texte = self.guild.get_channel(int(alerte["salon_texte"]))

                vocal_text = salon_vocal.mention if salon_vocal else "*supprimé*"
                role_text = role.mention if role else "*supprimé*"
                texte_text = salon_texte.mention if salon_texte else "*supprimé*"

                lignes.append(f"**{i}.** {vocal_text} ➔ {role_text} ➔ {texte_text}")

            except Exception:
                lignes.append(f"**{i}.** Configuration invalide")

        embed = ui.embed(
            title="Alertes vocales actives",
            description="\n".join(lignes),
            color=ui.VIOLET
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Réinitialiser / Supprimer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=3)
    async def menu_reset(self, interaction, button):

        alertes = _alertes_pour(self.guild_id)

        if not alertes:
            await interaction.response.send_message(
                "Aucune alerte à supprimer.",
                ephemeral=True
            )
            return

        embed = ui.embed(
            title="Gestion des alertes",
            description=(
                "Veuillez sélectionner une alerte dans le menu ci-dessous, "
                "ou supprime toutes les alertes."
            ),
            color=ui.ERREUR
        )

        view = ResetPingView(self.guild, self.auteur_id)

        await interaction.response.edit_message(content=None, embed=embed, view=view)

    @discord.ui.button(label="Retour à VocalSupport", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=4)
    async def retour_vocal_support(self, interaction, button):
        from cogs.vocal_support import VocalSupportView, _embed_config

        view = VocalSupportView(self.guild, self.auteur_id)
        await interaction.response.edit_message(
            content=None,
            embed=_embed_config(self.guild),
            view=view,
        )

    def build_embed(self):

        salon_vocal_obj = (
            self.guild.get_channel(int(self.salon_vocal)) if self.salon_vocal else None
        )
        role_obj = self.guild.get_role(int(self.role)) if self.role else None
        salon_texte_obj = (
            self.guild.get_channel(int(self.salon_texte)) if self.salon_texte else None
        )

        description = (
            "Configure une nouvelle alerte vocale ou gère les alertes existantes.\n\n"
            f"1. **Salon vocal :** "
            f"{salon_vocal_obj.mention if salon_vocal_obj else '*non choisi*'}\n"
            f"2. **Rôle à notifier :** "
            f"{role_obj.mention if role_obj else '*non choisi*'}\n"
            f"3. **Salon d'alerte :** "
            f"{salon_texte_obj.mention if salon_texte_obj else '*non choisi*'}"
        )

        return ui.embed(
            title="Configuration des alertes vocales",
            description=description,
            color=ui.VIOLET
        )


class PriseEnChargeVocaleView(discord.ui.View):
    def __init__(self, membre_id: int, salon_id: int, role_id: int):
        super().__init__(timeout=900)
        self.membre_id = membre_id
        self.salon_id = salon_id
        self.role_id = role_id

    @discord.ui.button(label="Prendre en charge et déplacer",
                       emoji=ui.icone("user"), style=discord.ButtonStyle.green)
    async def prendre_en_charge(self, interaction: discord.Interaction, button):
        guild = interaction.guild
        staff = interaction.user
        if guild is None:
            await interaction.response.send_message(
                "Cette action est disponible uniquement dans le serveur.",
                ephemeral=True)
            return

        role = guild.get_role(self.role_id)
        est_staff = (staff.guild_permissions.administrator
                     or any(r.id == self.role_id for r in staff.roles))
        if not est_staff:
            await interaction.response.send_message(
                "Tu n’as pas le rôle autorisé à prendre cet appel.",
                ephemeral=True)
            return
        if role is None:
            await interaction.response.send_message(
                "Le rôle de prise en charge a été supprimé.",
                ephemeral=True)
            return
        if not staff.guild_permissions.move_members:
            await interaction.response.send_message(
                "Il faut la permission **Déplacer des membres** pour prendre "
                "cet appel.", ephemeral=True)
            return
        if staff.voice is None or staff.voice.channel is None:
            await interaction.response.send_message(
                "Rejoins d’abord le salon vocal où tu veux recevoir le membre.",
                ephemeral=True)
            return

        membre = guild.get_member(self.membre_id)
        if (membre is None or membre.voice is None
                or membre.voice.channel is None
                or membre.voice.channel.id != self.salon_id):
            await interaction.response.send_message(
                "Ce membre n’est plus dans le salon d’attente.",
                ephemeral=True)
            return
        bot_membre = guild.me
        if bot_membre is None or not bot_membre.guild_permissions.move_members:
            await interaction.response.send_message(
                "Le bot n’a pas la permission **Déplacer des membres**.",
                ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await membre.move_to(
                staff.voice.channel,
                reason=f"Prise en charge vocale par {staff}")
        except discord.Forbidden:
            await interaction.followup.send(
                "Discord a refusé le déplacement. Vérifie les permissions "
                "et la hiérarchie du bot.", ephemeral=True)
            return
        except discord.HTTPException as erreur:
            await interaction.followup.send(
                f"Déplacement impossible : {message_erreur(erreur)}", ephemeral=True)
            return

        try:
            await interaction.message.edit(view=None)
        except discord.HTTPException:
            pass
        await interaction.followup.send(
            f"{membre.mention} t’a rejoint dans "
            f"{staff.voice.channel.mention}.", ephemeral=True)


async def pingvocal(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            "Cette commande doit être utilisée dans un serveur.",
            ephemeral=True
        )
        return

    if not await _autoriser(interaction, interaction.user.id):
        return

    view = PingVocalMainView(interaction.guild, interaction.user.id)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


async def _autoriser(interaction: discord.Interaction, auteur_id: int) -> bool:
    if interaction.guild is None:
        await interaction.response.send_message(
            t(None, "common.server_only"), ephemeral=True
        )
        return False
    if interaction.user.id != auteur_id:
        await interaction.response.send_message(
            t(interaction.guild.id, "common.not_your_panel"), ephemeral=True
        )
        return False
    from cogs.permissions import acces_panneau
    ok, _ = acces_panneau(interaction, "config.pingvocal")
    if not ok:
        await interaction.response.send_message(
            t(interaction.guild.id, "config.access_denied"), ephemeral=True
        )
        return False
    return True


class AlerteVocaleCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):

        if member.bot:
            return

        if after.channel is None:
            return

        if before.channel == after.channel:
            return

        alertes = _alertes_pour(member.guild.id)

        for alerte in alertes:

            try:
                salon_vocal_id = int(alerte["salon_vocal"])
                role_id = int(alerte["role"])
                salon_texte_id = int(alerte["salon_texte"])
            except (KeyError, TypeError, ValueError):
                print("⚠️ Une alerte vocale possède une configuration invalide.")
                continue

            if after.channel.id != salon_vocal_id:
                continue

            if alerte.get("actif") is False:
                continue

            salon = member.guild.get_channel(salon_texte_id)
            role = member.guild.get_role(role_id)

            if salon is None:
                print(f"⚠️ Salon texte introuvable : {salon_texte_id}")
                continue

            if role is None:
                print(f"⚠️ Rôle introuvable : {role_id}")
                continue

            if getattr(role, "is_default", lambda: False)():
                print(f"⚠️ Alerte vocale ignorée : rôle @everyone configuré ({role_id}).")
                continue

            embed = ui.embed(
                title="Nouveau joueur en attente",
                description=(
                    f"**Joueur :** {member.mention}\n"
                    f"**Salon :** {after.channel.mention}\n\n"
                    "Un membre du staff peut venir le prendre en charge."
                ),
                color=ui.VIOLET
            )
            embed.set_footer(text=f"{member.guild.name} • Alerte vocale")

            try:
                await salon.send(
                    content=role.mention,
                    embed=embed,
                    view=PriseEnChargeVocaleView(
                        member.id, after.channel.id, role.id))
            except discord.Forbidden:
                print(f"❌ Permissions insuffisantes pour envoyer un message dans #{salon.name}")

            except Exception as e:
                print(f"❌ Erreur lors de l'envoi de l'alerte : {e}")


async def setup(bot):
    await bot.add_cog(AlerteVocaleCog(bot))
