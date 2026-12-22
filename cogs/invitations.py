## By j6hf - invitations.py
## Pas de betises avec mon bot

import discord
from core import ui
from discord import app_commands
from discord.ext import commands

from core.stockage import invitations_data, sauvegarder_json, INVITATIONS_FILE, invites_cache
from core.groupes_slash import list_group, reset_group
from core.erreurs import gerer_erreur_permission


def get_inv_conf(guild_id: int) -> dict:

    conf = invitations_data.setdefault(str(guild_id), {})

    conf.setdefault("channel_id", None)
    conf.setdefault("invites", {})
    conf.setdefault("ping_nouveau_membre", True)

    return conf


def sauvegarder_invitations():
    sauvegarder_json(INVITATIONS_FILE, invitations_data)


def nom_affichage(utilisateur) -> str:
    if isinstance(utilisateur, discord.Member):
        return utilisateur.display_name

    return utilisateur.name


async def cache_guild_invites(guild: discord.Guild):

    try:
        invites = await guild.invites()
    except discord.Forbidden:
        invites_cache[guild.id] = {}
        return
    except discord.HTTPException:
        return
    invites_cache[guild.id] = {inv.code: inv.uses or 0 for inv in invites}


async def traiter_arrivee_invitation(member: discord.Member):

    guild = member.guild
    conf = get_inv_conf(guild.id)
    salon = guild.get_channel(conf["channel_id"]) if conf["channel_id"] else None

    anciens_comptes = invites_cache.get(guild.id, {})

    invites_actuelles = []
    lecture_ko = False
    try:
        invites_actuelles = await guild.invites()
    except discord.Forbidden:
        pass
    except discord.HTTPException:
        lecture_ko = True

    nouveaux_comptes = {inv.code: inv.uses or 0 for inv in invites_actuelles}

    invite_utilisee = None
    for inv in invites_actuelles:
        if nouveaux_comptes.get(inv.code, 0) > anciens_comptes.get(inv.code, 0):
            invite_utilisee = inv
            break

    if not lecture_ko:
        invites_cache[guild.id] = nouveaux_comptes

    membre_txt = member.mention if conf.get("ping_nouveau_membre", True) else f"**{member.display_name}**"

    if invite_utilisee is not None and invite_utilisee.inviter is not None:

        inviteur = invite_utilisee.inviter
        iid = str(inviteur.id)

        conf["invites"].setdefault(iid, {"membres": {}})
        conf["invites"][iid]["membres"][str(member.id)] = "present"
        sauvegarder_invitations()

        nombre = len(conf["invites"][iid]["membres"])

        if salon is not None:
            try:
                await salon.send(
                    f"{membre_txt} a rejoint le serveur, "
                    f"invité par **{nom_affichage(inviteur)}** "
                    f"(**{nombre}** invitation{'s' if nombre > 1 else ''})."
                )
            except discord.Forbidden:
                print(f"❌ Permissions insuffisantes pour envoyer le message d'invitation dans #{salon.name}.")

        return

    vanity_utilise = False

    if "VANITY_URL" in (guild.features or []):
        try:
            vanity = await guild.vanity_invite()
            if vanity is not None and (vanity.uses or 0) > anciens_comptes.get(vanity.code, 0):
                vanity_utilise = True
                invites_cache[guild.id][vanity.code] = vanity.uses or 0
        except (discord.Forbidden, discord.HTTPException):
            pass

    if salon is None:
        return

    try:
        if vanity_utilise:
            await salon.send(
                f"{membre_txt} a rejoint le serveur "
                f"avec le lien personnalisé de **{guild.name}**."
            )
        else:
            await salon.send(
                f"{membre_txt} a rejoint le serveur (invitation introuvable)."
            )
    except discord.Forbidden:
        print(f"❌ Permissions insuffisantes pour envoyer le message d'invitation dans #{salon.name}.")


def traiter_depart_invitation(member: discord.Member):

    conf = get_inv_conf(member.guild.id)
    modifie = False

    for info in conf["invites"].values():
        if not isinstance(info, dict):
            continue
        membres = info.get("membres", {})
        if str(member.id) in membres:
            membres[str(member.id)] = "parti"
            modifie = True

    if modifie:
        sauvegarder_invitations()


class InvitationSalonSelect(discord.ui.ChannelSelect):

    def __init__(self):
        super().__init__(
            placeholder="Sélectionner le salon des messages d'invitation",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            row=0
        )

    async def callback(self, interaction: discord.Interaction):

        conf = get_inv_conf(self.view.guild_id)
        conf["channel_id"] = self.values[0].id
        sauvegarder_invitations()

        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class InvitationSetupView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=180)
        self.guild_id = guild_id
        self.add_item(InvitationSalonSelect())

    def build_embed(self):

        conf = get_inv_conf(self.guild_id)
        salon_txt = f"<#{conf['channel_id']}>" if conf["channel_id"] else "*non défini*"
        ping_txt = "Activé" if conf.get("ping_nouveau_membre", True) else "Désactivé"

        return ui.embed(
            title="Configuration — Invitations",
            description=(
                f"**Salon des messages d'invitation :** {salon_txt}\n"
                f"**Ping du nouveau membre :** {ping_txt}"
            ),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Ping du membre : ON / OFF", emoji=ui.icone("mic"), style=discord.ButtonStyle.blurple, row=1)
    async def toggle_ping(self, interaction, button):

        conf = get_inv_conf(self.guild_id)
        conf["ping_nouveau_membre"] = not conf.get("ping_nouveau_membre", True)
        sauvegarder_invitations()

        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Réinitialiser le salon", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=1)
    async def reinitialiser_salon(self, interaction, button):

        conf = get_inv_conf(self.guild_id)
        conf["channel_id"] = None
        sauvegarder_invitations()

        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Tester", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=2)
    async def tester(self, interaction: discord.Interaction, button):

        conf = get_inv_conf(self.guild_id)

        salon = interaction.guild.get_channel(conf["channel_id"]) if conf["channel_id"] else None

        if salon is None:
            await interaction.response.send_message(
                "Veuillez configurer un salon avant de tester.",
                ephemeral=True
            )
            return

        membre_txt = (
            interaction.user.mention
            if conf.get("ping_nouveau_membre", True)
            else f"**{interaction.user.display_name}**"
        )

        info_existante = conf["invites"].get(str(interaction.user.id))
        nombre = len(info_existante.get("membres", {})) if isinstance(info_existante, dict) else 1

        message_test = (
            f"{membre_txt} a rejoint le serveur, "
            f"invité par **{nom_affichage(interaction.user)}** "
            f"(**{nombre}** invitation{'s' if nombre > 1 else ''}).\n"
            "-# Ceci est un message de test, aucune donnée n'a été modifiée."
        )

        try:
            await salon.send(message_test)
        except discord.Forbidden:
            await interaction.response.send_message(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            f"Message de test envoyé dans {salon.mention}.",
            ephemeral=True
        )


class ResetInvitationConfirmView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=60)
        self.guild_id = guild_id

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red, row=0)
    async def confirmer(self, interaction, button):

        conf = get_inv_conf(self.guild_id)
        conf["invites"] = {}
        sauvegarder_invitations()

        await interaction.response.edit_message(
            content="Toutes les invitations de ce serveur ont été réinitialisées.",
            view=None
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=0)
    async def annuler(self, interaction, button):
        await interaction.response.edit_message(content="Réinitialisation annulée.", view=None)


async def config_invitation(interaction: discord.Interaction):

    view = InvitationSetupView(interaction.guild_id)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


@list_group.command(
    name="invitation",
    description="Voir les statistiques d'invitation d'un membre"
)
@app_commands.describe(membre="Le membre dont vous souhaitez voir les invitations")
async def list_invitation(interaction: discord.Interaction, membre: discord.Member):

    conf = get_inv_conf(interaction.guild_id)
    info = conf["invites"].get(str(membre.id))

    membres = info.get("membres", {}) if isinstance(info, dict) else {}
    if not info or not membres:
        await interaction.response.send_message(f"**{membre.mention}** n'a invité personne pour le moment.")
        return

    total = len(membres)
    restes = sum(1 for statut in membres.values() if statut == "present")
    partis = total - restes

    await interaction.response.send_message(
        f"**{membre.mention}** a invité **{total}** personne(s) : "
        f"**{restes}** sont resté(e)s sur le serveur, **{partis}** ont quitté le serveur."
    )


@reset_group.command(
    name="invitation",
    description="Réinitialiser toutes les invitations du serveur"
)
async def reset_invitation(interaction: discord.Interaction):

    view = ResetInvitationConfirmView(interaction.guild_id)

    await interaction.response.send_message(
        "Êtes-vous sûr de vouloir réinitialiser **toutes** les invitations de ce serveur ?",
        view=view,
        ephemeral=True
    )


reset_invitation.error(gerer_erreur_permission)


class InvitationsCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            await cache_guild_invites(guild)

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        await cache_guild_invites(guild)

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        await cache_guild_invites(invite.guild)

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite):
        await cache_guild_invites(invite.guild)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        await traiter_arrivee_invitation(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        traiter_depart_invitation(member)

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        invites_cache.pop(guild.id, None)


async def setup(bot):
    await bot.add_cog(InvitationsCog(bot))
