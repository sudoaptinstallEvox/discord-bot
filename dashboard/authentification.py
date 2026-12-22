## By j6hf - authentification.py
## Pas de betises avec mon bot

import asyncio
import re
import secrets
import time
from urllib.parse import urlencode

import aiohttp
import discord
from aiohttp import web

from core.langue import LANGUES
from dashboard.constantes import (
    ADMINISTRATOR,
    LOGGER,
    MANAGE_GUILD,
    MAX_PENDING_OAUTH_STATES,
    SESSION_COOKIE,
    SESSION_TTL,
    STATE_COOKIE,
    STATE_TTL,
    invite_url,
)
from dashboard.protection import secrets_identiques

DISCORD_API = "https://discord.com/api/v10"
HACHAGE_IMAGE = re.compile(r"a_[A-Za-z0-9]+|[A-Fa-f0-9]+")


def _identifiant_discord(value):
    text = str(value or "")
    return text if text.isascii() and text.isdecimal() and len(text) <= 20 else ""


def _peut_gerer(permissions):
    return bool(int(permissions) & (MANAGE_GUILD | ADMINISTRATOR))


def url_image_discord(dossier, identifiant, hachage, taille):
    if not isinstance(hachage, str) or not HACHAGE_IMAGE.fullmatch(hachage):
        return None
    extension = "gif" if hachage.startswith("a_") else "png"
    return f"https://cdn.discordapp.com/{dossier}/{identifiant}/{hachage}.{extension}?size={taille}"


class Authentification:
    async def _login(self, request):
        self._cleanup()
        language = request.match_info.get("lang")
        if language not in LANGUES:
            language = self._preferred_language(request)
        state = secrets.token_urlsafe(32)
        self.states[state] = time.time() + STATE_TTL
        if len(self.states) > MAX_PENDING_OAUTH_STATES:
            self.states.pop(min(self.states, key=self.states.get), None)
        query = urlencode({
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": "identify guilds",
            "state": state,
        })
        response = web.HTTPFound(f"https://discord.com/oauth2/authorize?{query}")
        self._set_cookie(response, STATE_COOKIE, state, STATE_TTL)
        self._set_language_cookie(response, language)
        raise response

    async def _discord_json(self, url, *, token=None, data=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with (
                aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as client,
                client.request(
                    "POST" if data is not None else "GET",
                    url,
                    headers=headers,
                    data=data,
                    allow_redirects=False,
                ) as response,
            ):
                if response.status != 200:
                    LOGGER.warning("Discord a refusé une requête OAuth (statut %s).", response.status)
                    raise web.HTTPBadGateway(text="Discord n’a pas accepté la connexion.")
                return await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            LOGGER.warning("Discord est injoignable pendant la connexion : %s", type(exc).__name__)
            raise web.HTTPBadGateway(text="Discord ne répond pas. Réessaie dans un moment.") from exc

    async def _callback(self, request):
        self._cleanup()
        state = request.query.get("state", "")
        expiry = self.states.pop(state, 0)
        if (
            expiry <= time.time()
            or not secrets_identiques(state, request.cookies.get(STATE_COOKIE, ""))
        ):
            raise web.HTTPBadRequest(text="État OAuth expiré ou invalide.")
        if request.query.get("error"):
            raise web.HTTPUnauthorized(text="La connexion Discord a été refusée.")
        code = request.query.get("code", "")
        if not code or len(code) > 512:
            raise web.HTTPBadRequest(text="Code OAuth manquant.")

        token_data = await self._discord_json(
            f"{DISCORD_API}/oauth2/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.redirect_uri,
            },
        )
        access_token = token_data.get("access_token") if isinstance(token_data, dict) else None
        if not isinstance(access_token, str) or not access_token:
            raise web.HTTPBadGateway(text="Discord n’a pas retourné de session valide.")
        user, guilds = await asyncio.gather(
            self._discord_json(f"{DISCORD_API}/users/@me", token=access_token),
            self._discord_json(f"{DISCORD_API}/users/@me/guilds", token=access_token),
        )
        user_id = _identifiant_discord(user.get("id")) if isinstance(user, dict) else ""
        if not user_id or not isinstance(guilds, list):
            raise web.HTTPBadGateway(text="Réponse Discord invalide.")

        session_id = self._ouvrir_session(user_id, user, guilds)
        response = web.HTTPFound(f"/{self._preferred_language(request)}/dash")
        self._set_cookie(response, SESSION_COOKIE, session_id, SESSION_TTL)
        response.del_cookie(STATE_COOKIE, path="/", secure=self.secure_cookie, samesite="Lax")
        return response

    def _ouvrir_session(self, user_id, user, guilds):
        session_id = secrets.token_urlsafe(32)
        session_key = self._session_key(session_id)
        now = time.time()
        self.sessions[session_key] = {
            "expires_at": now + SESSION_TTL,
            "created_at": now,
            "csrf": secrets.token_urlsafe(32),
            "user": {
                "id": user_id,
                "username": str(user.get("global_name") or user.get("username") or "Discord")[:128],
                "avatar": user["avatar"] if isinstance(user.get("avatar"), str) else None,
            },
            "guilds": [
                {
                    "id": str(item["id"]),
                    "name": item["name"][:100],
                    "icon": item["icon"] if isinstance(item.get("icon"), str) else None,
                    "permissions": str(item["permissions"]),
                }
                for item in guilds
                if isinstance(item, dict)
                and _identifiant_discord(item.get("id"))
                and isinstance(item.get("name"), str)
                and re.fullmatch(r"[0-9]{1,40}", str(item.get("permissions", "")))
                and _peut_gerer(item["permissions"])
            ],
        }
        try:
            self._limiter_sessions_compte(user_id)
            self._cleanup()
            self._persist_sessions()
        except OSError as exc:
            self.sessions.pop(session_key, None)
            LOGGER.exception("Impossible d’enregistrer la session OAuth du dashboard.")
            raise web.HTTPInternalServerError(
                text="Impossible de conserver la session du dashboard."
            ) from exc
        return session_id

    async def _logout(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        session_key = self._session_key(request.cookies.get(SESSION_COOKIE, ""))
        removed = self.sessions.pop(session_key, None)
        try:
            self._persist_sessions()
        except OSError as exc:
            if removed is not None:
                self.sessions[session_key] = removed
            LOGGER.exception("Impossible de supprimer la session du dashboard.")
            raise web.HTTPInternalServerError(
                text="Impossible de terminer proprement la session."
            ) from exc
        response = web.json_response({"ok": True})
        response.del_cookie(SESSION_COOKIE, path="/", secure=self.secure_cookie, samesite="Lax")
        return response

    async def _bootstrap(self, request):
        return web.json_response(self._bootstrap_payload(self._session(request)))

    async def _session_state(self, request):
        session = self._optional_session(request)
        if session is None:
            return web.json_response({"authenticated": False})
        return web.json_response({**self._bootstrap_payload(session), "authenticated": True})

    def _bootstrap_payload(self, session):
        available = []
        for item in session["guilds"]:
            if not _peut_gerer(item["permissions"]):
                continue
            guild = self.bot.get_guild(int(item["id"]))
            available.append({
                "id": item["id"],
                "name": guild.name if guild else item["name"],
                "icon": item["icon"],
                "bot_present": guild is not None,
                "member_count": guild.member_count if guild else None,
                "invite_url": None if guild else invite_url(self.client_id, item["id"]),
            })
        available.sort(key=lambda item: item["name"].casefold())
        user_id = session["user"]["id"]
        avatar_url = url_image_discord("avatars", user_id, session["user"].get("avatar"), 96)
        if avatar_url is None:
            defaut = (int(user_id) >> 22) % 6
            avatar_url = f"https://cdn.discordapp.com/embed/avatars/{defaut}.png?size=96"
        return {
            "user": session["user"],
            "user_avatar_url": avatar_url,
            "csrf": session["csrf"],
            "guilds": available,
            "invite_url": invite_url(self.client_id),
        }

    async def _public_stats(self, request):
        prefix_commands = list(self.bot.walk_commands()) if hasattr(self.bot, "walk_commands") else []
        tree = getattr(self.bot, "tree", None)
        app_commands = list(tree.walk_commands()) if tree else []
        return web.json_response({
            "totalcmd": len(prefix_commands) + len(app_commands),
            "totalserveurs": len(getattr(self.bot, "guilds", [])),
            "uptime": int(time.time() - self.started_at),
            "version": "1.0",
        }, headers={"Cache-Control": "public, max-age=60"})

    async def _authorized_guild(self, request, session, *, match_name="guild_id",
                                require_administrator=False):
        raw_id = request.match_info[match_name]
        if not _identifiant_discord(raw_id):
            raise web.HTTPBadRequest(text="Identifiant de serveur invalide.")
        oauth_guild = next((item for item in session["guilds"] if item["id"] == raw_id), None)
        if oauth_guild is None or not _peut_gerer(oauth_guild["permissions"]):
            raise web.HTTPForbidden(text="Accès administrateur requis.")
        guild = self.bot.get_guild(int(raw_id))
        if guild is None:
            raise web.HTTPNotFound(text="Le bot n’est pas présent sur ce serveur.")
        try:
            member = await guild.fetch_member(int(session["user"]["id"]))
        except discord.NotFound:
            raise web.HTTPForbidden(text="Vous ne faites plus partie de ce serveur.") from None
        except discord.HTTPException as exc:
            LOGGER.exception("Impossible de vérifier l’accès du membre au serveur %s", raw_id)
            raise web.HTTPBadGateway(text="Impossible de vérifier vos permissions Discord.") from exc
        permissions = member.guild_permissions
        if not (permissions.manage_guild or permissions.administrator):
            raise web.HTTPForbidden(text="Accès administrateur requis.")
        if require_administrator and not permissions.administrator:
            raise web.HTTPForbidden(text="Permission administrateur requise.")
        request["monbot_member"] = member
        return guild
