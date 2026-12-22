## By j6hf - compte.py
## Pas de betises avec mon bot

import discord
from aiohttp import web

from dashboard.constantes import LOGGER
from dashboard.droits import est_administrateur


class Compte:
    async def _serveurs_administres(self, session):
        user_id = int(session["user"]["id"])
        guilds = []
        for item in session["guilds"]:
            guild = self.bot.get_guild(int(item["id"]))
            if guild is None:
                continue
            try:
                member = await guild.fetch_member(user_id)
            except discord.NotFound:
                continue
            except discord.HTTPException as exc:
                LOGGER.exception("Impossible de vérifier l’accès au serveur %s", guild.id)
                raise web.HTTPBadGateway(
                    text="Impossible de vérifier vos permissions Discord."
                ) from exc
            if est_administrateur(guild, member):
                guilds.append(guild)
        return guilds

    async def _delete_account_data(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guilds = await self._serveurs_administres(session)
        from cogs.confidentialite import purger_serveur

        for guild in guilds:
            try:
                purger_serveur(guild.id)
                self._remove_captcha_fingerprints(guild.id)
            except Exception as exc:
                LOGGER.exception("Impossible de supprimer les données du serveur %s", guild.id)
                raise web.HTTPInternalServerError(
                    text="La suppression des données n’a pas pu être terminée."
                ) from exc
            LOGGER.warning(
                "Données du serveur %s supprimées depuis le dashboard par %s.",
                guild.id,
                session["user"]["id"],
            )
        return web.json_response({"ok": True, "servers": len(guilds)})
