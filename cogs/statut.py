## By j6hf - statut.py
## Pas de betises avec mon bot

import asyncio
import logging

import discord
from discord.ext import commands, tasks

from core.configuration_globale import ACTIVITY_CONFIG, BOT_CONFIG, FOUNDER_CONFIG

LOGGER = logging.getLogger("mybot.activity")
PAUSE_REESSAI_S = 60
SURVEILLANCE_SECONDES = 5


def _fondateurs() -> set:
    resultat = set()
    for valeur in FOUNDER_CONFIG.get("userid", []):
        try:
            resultat.add(int(valeur))
        except (TypeError, ValueError):
            continue
    return resultat


def formater_statut(bot, template: str) -> str:
    serveurs = len(bot.guilds)
    membres_uniques = len({member.id for member in bot.get_all_members()})
    return template.format(
        servers=serveurs,
        members=membres_uniques,
        servers_ttlcount=serveurs,
        members_ttlcount=membres_uniques,
        support_server=ACTIVITY_CONFIG["support_server"],
        prefix="/help",
    )[:128]


class StatutCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._index = 0
        self._echecs_presence = 0
        self._echecs_vocal = 0
        self._voice_lock = asyncio.Lock()

    async def cog_load(self):
        if not self.alterner.is_running():
            self.alterner.change_interval(seconds=ACTIVITY_CONFIG["rotation_seconds"])
            self.alterner.start()
        if not self.surveiller_vocal.is_running():
            self.surveiller_vocal.start()

    def cog_unload(self):
        self.alterner.cancel()
        self.surveiller_vocal.cancel()

    def _salon_support(self):
        channel_id = ACTIVITY_CONFIG.get("support_voice_channel_id")
        if not channel_id:
            return None, None
        try:
            guild = self.bot.get_guild(int(ACTIVITY_CONFIG["support_guild_id"]))
            if guild is None:
                return None, None
            channel = guild.get_channel(int(channel_id))
        except (TypeError, ValueError):
            return None, None
        if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
            return None, None
        return guild, channel

    @tasks.loop(seconds=60)
    async def alterner(self):
        if BOT_CONFIG["status"] == "En Maintenance":
            try:
                await self.bot.change_presence(
                    activity=discord.Game(name="En maintenance")
                )
                self._echecs_presence = 0
            except (discord.HTTPException, RuntimeError, ValueError):
                self._echecs_presence += 1
                if self._echecs_presence == 1:
                    LOGGER.exception("La mise à jour de la présence Discord a échoué.")
            return
        statuses = ACTIVITY_CONFIG["statuses"]
        if not statuses:
            return
        status = statuses[self._index % len(statuses)]
        self._index += 1
        try:
            text = formater_statut(self.bot, status)
        except (KeyError, ValueError) as error:
            LOGGER.error("Modèle de statut invalide %r : %s", status, error)
            return
        try:
            await self.bot.change_presence(activity=discord.Game(name=text))
            self._echecs_presence = 0
        except (discord.HTTPException, RuntimeError, ValueError, IndexError):
            self._echecs_presence += 1
            if self._echecs_presence == 1:
                LOGGER.exception("La mise à jour de la présence Discord a échoué.")
            await asyncio.sleep(min(PAUSE_REESSAI_S * self._echecs_presence, 300))

    @alterner.before_loop
    async def avant_alterner(self):
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=SURVEILLANCE_SECONDES)
    async def surveiller_vocal(self):
        guild, channel = self._salon_support()
        if guild is None:
            return
        try:
            await self._connecter_vocal_support()
        except (discord.DiscordException, PermissionError, RuntimeError, ValueError):
            if self._echecs_vocal == 0:
                LOGGER.exception("Connexion au salon vocal du support impossible.")
            self._echecs_vocal += 1
            return
        self._echecs_vocal = 0
        await self._expulser_intrus(guild, channel)

    @surveiller_vocal.before_loop
    async def avant_surveiller_vocal(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_ready(self):
        try:
            await self._connecter_vocal_support()
        except (discord.DiscordException, PermissionError, RuntimeError, ValueError):
            if self._echecs_vocal == 0:
                LOGGER.exception("Connexion au salon vocal du support impossible.")
            self._echecs_vocal += 1

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if after.channel is None:
            return
        guild, channel = self._salon_support()
        if guild is None or after.channel.id != channel.id:
            return
        if member.guild is None or member.guild.id != guild.id:
            return
        bot_id = self.bot.user.id if self.bot.user else 0
        if member.id == bot_id or member.id in _fondateurs():
            return
        try:
            await member.move_to(None, reason="Salon vocal réservé au bot")
        except discord.HTTPException:
            pass

    async def _expulser_intrus(self, guild, channel) -> None:
        fondateurs = _fondateurs()
        bot_id = self.bot.user.id if self.bot.user else 0
        for member in list(getattr(channel, "members", ()) or ()):
            if member.id == bot_id or member.id in fondateurs:
                continue
            try:
                await member.move_to(None, reason="Salon vocal réservé au bot")
            except discord.HTTPException:
                continue

    async def _connecter_vocal_support(self) -> None:
        guild, channel = self._salon_support()
        if guild is None:
            return
        async with self._voice_lock:
            guild, channel = self._salon_support()
            if guild is None:
                return
            member = guild.me
            if member is None or not channel.permissions_for(member).connect:
                raise PermissionError("Le bot n’a pas la permission de rejoindre le salon vocal support.")

            voice_client = guild.voice_client
            if voice_client is not None and voice_client.is_connected():
                if voice_client.channel and voice_client.channel.id == channel.id:
                    etat = member.voice
                    if etat is not None and (not etat.self_mute or not etat.self_deaf):
                        await guild.change_voice_state(channel=channel, self_mute=True, self_deaf=True)
                    return
                await voice_client.disconnect(force=True)
                await asyncio.sleep(1.0)

            await channel.connect(timeout=12, reconnect=True, self_mute=True, self_deaf=True)


async def setup(bot):
    await bot.add_cog(StatutCog(bot))
