## By j6hf - sessions.py
## Pas de betises avec mon bot

import hashlib
import json
import math
import time

from aiohttp import web

from dashboard.constantes import (
    LOGGER,
    MAX_ACTIVE_SESSIONS,
    MAX_PENDING_OAUTH_STATES,
    MAX_SESSIONS_PAR_COMPTE,
    SESSION_COOKIE,
    SESSION_TTL,
)
from dashboard.persistance import ecrire_json_prive

TAILLE_MAX_SESSIONS = 16 * 1024 * 1024


def _nombre(value):
    return (
        isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    )


def _identifiant(value, maximum=20):
    return (
        isinstance(value, str)
        and 0 < len(value) <= maximum
        and value.isascii()
        and value.isdecimal()
    )


def _serveur_valide(item):
    return (
        isinstance(item, dict)
        and _identifiant(item.get("id"))
        and isinstance(item.get("name"), str)
        and len(item["name"]) <= 100
        and _identifiant(item.get("permissions"), 40)
        and (item.get("icon") is None or isinstance(item["icon"], str))
    )


def _session_valide(key, value, now):
    if (
        not isinstance(key, str)
        or len(key) != 64
        or any(char not in "0123456789abcdef" for char in key)
        or not isinstance(value, dict)
    ):
        return False
    user = value.get("user")
    guilds = value.get("guilds")
    csrf = value.get("csrf")
    return (
        _nombre(value.get("expires_at"))
        and value["expires_at"] > now
        and isinstance(csrf, str)
        and 32 <= len(csrf) <= 128
        and isinstance(user, dict)
        and _identifiant(user.get("id"))
        and isinstance(user.get("username"), str)
        and len(user["username"]) <= 128
        and (user.get("avatar") is None or isinstance(user["avatar"], str))
        and isinstance(guilds, list)
        and all(_serveur_valide(item) for item in guilds)
    )


def _creation(session):
    return session.get("created_at", session["expires_at"] - SESSION_TTL)


class Sessions:
    @staticmethod
    def _session_key(session_id):
        return hashlib.sha256(session_id.encode("utf-8", "surrogatepass")).hexdigest()

    def _cleanup(self):
        now = time.time()
        etats = {state: expiry for state, expiry in self.states.items() if expiry > now}
        if len(etats) > MAX_PENDING_OAUTH_STATES:
            recents = sorted(etats.items(), key=lambda item: item[1], reverse=True)
            etats = dict(recents[:MAX_PENDING_OAUTH_STATES])
        if len(etats) != len(self.states):
            LOGGER.debug("Les états OAuth expirés ou excédentaires ont été purgés.")
        self.states = etats

        sessions = {
            key: value for key, value in self.sessions.items() if value["expires_at"] > now
        }
        if len(sessions) > MAX_ACTIVE_SESSIONS:
            recentes = sorted(sessions.items(), key=lambda item: _creation(item[1]), reverse=True)
            sessions = dict(recentes[:MAX_ACTIVE_SESSIONS])
        modifie = len(sessions) != len(self.sessions)
        self.sessions = sessions
        if modifie:
            try:
                self._persist_sessions()
            except OSError:
                LOGGER.exception("Impossible de purger les sessions du dashboard.")

    def _limiter_sessions_compte(self, user_id):
        cles = [key for key, value in self.sessions.items() if value["user"]["id"] == user_id]
        cles.sort(key=lambda key: _creation(self.sessions[key]), reverse=True)
        for key in cles[MAX_SESSIONS_PAR_COMPTE:]:
            self.sessions.pop(key, None)

    def _load_sessions(self):
        try:
            if self.session_file.stat().st_size > TAILLE_MAX_SESSIONS:
                LOGGER.error("Fichier de sessions du dashboard trop volumineux.")
                return {}
            data = json.loads(self.session_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            LOGGER.exception("Impossible de lire les sessions persistantes du dashboard.")
            return {}
        if not isinstance(data, dict):
            LOGGER.error("Fichier de sessions du dashboard invalide : objet attendu.")
            return {}
        now = time.time()
        sessions = {}
        for key, value in data.items():
            if not _session_valide(key, value, now):
                continue
            if not _nombre(value.get("created_at")):
                value["created_at"] = value["expires_at"] - SESSION_TTL
            sessions[key] = value
        recentes = sorted(sessions.items(), key=lambda item: item[1]["created_at"], reverse=True)
        return dict(recentes[:MAX_ACTIVE_SESSIONS])

    def _persist_sessions(self):
        ecrire_json_prive(self.session_file, self.sessions)

    def _optional_session(self, request):
        self._cleanup()
        session_id = request.cookies.get(SESSION_COOKIE, "")
        if not session_id:
            return None
        session = self.sessions.get(self._session_key(session_id))
        if session is not None:
            request["monbot_session_id"] = session_id
        return session

    def _session(self, request):
        session = self._optional_session(request)
        if session is None:
            raise web.HTTPUnauthorized(text="Connexion Discord requise.")
        now = time.time()
        if session["expires_at"] - now < SESSION_TTL * 0.5:
            session["expires_at"] = now + SESSION_TTL
            try:
                self._persist_sessions()
            except OSError:
                LOGGER.exception("Impossible de prolonger la session dashboard.")
        return session

    def _set_cookie(self, response, name, value, max_age):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            httponly=True,
            secure=self.secure_cookie,
            samesite="Lax",
            path="/",
        )

    def _refresh_session_cookie(self, request, response):
        session_id = request.get("monbot_session_id")
        if not session_id or SESSION_COOKIE in response.cookies:
            return
        session = self.sessions.get(self._session_key(session_id))
        if session is None:
            return
        restant = max(1, int(session["expires_at"] - time.time()))
        self._set_cookie(response, SESSION_COOKIE, session_id, restant)
