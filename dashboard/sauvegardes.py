## By j6hf - sauvegardes.py
## Pas de betises avec mon bot

import re

from aiohttp import web

from dashboard.authentification import url_image_discord
from dashboard.droits import journaliser


def _date(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _icone(guild):
    return guild.icon.with_size(128).url if guild.icon is not None else None


def _identifiant_sauvegarde(request):
    backup_id = request.match_info.get("backup_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", backup_id):
        raise web.HTTPNotFound(text="Sauvegarde introuvable.")
    return backup_id


class Sauvegardes:
    async def _backups_list(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session, match_name="serverid")
        from core.stockage_sauvegardes import lister_backups_createur

        return web.json_response({
            "server": {"id": str(guild.id), "name": guild.name, "icon_url": _icone(guild)},
            "backups": [
                {
                    "id": str(item.get("backup_id") or ""),
                    "name": str(item.get("backup_name") or ""),
                    "created_at": _date(item.get("created_at")),
                }
                for item in lister_backups_createur(guild.id, session["user"]["id"])
            ],
            "csrf": session["csrf"],
        })

    async def _backup_delete(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(
            request, session, match_name="serverid", require_administrator=True
        )
        from core.stockage_sauvegardes import (
            backup_appartient_a,
            obtenir_backup,
            supprimer_backup,
        )

        backup_id = _identifiant_sauvegarde(request)
        user_id = session["user"]["id"]
        backup = obtenir_backup(guild.id, backup_id)
        if (
            backup is None
            or not backup_appartient_a(backup, user_id)
            or not supprimer_backup(guild.id, backup_id)
        ):
            raise web.HTTPNotFound(text="Sauvegarde introuvable.")
        journaliser(guild.id, user_id, "backup", f"sauvegarde supprimée {backup_id}")
        return web.json_response({"ok": True, "csrf": session["csrf"]})

    def _backup_server(self, item, session):
        server_id = str(item.get("server_id") or "")
        guild = self.bot.get_guild(int(server_id)) if server_id.isdecimal() else None
        if guild is not None:
            return {"id": str(guild.id), "name": guild.name, "icon_url": _icone(guild)}
        connu = next(
            (entry for entry in session["guilds"] if entry["id"] == server_id),
            {},
        )
        return {
            "id": server_id,
            "name": str(item.get("server_name") or connu.get("name") or server_id or "Serveur"),
            "icon_url": url_image_discord("icons", server_id, connu.get("icon"), 128),
        }

    async def _user_backups(self, request):
        session = self._session(request)
        user_id = session["user"]["id"]
        from cogs.premium import est_premium_personne
        from core.stockage_sauvegardes import limite_backups, lister_backups_utilisateur

        backups = [
            {
                "id": str(item.get("backup_id") or ""),
                "name": str(item.get("backup_name") or ""),
                "created_at": _date(item.get("created_at")),
                "server": self._backup_server(item, session),
            }
            for item in lister_backups_utilisateur(user_id)
        ]
        return web.json_response({
            "backups": backups,
            "limite": limite_backups(user_id),
            "utilisees": len(backups),
            "premium": bool(est_premium_personne(user_id)),
            "csrf": session["csrf"],
        })

    async def _user_backup_delete(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        from core.stockage_sauvegardes import supprimer_backup_utilisateur

        user_id = session["user"]["id"]
        backup_id = _identifiant_sauvegarde(request)
        deleted = supprimer_backup_utilisateur(user_id, backup_id)
        if deleted is None:
            raise web.HTTPNotFound(text="Sauvegarde introuvable.")
        journaliser(deleted.get("server_id"), user_id, "backup", f"sauvegarde supprimée {backup_id}")
        return web.json_response({"ok": True, "csrf": session["csrf"]})
