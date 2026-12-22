## By j6hf - vocal_support.py
## Pas de betises avec mon bot

import asyncio
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import discord
from discord.ext import commands

from core import ui
from core.langue import t
from core.stockage import VOCAL_SUPPORT_FILE, sauvegarder_json, vocal_support_data


logger = logging.getLogger("mybot.vocal_support")
PHRASE_DEFAUT = "Bienvenue dans le salon support, vous serez bientôt pris en charge."
VOIX_DISPONIBLES = {
    "femme": ("Voix féminine", "fr-FR-DeniseNeural"),
    "homme": ("Voix masculine", "fr-FR-HenriNeural"),
    "eloise": ("Voix féminine douce", "fr-FR-EloiseNeural"),
}
APERCU_TEXTE = "Bienvenue dans le salon support. Voici un aperçu de ma voix."
VOIX_DEFAUT = "homme"
DELAI_ENTREE_DEFAUT = 3
DELAI_SORTIE_DEFAUT = 5
ANTI_SPAM_DEFAUT = 20
_VERROUS = {}
_DERNIERES_ANNONCES = {}
_TACHES_VOCAL = set()
_MENTIONS = re.compile(r"<@!?\d+>|<@&\d+>|<#\d+>")


def get_conf(guild_id: int) -> dict:
    conf = vocal_support_data.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        vocal_support_data[str(guild_id)] = conf
    conf["actif"] = conf.get("actif") is True
    try:
        salon_id = int(conf.get("salon_id"))
        conf["salon_id"] = salon_id if salon_id > 0 else None
    except (TypeError, ValueError):
        conf["salon_id"] = None
    phrase = conf.get("phrase")
    conf["phrase"] = phrase[:240].strip() if isinstance(phrase, str) and phrase.strip() else t(guild_id, "vocal.default_greeting")
    try:
        auteur_id = int(conf.get("phrase_auteur_id"))
        conf["phrase_auteur_id"] = auteur_id if auteur_id > 0 else None
    except (TypeError, ValueError):
        conf["phrase_auteur_id"] = None
    try:
        auteur_voix = int(conf.get("voix_auteur_id"))
        conf["voix_auteur_id"] = auteur_voix if auteur_voix > 0 else None
    except (TypeError, ValueError):
        conf["voix_auteur_id"] = None
    conf.setdefault("voix", VOIX_DEFAUT)
    for cle, defaut, minimum, maximum in (
        ("delai_entree", DELAI_ENTREE_DEFAUT, 1, 10),
        ("delai_sortie", DELAI_SORTIE_DEFAUT, 1, 15),
        ("anti_spam", ANTI_SPAM_DEFAUT, 10, 120),
    ):
        try:
            conf[cle] = max(minimum, min(maximum, int(conf.get(cle, defaut))))
        except (TypeError, ValueError):
            conf[cle] = defaut
    if conf.get("voix") not in VOIX_DISPONIBLES or not conf["voix_auteur_id"]:
        conf["voix"] = VOIX_DEFAUT
        conf["voix_auteur_id"] = None
    return conf


def _sauvegarder():
    sauvegarder_json(VOCAL_SUPPORT_FILE, vocal_support_data)


def _a_acces_premium(user_id: int) -> bool:
    from cogs.premium import est_premium_personne
    from cogs.proprietaire_bot import est_owner_bot
    return est_premium_personne(user_id) or est_owner_bot(user_id)


def _voix_active(conf: dict) -> str:
    return conf.get("voix") if conf.get("voix") in VOIX_DISPONIBLES else VOIX_DEFAUT


def _phrase_active(conf: dict, guild_id: int) -> str:
    auteur_id = conf.get("phrase_auteur_id")
    if auteur_id and not _a_acces_premium(auteur_id):
        return t(guild_id, "vocal.default_greeting")
    if not auteur_id:
        return t(guild_id, "vocal.default_greeting")
    phrase = conf.get("phrase")
    return phrase.strip()[:240] if isinstance(phrase, str) and phrase.strip() else t(guild_id, "vocal.default_greeting")


def _nettoyer_phrase(texte: str) -> str:
    texte = _MENTIONS.sub(" ", texte)
    texte = texte.replace("@everyone", "tout le monde").replace("@here", "les membres présents")
    return re.sub(r"\s+", " ", texte).strip()[:240]


def _embed_config(guild: discord.Guild) -> discord.Embed:
    conf = get_conf(guild.id)
    salon = guild.get_channel(conf.get("salon_id")) if conf.get("salon_id") else None
    nom_voix = VOIX_DISPONIBLES[_voix_active(conf)][0]
    premium_phrase = bool(conf.get("phrase_auteur_id") and _a_acces_premium(conf["phrase_auteur_id"]))
    statut = t(guild.id, "vocal.enabled" if conf.get("actif") else "vocal.disabled")
    destination = salon.mention if isinstance(salon, discord.VoiceChannel) else "Aucun salon choisi"
    destination = destination if salon is not None else t(guild.id, "vocal.no_channel")
    phrase = discord.utils.escape_markdown(_phrase_active(conf, guild.id))
    embed = ui.embed(
        t(guild.id, "vocal.title"),
        t(guild.id, "vocal.description"),
        sous_titre=t(guild.id, "vocal.subtitle"),
    )
    embed.add_field(name=ui.champ(t(guild.id, "vocal.state")), value=f"**{statut}**", inline=True)
    embed.add_field(name=ui.champ(t(guild.id, "vocal.channel")), value=destination, inline=True)
    embed.add_field(name=ui.champ(t(guild.id, "vocal.voice")), value=nom_voix, inline=True)
    embed.add_field(
        name=ui.champ(t(guild.id, "vocal.delays")),
        value=" · ".join((
            t(guild.id, "vocal.delay_join", value=conf["delai_entree"]),
            t(guild.id, "vocal.delay_leave", value=conf["delai_sortie"]),
            t(guild.id, "vocal.antispam", value=conf["anti_spam"]),
        )),
        inline=False,
    )
    embed.add_field(
        name=ui.champ(t(guild.id, "vocal.phrase")),
        value=f"{phrase}\n-# {t(guild.id, 'vocal.custom_premium' if premium_phrase else 'vocal.standard_phrase')}",
        inline=False,
    )
    embed.set_footer(text=t(guild.id, "vocal.footer"))
    return embed


async def _autoriser(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        await interaction.response.send_message(t(None, "common.server_only"), ephemeral=True)
        return False
    try:
        from cogs.permissions import acces_panneau
        ok, raison = acces_panneau(interaction, "config.vocalsupport")
    except Exception:
        ok, raison = False, t(interaction.guild.id, "common.access_denied")
    if not ok:
        await interaction.response.send_message(raison or t(interaction.guild.id, "common.access_denied"), ephemeral=True)
        return False
    return True


def _nouvelle_vue(guild: discord.Guild, auteur_id: int) -> "VocalSupportView":
    return VocalSupportView(guild, auteur_id)


def _resoudre_salon_vocal(guild: discord.Guild, selection) -> discord.VoiceChannel | None:
    try:
        salon_id = int(selection.id)
    except (AttributeError, TypeError, ValueError):
        return None
    salon = guild.get_channel(salon_id)
    return salon if isinstance(salon, discord.VoiceChannel) else None


def _premier_humain_dans_salon(channel: discord.VoiceChannel, membre_id: int) -> bool:
    return not any(
        not membre.bot and membre.id != membre_id
        for membre in channel.members
    )


class SalonVocalSelect(discord.ui.ChannelSelect):
    def __init__(self, guild_id: int):
        super().__init__(
            placeholder=t(guild_id, "vocal.select_channel"),
            channel_types=[discord.ChannelType.voice],
            min_values=1,
            max_values=1,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        if not await _autoriser(interaction):
            return
        salon = _resoudre_salon_vocal(interaction.guild, self.values[0])
        if salon is None:
            await interaction.response.send_message(t(interaction.guild.id, "vocal.select_channel"), ephemeral=True)
            return
        conf = get_conf(interaction.guild.id)
        conf["salon_id"] = salon.id
        _sauvegarder()
        await interaction.response.edit_message(
            embed=_embed_config(interaction.guild),
            view=_nouvelle_vue(interaction.guild, interaction.user.id),
        )


class VoixSelect(discord.ui.Select):
    def __init__(self, guild_id: int):
        conf = get_conf(guild_id)
        voix_active = _voix_active(conf)
        super().__init__(
            placeholder=t(guild_id, "vocal.select_voice"),
            options=[
                discord.SelectOption(label=nom, value=cle, default=cle == voix_active)
                for cle, (nom, _) in VOIX_DISPONIBLES.items()
            ],
            min_values=1,
            max_values=1,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        if not await _autoriser(interaction):
            return
        voix = self.values[0]
        if voix not in VOIX_DISPONIBLES:
            await interaction.response.send_message(
                t(interaction.guild.id, "vocal.premium_only"), ephemeral=True
            )
            return
        conf = get_conf(interaction.guild.id)
        conf["voix"] = voix
        conf["voix_auteur_id"] = interaction.user.id
        _sauvegarder()
        await interaction.response.edit_message(
            embed=_embed_config(interaction.guild),
            view=_nouvelle_vue(interaction.guild, interaction.user.id),
        )


class PhraseModal(discord.ui.Modal, title="Phrase VocalSupport"):
    def __init__(self, auteur_id: int, guild_id: int):
        super().__init__(timeout=180)
        self.auteur_id = auteur_id
        self.title = t(guild_id, "vocal.phrase_title")
        self.phrase = discord.ui.TextInput(
            label=None,
            placeholder=t(guild_id, "vocal.default_greeting"),
            default=_phrase_active(get_conf(guild_id), guild_id),
            max_length=240,
            required=True,
            style=discord.TextStyle.paragraph,
        )
        self.add_item(discord.ui.Label(
            text=t(guild_id, "vocal.phrase_label"),
            component=self.phrase,
        ))

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None or interaction.user.id != self.auteur_id:
            await interaction.response.send_message(t(interaction.guild_id, "common.form_not_yours"), ephemeral=True)
            return
        if not await _autoriser(interaction):
            return
        if not _a_acces_premium(interaction.user.id):
            await interaction.response.send_message(
                t(interaction.guild.id, "vocal.premium_only"), ephemeral=True
            )
            return
        phrase = _nettoyer_phrase(self.phrase.value)
        if not phrase:
            await interaction.response.send_message(t(interaction.guild.id, "vocal.empty_phrase"), ephemeral=True)
            return
        conf = get_conf(interaction.guild.id)
        conf["phrase"] = phrase
        conf["phrase_auteur_id"] = interaction.user.id
        _sauvegarder()
        await interaction.response.send_message(
            embed=_embed_config(interaction.guild),
            view=_nouvelle_vue(interaction.guild, interaction.user.id),
            ephemeral=True,
        )


class DelaisModal(discord.ui.Modal, title="Délais VocalSupport"):
    def __init__(self, auteur_id: int, conf: dict, guild_id: int):
        super().__init__(timeout=180)
        self.auteur_id = auteur_id
        self.title = t(guild_id, "vocal.delays_title")
        self.entree = discord.ui.TextInput(label=None, max_length=2, default=str(conf["delai_entree"]))
        self.sortie = discord.ui.TextInput(label=None, max_length=2, default=str(conf["delai_sortie"]))
        self.anti_spam = discord.ui.TextInput(label=None, max_length=3, default=str(conf["anti_spam"]))
        for texte, composant in (
            (t(guild_id, "vocal.delay_join_label"), self.entree),
            (t(guild_id, "vocal.delay_leave_label"), self.sortie),
            (t(guild_id, "vocal.antispam_label"), self.anti_spam),
        ):
            self.add_item(discord.ui.Label(text=texte, component=composant))

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None or interaction.user.id != self.auteur_id:
            await interaction.response.send_message(t(interaction.guild_id, "common.form_not_yours"), ephemeral=True)
            return
        if not await _autoriser(interaction):
            return
        try:
            entree = int(self.entree.value)
            sortie = int(self.sortie.value)
            anti_spam = int(self.anti_spam.value)
            if not 1 <= entree <= 10 or not 1 <= sortie <= 15 or not 10 <= anti_spam <= 120:
                raise ValueError
        except (TypeError, ValueError):
            await interaction.response.send_message(
                t(interaction.guild.id, "vocal.invalid_delays"), ephemeral=True
            )
            return
        conf = get_conf(interaction.guild.id)
        conf.update({"delai_entree": entree, "delai_sortie": sortie, "anti_spam": anti_spam})
        _sauvegarder()
        await interaction.response.send_message(
            embed=_embed_config(interaction.guild),
            view=_nouvelle_vue(interaction.guild, interaction.user.id),
            ephemeral=True,
        )


class VocalSupportView(discord.ui.View):
    def __init__(self, guild: discord.Guild, auteur_id: int):
        super().__init__(timeout=300)
        self.guild = guild
        self.auteur_id = auteur_id
        conf = get_conf(guild.id)
        self.add_item(SalonVocalSelect(guild.id))
        self.add_item(VoixSelect(guild.id))
        self.add_item(self.ActiverButton(guild.id, conf.get("actif", False)))
        self.add_item(self.PhraseButton(guild.id, not _a_acces_premium(auteur_id)))
        self.add_item(self.DelaisButton(guild.id))
        self.add_item(self.TestButton(guild.id))
        self.add_item(self.PingVocalButton(guild.id))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.auteur_id:
            await interaction.response.send_message(t(interaction.guild_id, "common.not_your_panel"), ephemeral=True)
            return False
        return await _autoriser(interaction)

    class ActiverButton(discord.ui.Button):
        def __init__(self, guild_id: int, actif: bool):
            super().__init__(
                label=t(guild_id, "vocal.disable" if actif else "vocal.enable"),
                emoji=ui.icone("cross" if actif else "check"),
                style=discord.ButtonStyle.danger if actif else discord.ButtonStyle.success,
                row=2,
            )

        async def callback(self, interaction: discord.Interaction):
            conf = get_conf(interaction.guild.id)
            if not conf.get("salon_id"):
                await interaction.response.send_message(t(interaction.guild.id, "vocal.choose_channel_first"), ephemeral=True)
                return
            salon = interaction.guild.get_channel(conf["salon_id"])
            if not isinstance(salon, discord.VoiceChannel):
                conf["actif"] = False
                conf["salon_id"] = None
                _sauvegarder()
                await interaction.response.send_message(t(interaction.guild.id, "vocal.channel_missing"), ephemeral=True)
                return
            if not conf.get("actif"):
                bot_member = interaction.guild.me
                permissions = salon.permissions_for(bot_member) if bot_member else None
                if permissions is None or not permissions.connect or not permissions.speak:
                    await interaction.response.send_message(
                        t(interaction.guild.id, "vocal.permissions_missing"),
                        ephemeral=True,
                    )
                    return
            conf["actif"] = not conf.get("actif", False)
            _sauvegarder()
            await interaction.response.edit_message(
                embed=_embed_config(interaction.guild),
                view=_nouvelle_vue(interaction.guild, interaction.user.id),
            )

    class PhraseButton(discord.ui.Button):
        def __init__(self, guild_id: int, verrouille: bool):
            super().__init__(
                label=t(guild_id, "vocal.customize"),
                emoji=ui.icone("pencil"),
                style=discord.ButtonStyle.primary,
                disabled=verrouille,
                row=2,
            )

        async def callback(self, interaction: discord.Interaction):
            if not _a_acces_premium(interaction.user.id):
                await interaction.response.send_message(
                    t(interaction.guild.id, "vocal.premium_only"), ephemeral=True
                )
                return
            await interaction.response.send_modal(PhraseModal(interaction.user.id, interaction.guild.id))

    class DelaisButton(discord.ui.Button):
        def __init__(self, guild_id: int):
            super().__init__(label=t(guild_id, "vocal.delays_button"), emoji=ui.icone("clock"), row=3)

        async def callback(self, interaction: discord.Interaction):
            await interaction.response.send_modal(DelaisModal(interaction.user.id, get_conf(interaction.guild.id), interaction.guild.id))

    class TestButton(discord.ui.Button):
        def __init__(self, guild_id: int):
            super().__init__(label=t(guild_id, "vocal.test"), emoji=ui.icone("mic"), row=3)

        async def callback(self, interaction: discord.Interaction):
            conf = get_conf(interaction.guild.id)
            channel = interaction.guild.get_channel(conf.get("salon_id")) if conf.get("salon_id") else None
            member_channel = getattr(getattr(interaction.user, "voice", None), "channel", None)
            if not isinstance(channel, discord.VoiceChannel):
                await interaction.response.send_message(t(interaction.guild.id, "vocal.choose_channel_first"), ephemeral=True)
                return
            if member_channel is None or member_channel.id != channel.id:
                await interaction.response.send_message(
                    t(interaction.guild.id, "vocal.join_for_test", channel=channel.mention), ephemeral=True
                )
                return
            await interaction.response.defer(ephemeral=True, thinking=True)
            resultat = await _jouer_annonce(
                interaction.guild,
                channel,
                _phrase_active(conf, interaction.guild.id),
                VOIX_DISPONIBLES[_voix_active(conf)][1],
                conf["delai_sortie"],
                delai_entree=0,
                membre_id=interaction.user.id,
                appliquer_anti_spam=False,
            )
            await interaction.followup.send(resultat, ephemeral=True)

    class PingVocalButton(discord.ui.Button):
        def __init__(self, guild_id: int):
            super().__init__(
                label=t(guild_id, "vocal.staff_alerts"),
                emoji=ui.icone("bell"),
                row=3,
            )

        async def callback(self, interaction: discord.Interaction):
            from cogs.pingvocal import pingvocal
            await pingvocal(interaction)


async def _generer_audio(texte: str, voix: str, chemin: Path):
    import edge_tts
    communicate = edge_tts.Communicate(texte, voix, rate="+0%", volume="+0%")
    await communicate.save(str(chemin))


def _resoudre_ffmpeg() -> str | None:
    ffmpeg = os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


async def apercu_audio(voix: str, phrase: str | None = None) -> bytes:
    voix_id = VOIX_DISPONIBLES.get(voix, VOIX_DISPONIBLES[VOIX_DEFAUT])[1]
    texte = _nettoyer_phrase(phrase or "") or APERCU_TEXTE
    with tempfile.TemporaryDirectory(prefix="vocal-apercu-") as dossier:
        chemin = Path(dossier) / "apercu.mp3"
        await asyncio.wait_for(_generer_audio(texte, voix_id, chemin), timeout=25)
        if not chemin.exists() or chemin.stat().st_size < 1000:
            raise RuntimeError("Aperçu audio vide")
        return chemin.read_bytes()


async def _jouer_annonce(
    guild: discord.Guild,
    channel: discord.VoiceChannel,
    phrase: str,
    voix: str,
    delai_sortie: int,
    *,
    delai_entree: int = DELAI_ENTREE_DEFAUT,
    membre_id: int | None = None,
    appliquer_anti_spam: bool = True,
) -> str:
    guild_id = guild.id
    lock = _VERROUS.setdefault(guild_id, asyncio.Lock())
    if lock.locked():
        return t(guild_id, "vocal.already_playing")
    async with lock:
        conf = get_conf(guild_id)
        maintenant = time.monotonic()
        cooldown = max(10, min(120, int(conf.get("anti_spam", ANTI_SPAM_DEFAUT))))
        derniere_annonce = _DERNIERES_ANNONCES.get(guild_id)
        if appliquer_anti_spam and derniere_annonce is not None and maintenant - derniere_annonce < cooldown:
            return t(guild_id, "vocal.cooldown")
        existant = guild.voice_client
        if existant is not None and existant.is_connected():
            return t(guild_id, "vocal.bot_busy")
        if existant is not None:
            try:
                await existant.disconnect(force=True)
            except (discord.HTTPException, discord.ClientException):
                pass
        if delai_entree:
            await asyncio.sleep(delai_entree)
        if membre_id:
            membre = guild.get_member(membre_id)
            if membre is None or getattr(getattr(membre, "voice", None), "channel", None) is None:
                return t(guild_id, "vocal.member_left")
            if membre.voice.channel.id != channel.id:
                return t(guild_id, "vocal.member_moved")
        if not any(not membre.bot for membre in channel.members):
            return t(guild_id, "vocal.empty_channel")
        bot_member = guild.me
        if bot_member is None:
            return t(guild_id, "vocal.bot_not_ready")
        permissions = channel.permissions_for(bot_member)
        if not permissions.connect or not permissions.speak:
            return t(guild_id, "vocal.permissions_required")
        ffmpeg = _resoudre_ffmpeg()
        if not ffmpeg:
            logger.warning("FFmpeg introuvable pour l’annonce du serveur %s", guild_id)
            return t(guild_id, "vocal.ffmpeg_missing")
        if appliquer_anti_spam:
            _DERNIERES_ANNONCES[guild_id] = time.monotonic()
        voice_client = None
        try:
            with tempfile.TemporaryDirectory(prefix=f"vocal-support-{guild_id}-") as dossier:
                audio_path = Path(dossier) / "annonce.mp3"
                await asyncio.wait_for(_generer_audio(phrase, voix, audio_path), timeout=25)
                if not audio_path.exists() or audio_path.stat().st_size < 1000:
                    logger.warning("Audio vide pour l’annonce VocalSupport du serveur %s", guild_id)
                    return t(guild_id, "vocal.playback_error")
                if membre_id:
                    membre = guild.get_member(membre_id)
                    if membre is None or getattr(getattr(membre, "voice", None), "channel", None) is None:
                        return "Le membre a quitté le salon avant l’annonce."
                    if membre.voice.channel.id != channel.id:
                        return "Le membre a changé de salon avant l’annonce."
                voice_client = await channel.connect(
                    timeout=30, reconnect=False, self_deaf=True
                )
                connecte = await voice_client.wait_until_connected(timeout=20)
                if not connecte or not voice_client.is_connected():
                    logger.warning("Nouvelle tentative de connexion vocale pour le serveur %s", guild_id)
                    try:
                        await voice_client.disconnect(force=True)
                    except (discord.HTTPException, discord.ClientException):
                        pass
                    await asyncio.sleep(1.5)
                    voice_client = await channel.connect(
                        timeout=30, reconnect=False, self_deaf=True
                    )
                    connecte = await voice_client.wait_until_connected(timeout=20)
                if not connecte or not voice_client.is_connected():
                    logger.warning("Connexion vocale non prête pour le serveur %s", guild_id)
                    return t(guild_id, "vocal.playback_error")
                source = discord.FFmpegPCMAudio(
                    str(audio_path),
                    executable=ffmpeg,
                    before_options="-nostdin",
                    options="-vn -loglevel error -af volume=1.5",
                )
                loop = asyncio.get_running_loop()
                termine = loop.create_future()

                def apres_lecture(erreur):
                    def notifier():
                        if not termine.done():
                            termine.set_result(erreur)
                    loop.call_soon_threadsafe(notifier)

                voice_client.play(source, after=apres_lecture)
                erreur = await asyncio.wait_for(termine, timeout=45)
                if erreur:
                    raise erreur
                logger.info("Annonce vocale jouée sur le serveur %s", guild_id)
                await asyncio.sleep(max(1, min(15, int(delai_sortie))))
            return t(guild_id, "vocal.done")
        except asyncio.TimeoutError:
            logger.warning("Délai dépassé pendant l’annonce VocalSupport du serveur %s", guild_id)
            return t(guild_id, "vocal.timeout")
        except Exception:
            logger.exception("Annonce VocalSupport impossible pour le serveur %s", guild_id)
            return t(guild_id, "vocal.playback_error")
        finally:
            if voice_client is not None and not voice_client.is_connected():
                voice_client = None
            if voice_client is not None:
                try:
                    await voice_client.disconnect(force=True)
                except (discord.HTTPException, discord.ClientException):
                    pass


class VocalSupportCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, membre: discord.Member, avant: discord.VoiceState, apres: discord.VoiceState):
        if membre.bot or membre.guild is None:
            return
        conf = get_conf(membre.guild.id)
        if not conf.get("actif") or not conf.get("salon_id"):
            return
        if apres.channel is None or apres.channel.id != conf.get("salon_id"):
            return
        if avant.channel is not None and avant.channel.id == apres.channel.id:
            return
        if not _premier_humain_dans_salon(apres.channel, membre.id):
            return
        phrase = _phrase_active(conf, membre.guild.id)
        voix = VOIX_DISPONIBLES[_voix_active(conf)][1]
        tache = asyncio.create_task(
            _jouer_annonce(
                membre.guild,
                apres.channel,
                phrase,
                voix,
                conf["delai_sortie"],
                delai_entree=conf["delai_entree"],
                membre_id=membre.id,
            )
        )
        _TACHES_VOCAL.add(tache)
        tache.add_done_callback(_TACHES_VOCAL.discard)


async def config_vocal_support(interaction: discord.Interaction):
    if not await _autoriser(interaction):
        return
    view = VocalSupportView(interaction.guild, interaction.user.id)
    await interaction.response.send_message(
        embed=_embed_config(interaction.guild),
        view=view,
        ephemeral=True,
    )


async def setup(bot: commands.Bot):
    await bot.add_cog(VocalSupportCog(bot))
