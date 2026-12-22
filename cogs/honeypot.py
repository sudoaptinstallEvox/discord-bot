## By j6hf - honeypot.py
## Pas de betises avec mon bot

import discord
from core import ui
from discord.ext import commands

from core.stockage import honeypot_config, sauvegarder_json, HONEYPOT_FILE

SANCTIONS = {
    "kick": "Expulsion",
    "softban": "Softban (bannissement + débannissement immédiat, purge des messages)",
    "ban": "Bannissement + suppression des messages (1 jour minimum)",
}


def get_hp_conf(guild_id: int) -> dict:

    conf = honeypot_config.setdefault(str(guild_id), {})

    conf.setdefault("sanction", "kick")
    conf.setdefault("channel_id", None)
    conf.setdefault("message_id", None)
    conf.setdefault("pieges", 0)

    return conf


def sauvegarder_hp():
    sauvegarder_json(HONEYPOT_FILE, honeypot_config)


def build_piege_embed(conf: dict) -> discord.Embed:

    libelle = SANCTIONS.get(conf["sanction"], "?")

    embed = ui.embed(
        title="Attention",
        description=f"Veuillez ne pas écrire dans ce salon. Tout message entraînera : **{libelle}**.",
        color=ui.ERREUR
    )
    embed.set_footer(text=f"{conf['pieges']} compte(s) détecté(s)")

    return embed


async def maj_message_piege(guild: discord.Guild, conf: dict):
    if not conf["channel_id"] or not conf["message_id"]:
        return

    salon = guild.get_channel(conf["channel_id"])

    if salon is None:
        return

    try:
        message = await salon.fetch_message(conf["message_id"])
        await message.edit(embed=build_piege_embed(conf))
    except Exception:
        pass


class HoneypotSanctionSelect(discord.ui.Select):

    def __init__(self, guild_id: int):

        conf = get_hp_conf(guild_id)

        options = [
            discord.SelectOption(label=libelle, value=code, default=(code == conf["sanction"]))
            for code, libelle in SANCTIONS.items()
        ]

        super().__init__(placeholder="Veuillez sélectionner la sanction appliquée", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):

        conf = get_hp_conf(self.view.guild_id)
        conf["sanction"] = self.values[0]
        sauvegarder_hp()

        await maj_message_piege(interaction.guild, conf)
        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class HoneypotResetConfirmView(discord.ui.View):

    def __init__(self, setup_view):
        super().__init__(timeout=60)
        self.setup_view = setup_view

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red, row=0)
    async def confirmer(self, interaction, button):

        honeypot_config[str(self.setup_view.guild_id)] = {
            "sanction": "kick", "channel_id": None, "message_id": None, "pieges": 0
        }
        sauvegarder_hp()

        await interaction.response.edit_message(
            content="🔄 Configuration réinitialisée (le salon existant n'a pas été supprimé).",
            embed=self.setup_view.build_embed(),
            view=self.setup_view
        )

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=0)
    async def annuler(self, interaction, button):
        await interaction.response.edit_message(
            content=None, embed=self.setup_view.build_embed(), view=self.setup_view
        )


class HoneypotSetupView(discord.ui.View):

    def __init__(self, guild_id: int):
        super().__init__(timeout=180)
        self.guild_id = guild_id
        self.add_item(HoneypotSanctionSelect(guild_id))

    def build_embed(self):

        conf = get_hp_conf(self.guild_id)
        salon_txt = f"<#{conf['channel_id']}>" if conf["channel_id"] else "*non défini*"

        return ui.embed(
            title="Configuration — Honeypot",
            description=(
                f"**Sanction appliquée :** {SANCTIONS.get(conf['sanction'], '?')}\n"
                f"**Salon piège :** {salon_txt}\n"
                f"**Comptes piégés :** {conf['pieges']}"
            ),
            color=ui.VIOLET
        )

    @discord.ui.button(label="Créer le salon piège", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=1)
    async def creer_salon(self, interaction: discord.Interaction, button):

        guild = interaction.guild
        conf = get_hp_conf(self.guild_id)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_messages=True, manage_channels=True
            ),
        }

        try:
            salon = await guild.create_text_channel(
                name="🚫-ne-pas-ecrire",
                overwrites=overwrites,
                reason="Création du salon piège (honeypot)"
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Permissions insuffisantes pour créer le salon (le bot a besoin de Gérer les salons).",
                ephemeral=True
            )
            return

        try:
            message = await salon.send(embed=build_piege_embed(conf))
        except discord.Forbidden:
            await interaction.response.send_message(
                f"⚠️ Salon {salon.mention} créé, mais impossible d'y envoyer le message d'avertissement.",
                ephemeral=True
            )
            return

        conf["channel_id"] = salon.id
        conf["message_id"] = message.id
        sauvegarder_hp()

        await interaction.response.edit_message(
            content=f"✓ Salon piège créé : {salon.mention}.",
            embed=self.build_embed(),
            view=self
        )

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=1)
    async def reinitialiser(self, interaction: discord.Interaction, button):

        await interaction.response.edit_message(
            content=None,
            embed=ui.embed(
                title="Réinitialiser le honeypot",
                description=(
                    "Cela remet la sanction par défaut, oublie le salon piège "
                    "configuré et remet le compteur de comptes piégés à zéro "
                    "(le salon lui-même n'est pas supprimé). Confirmer ?"
                ),
                color=ui.ERREUR
            ),
            view=HoneypotResetConfirmView(self)
        )

    @discord.ui.button(label="Tester", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=2)
    async def tester(self, interaction: discord.Interaction, button):

        conf = get_hp_conf(self.guild_id)

        if not conf["channel_id"]:
            await interaction.response.send_message(
                "⚠️ Veuillez d'abord configurer un salon piège avant de procéder au test.",
                ephemeral=True
            )
            return

        salon = interaction.guild.get_channel(conf["channel_id"])
        libelle = SANCTIONS.get(conf["sanction"], "?")

        await interaction.response.send_message(
            f"Si un message est envoyé dans {salon.mention if salon else 'le salon piège'}, "
            f"la sanction appliquée sera : **{libelle}**.\n"
            f"⚠️ Le propriétaire du serveur est toujours exempté (limitation Discord). "
            f"Veuillez tester avec un autre compte pour observer la sanction réelle.",
            ephemeral=True
        )


async def config_honeypot(interaction: discord.Interaction):

    view = HoneypotSetupView(interaction.guild_id)

    await interaction.response.send_message(
        embed=view.build_embed(),
        view=view,
        ephemeral=True
    )


class HoneypotCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):

        if message.author.bot or message.guild is None:
            return

        conf = honeypot_config.get(str(message.guild.id))

        if not conf or conf.get("channel_id") != message.channel.id:
            return

        membre = message.author

        if membre.id == message.guild.owner_id:
            return

        bot_top = message.guild.me.top_role if message.guild.me else None
        if bot_top is not None and isinstance(membre, discord.Member):
            if membre.top_role >= bot_top and membre.id != message.guild.owner_id:
                print(f"⚠️ Honeypot : {membre} au-dessus du bot, preuve conservée.")
                return

        try:
            await message.delete()
        except (discord.Forbidden, discord.NotFound):
            pass

        sanction = conf.get("sanction", "kick")
        raison = "Piège anti-raid : a écrit dans le salon d'avertissement."

        try:
            if sanction == "kick":
                await membre.kick(reason=raison)
            elif sanction == "softban":
                await message.guild.ban(membre, reason=raison, delete_message_seconds=86400)
                await message.guild.unban(membre, reason=raison)
            else:
                await message.guild.ban(membre, reason=raison, delete_message_seconds=86400)
        except discord.Forbidden:
            print(
                f"❌ Permissions insuffisantes pour sanctionner {membre} "
                f"(honeypot) sur le serveur {message.guild.name}."
            )
            return
        except discord.HTTPException as e:
            print(f"❌ Erreur lors de la sanction honeypot de {membre} : {e}")
            return

        conf["pieges"] = conf.get("pieges", 0) + 1
        sauvegarder_hp()

        await maj_message_piege(message.guild, conf)


async def setup(bot):
    await bot.add_cog(HoneypotCog(bot))
