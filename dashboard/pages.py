## By j6hf - pages.py
## Pas de betises avec mon bot

import os
import re

from aiohttp import web

from core.langue import LANGUES
from dashboard.constantes import (
    ASSET_FILES,
    DASHBOARD_DIR,
    DISCORD_PROOF_FILE,
    LANGUAGE_COOKIE,
    LANGUAGE_COOKIE_TTL,
    LEGAL_PAGES,
    LOGGER,
)

CACHE_JOUR = {"Cache-Control": "public, max-age=86400"}
PAGES_SANS_LANGUE = {
    "dash": "dash",
    "dashboard": "dash",
    "legal": "legal/notice",
    "login": "login",
    "premium": "premium",
    "settings": "settings",
    "verify": "verify",
}


def langue_du_navigateur(request):
    saved = request.cookies.get(LANGUAGE_COOKIE, "").lower()
    if saved in LANGUES:
        return saved
    candidates = []
    for index, item in enumerate(request.headers.get("Accept-Language", "")[:500].split(",")):
        code, *parametres = item.split(";")
        language = code.strip().lower().replace("_", "-").split("-", 1)[0]
        quality = 1.0
        for parametre in parametres:
            name, separator, value = parametre.strip().partition("=")
            if name == "q" and separator:
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        if language in LANGUES and 0 < quality <= 1:
            candidates.append((-quality, index, language))
    return min(candidates)[2] if candidates else "fr"


class Pages:
    @staticmethod
    def _language_from_path(request):
        language = request.match_info.get("lang")
        if language not in LANGUES:
            raise web.HTTPNotFound()
        return language

    @staticmethod
    def _home_path(language):
        return f"/{language}/"

    def _langue_de_page(self, request):
        langue_url = request.path.split("/", 2)[1].lower()
        return langue_url if langue_url in LANGUES else self._preferred_language(request)

    def _preferred_language(self, request):
        return self._langue_du_compte(request) or langue_du_navigateur(request)

    def _langue_du_compte(self, request):
        if not hasattr(self, "sessions"):
            return None
        try:
            session = self._optional_session(request)
            if session is None:
                return None
            from core.user_store import get_settings

            saved = str(get_settings(int(session["user"]["id"])).get("language") or "").lower()
        except Exception:
            LOGGER.exception("Lecture de la langue du compte impossible.")
            return None
        return saved if saved in LANGUES else None

    def _set_language_cookie(self, response, language):
        self._set_cookie(response, LANGUAGE_COOKIE, language, LANGUAGE_COOKIE_TTL)

    def _html_page(self, request, filename, language=None):
        document = (DASHBOARD_DIR / filename).read_text(encoding="utf-8")
        if language in LANGUES:
            document = document.replace('<html lang="fr"', f'<html lang="{language}"', 1)
        nonce = self._csp_nonce(request)
        if nonce:
            document = re.sub(r"<script(?=\s*>)", f'<script nonce="{nonce}"', document)
        return web.Response(text=document, content_type="text/html", charset="utf-8")

    def _page_localisee(self, request, filename, language):
        self._optional_session(request)
        response = self._html_page(request, filename, language)
        response.headers["Content-Language"] = language
        self._set_language_cookie(response, language)
        return response

    async def _localized_index(self, request):
        return self._page_localisee(request, "index.html", self._language_from_path(request))

    async def _settings_page(self, request):
        return self._page_localisee(request, "settings.html", self._language_from_path(request))

    async def _legal_page(self, request):
        language = self._language_from_path(request)
        if request.match_info.get("page") not in LEGAL_PAGES:
            raise web.HTTPNotFound()
        return self._page_localisee(request, "legal.html", language)

    async def _localized_root(self, request):
        language = self._language_from_path(request)
        if not request.path.endswith("/"):
            raise web.HTTPFound(self._home_path(language))
        return await self._localized_index(request)

    async def _index(self, request):
        raise web.HTTPFound(self._home_path(self._preferred_language(request)))

    async def _sans_langue(self, request):
        page = PAGES_SANS_LANGUE[request.path.strip("/")]
        cible = f"/{self._preferred_language(request)}/{page}"
        raise web.HTTPFound(f"{cible}?{request.query_string}" if request.query_string else cible)

    async def _legal_sans_langue(self, request):
        page = request.match_info["page"]
        if page not in LEGAL_PAGES:
            raise web.HTTPNotFound()
        raise web.HTTPFound(f"/{self._preferred_language(request)}/legal/{page}")

    async def _localized_home_redirect(self, request):
        raise web.HTTPFound(self._home_path(self._language_from_path(request)))

    async def _localized_dashboard_redirect(self, request):
        raise web.HTTPFound(f"/{self._language_from_path(request)}/dash")

    async def _legal_root(self, request):
        raise web.HTTPFound(f"/{self._language_from_path(request)}/legal/notice")

    async def _not_found(self, request):
        raise web.HTTPNotFound(text="Page introuvable.")

    async def _asset(self, request):
        asset = ASSET_FILES.get(request.match_info["name"])
        if asset is None:
            raise web.HTTPNotFound()
        response = web.FileResponse(asset)
        response.headers["Cache-Control"] = "public, no-cache"
        return response

    async def _robots(self, request):
        document = (
            "User-agent: *\n"
            "Allow: /\n"
            "Disallow: /api/\n"
            "Disallow: /*/dash\n"
            "Disallow: /*/settings\n"
            "Disallow: /*/verify\n"
            "Disallow: /oauth/\n"
            "Disallow: /assets/\n"
        )
        return web.Response(text=document, content_type="text/plain", charset="utf-8", headers=CACHE_JOUR)

    async def _security_txt(self, request):
        document = (
            "Contact: https://discord.gg/ton-serveur\n"
            "Expires: 2027-12-31T23:59:59.000Z\n"
            "Preferred-Languages: fr, en\n"
            f"Canonical: {self.public_url}/.well-known/security.txt\n"
        )
        return web.Response(text=document, content_type="text/plain", charset="utf-8", headers=CACHE_JOUR)

    @staticmethod
    def _discord_proof():
        raw = (os.environ.get("DISCORD_DOMAIN_PROOF") or "").strip()
        if not raw:
            try:
                raw = DISCORD_PROOF_FILE.read_text(encoding="utf-8").strip()
            except OSError:
                return ""
        if not raw.startswith("dh="):
            raw = f"dh={raw}"
        return raw if re.fullmatch(r"dh=[0-9a-fA-F]{16,128}", raw) else ""

    async def _discord_verification(self, request):
        proof = self._discord_proof()
        if not proof:
            LOGGER.warning(
                "Preuve Discord absente ou invalide : renseigne dashboard/.well-known/discord "
                "ou la variable DISCORD_DOMAIN_PROOF."
            )
            return web.Response(
                status=404, text="Preuve de domaine Discord non configurée.\n", content_type="text/plain"
            )
        return web.Response(
            text=f"{proof}\n",
            content_type="text/plain",
            charset="utf-8",
            headers={"Access-Control-Allow-Origin": "*"},
        )
