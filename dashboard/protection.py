## By j6hf - protection.py
## Pas de betises avec mon bot

import ipaddress
import re
import secrets
import time

from aiohttp import web

from dashboard.constantes import (
    LOGGER,
    MAX_RATE_KEYS,
    PUBLIC_API_PAGES,
    RATE_LIMITS,
    RATE_WINDOW,
    SESSION_COOKIE,
)
from dashboard.gabarits import page_erreur, titre_erreur

METHODES_LECTURE = {"GET", "HEAD", "OPTIONS"}
PREFIXES_API = ("/api/", "/backup/")
ROUTES_LOURDES = re.compile(
    r"/api/guilds/[^/]+/(?:webhook/send|messages/[^/]+/publish|tickets/publish|rules/publish"
    r"|arrival-image/[^/]+|ticket-image/[^/]+|bot-identity/[^/]+)"
)
ROUTES_APERCU = re.compile(r"/api/guilds/[^/]+/(?:arrival-preview/[^/]+|ticket-preview)")
ROUTE_VOIX = re.compile(r"/api/guilds/[^/]+/voice-preview")


def secrets_identiques(recu, attendu):
    if not isinstance(recu, str) or not isinstance(attendu, str) or not attendu:
        return False
    return secrets.compare_digest(
        recu.encode("utf-8", "surrogatepass"), attendu.encode("utf-8", "surrogatepass")
    )


def groupe_de_debit(method, path):
    if path == "/oauth/callback" or path.rstrip("/").endswith("/login"):
        return "auth"
    if not path.startswith(PREFIXES_API):
        return None
    if path.startswith("/api/verify/"):
        return "captcha"
    if ROUTE_VOIX.fullmatch(path) or (method not in METHODES_LECTURE and ROUTES_LOURDES.fullmatch(path)):
        return "lourd"
    if ROUTES_APERCU.fullmatch(path):
        return "apercu"
    return "api"


class Protection:
    @staticmethod
    def _check_csrf(request, session, public_url):
        if not secrets_identiques(request.headers.get("X-CSRF-Token", ""), session["csrf"]):
            raise web.HTTPForbidden(text="Jeton de sécurité invalide.")
        origin = request.headers.get("Origin")
        if origin and origin.rstrip("/") != public_url:
            raise web.HTTPForbidden(text="Origine de requête invalide.")
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            raise web.HTTPForbidden(text="Origine de requête invalide.")

    @web.middleware
    async def _guard(self, request, handler):
        if request.path.startswith(PREFIXES_API) and request.path not in PUBLIC_API_PAGES:
            session = self._optional_session(request)
            if session is None:
                raise web.HTTPUnauthorized(text="Connexion Discord requise.")
            if request.method not in METHODES_LECTURE:
                self._check_csrf(request, session, self.public_url)
        return await handler(request)

    @web.middleware
    async def _throttle(self, request, handler):
        retry_after = self._rate_limit_delay(request)
        if retry_after is not None:
            raise web.HTTPTooManyRequests(
                text="Trop de demandes. Réessaie dans un instant.",
                headers={"Retry-After": str(retry_after)},
            )
        return await handler(request)

    def _identite_debit(self, request):
        session_id = request.cookies.get(SESSION_COOKIE, "")
        if session_id:
            cle = self._session_key(session_id)
            if cle in self.sessions:
                return cle
        return self._client_ip(request)

    def _rate_limit_delay(self, request):
        groupe = groupe_de_debit(request.method, request.path)
        if groupe is None:
            return None
        now = time.time()
        cle = (groupe, self._identite_debit(request))
        debut, compte = self.rate_events.get(cle, (now, 0))
        if now - debut >= RATE_WINDOW:
            debut, compte = now, 0
        compte += 1
        self.rate_events[cle] = (debut, compte)
        if len(self.rate_events) > MAX_RATE_KEYS:
            self._purger_debits(now)
        if compte > RATE_LIMITS[groupe]:
            return max(1, int(debut + RATE_WINDOW - now + 0.999))
        return None

    def _purger_debits(self, now):
        actifs = {
            cle: valeur for cle, valeur in self.rate_events.items()
            if now - valeur[0] < RATE_WINDOW
        }
        if len(actifs) > MAX_RATE_KEYS:
            recents = sorted(
                actifs.items(), key=lambda item: (item[1][1], item[1][0]), reverse=True
            )
            actifs = dict(recents[:MAX_RATE_KEYS // 2])
        self.rate_events = actifs

    def _client_ip(self, request):
        try:
            peer = ipaddress.ip_address((request.remote or "").split("%", 1)[0])
        except ValueError as exc:
            raise web.HTTPServiceUnavailable(
                text="L’adresse du client ne peut pas être vérifiée."
            ) from exc
        if peer not in self.trusted_proxies:
            return peer.compressed
        forwarded = request.headers.get("X-Forwarded-For", "")
        if not forwarded:
            return peer.compressed
        try:
            chain = [
                ipaddress.ip_address(value.strip().split("%", 1)[0])
                for value in forwarded.split(",")
            ]
        except ValueError as exc:
            raise web.HTTPBadRequest(text="En-tête de proxy invalide.") from exc
        for address in reversed([*chain, peer]):
            if address not in self.trusted_proxies:
                return address.compressed
        raise web.HTTPBadRequest(text="Chaîne de proxy invalide.")

    @staticmethod
    def _csp_nonce(request):
        getter = getattr(request, "get", None)
        return (getter("csp_nonce", "") or "") if getter is not None else ""

    def _error_response(self, request, status, detail=""):
        if request.path.startswith(PREFIXES_API):
            return web.json_response(
                {"error": detail or titre_erreur(status, "fr")[0]}, status=status
            )
        return web.Response(
            status=status,
            text=page_erreur(status, self._langue_de_page(request), self._csp_nonce(request)),
            content_type="text/html",
            charset="utf-8",
        )

    @web.middleware
    async def _headers(self, request, handler):
        nonce = secrets.token_urlsafe(16)
        request["csp_nonce"] = nonce
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            if 300 <= exc.status < 400:
                response = exc
            else:
                response = self._error_response(request, exc.status, exc.text or exc.reason)
                for entete in ("Retry-After", "Allow"):
                    if entete in exc.headers:
                        response.headers[entete] = exc.headers[entete]
        except Exception:
            LOGGER.exception("Erreur interne sur %s %s", request.method, request.path)
            response = self._error_response(request, 500)
        if response is None:
            LOGGER.error("Aucune réponse produite pour %s %s.", request.method, request.path)
            response = web.Response(status=500, text="Une erreur interne est survenue.")
        try:
            self._refresh_session_cookie(request, response)
        except Exception:
            LOGGER.exception("Impossible de rafraîchir le cookie de session.")
        self._appliquer_entetes(request, response, nonce)
        return response

    def _appliquer_entetes(self, request, response, nonce):
        entetes = response.headers
        entetes["Server"] = "MonBot"
        entetes["X-Content-Type-Options"] = "nosniff"
        entetes["X-Frame-Options"] = "DENY"
        entetes["Cross-Origin-Opener-Policy"] = "same-origin"
        entetes["Cross-Origin-Resource-Policy"] = "same-origin"
        entetes["Referrer-Policy"] = (
            "no-referrer" if request.path.endswith("/verify") else "strict-origin-when-cross-origin"
        )
        entetes["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )
        entetes["X-Permitted-Cross-Domain-Policies"] = "none"
        if response.content_type == "text/html":
            entetes["Content-Security-Policy"] = (
                f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; "
                "style-src 'self' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; "
                "img-src 'self' https: data: blob:; media-src 'self' blob:; "
                "connect-src 'self'; object-src 'none'; frame-src 'none'; worker-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; "
                "form-action 'self' https://discord.com"
            )
        entetes.setdefault("Cache-Control", "no-store")
        if (
            request.path.startswith((*PREFIXES_API, "/oauth/"))
            or request.path.endswith("/verify")
            or request.path.rstrip("/").endswith(("/dashboard", "/dash", "/settings"))
        ):
            entetes["X-Robots-Tag"] = "noindex, nofollow"
        if self.secure_cookie:
            entetes["Strict-Transport-Security"] = "max-age=31536000"
