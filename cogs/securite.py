## By j6hf - securite.py
## Pas de betises avec mon bot

import discord
from discord.ext import commands, tasks

from securite import incidents, stockage
from securite.protections import destruction, membres, messages

FLUSH_SECONDES = 2
ENTRETIEN_MINUTES = 15


class SecuriteCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self._tours = 0
        self._entretiens = ENTRETIEN_MINUTES


    async def cog_load(self):
        try:
            stockage.migrer()
        except Exception as e:
            print(f"⚠️ Sécurité : migration en échec : {e}")

        self._boucle.start()

    async def cog_unload(self):
        try:
            self._boucle.cancel()
        except Exception:
            pass
        try:
            stockage.flush_securite()
        except Exception:
            pass


    @tasks.loop(seconds=FLUSH_SECONDES)
    async def _boucle(self):
        self._tours += 1
        try:
            stockage.flush_all()
        except Exception as e:
            print(f"⚠️ Sécurité : flush en échec : {e}")

        self._entretiens += FLUSH_SECONDES
        if self._entretiens >= ENTRETIEN_MINUTES * 60:
            self._entretiens = 0
            await self._entretien()

    @_boucle.before_loop
    async def _avant_boucle(self):
        await self.bot.wait_until_ready()

    async def _entretien(self) -> None:
        try:
            incidents.entretien()
        except Exception as e:
            print(f"⚠️ Sécurité : entretien incidents : {e}")

        gids = set()
        try:
            gids.update(int(g) for g in
                        stockage.etats().get("serveurs", {}).keys())
        except Exception:
            pass
        for guild in self.bot.guilds:
            gids.add(guild.id)
        for gid in gids:
            try:
                if incidents.tick_renfort(gid):
                    stockage.ajouter_historique(
                        gid, "renfort", "Renfort automatique terminé "
                                         "(retour aux seuils normaux).")
            except Exception:
                continue

        try:
            messages.purger_memoire()
            membres.purger_memoire()
            destruction.purger_memoire()
        except Exception as e:
            print(f"⚠️ Sécurité : entretien mémoires : {e}")


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.guild is None:
            return
        try:
            await messages.traiter_message(self.bot, message)
        except Exception as e:
            print(f"⚠️ Sécurité (on_message) : {e}")

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message,
                              after: discord.Message):
        if after.guild is None:
            return
        try:
            await messages.traiter_edition(self.bot, before, after)
        except Exception as e:
            print(f"⚠️ Sécurité (on_message_edit) : {e}")


    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.id == self.bot.user.id:
            return
        try:
            await membres.traiter_arrivee(self.bot, member)
        except Exception as e:
            print(f"⚠️ Sécurité (on_member_join) : {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        try:
            await membres.traiter_depart(self.bot, member)
        except Exception as e:
            print(f"⚠️ Sécurité (on_member_remove) : {e}")


    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        try:
            await destruction.traiter_audit_log(self.bot, entry)
        except Exception as e:
            print(f"⚠️ Sécurité (on_audit_log_entry_create) : {e}")


    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        try:
            membres.purger_serveur(guild.id)
            messages.purger_serveur(guild.id)
            destruction.purger_serveur(guild.id)
        except Exception as e:
            print(f"⚠️ Sécurité (on_guild_remove) : {e}")


async def setup(bot):
    await bot.add_cog(SecuriteCog(bot))

