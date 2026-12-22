## By j6hf - serveur.py
## Pas de betises avec mon bot

import asyncio
import ipaddress
import os
import time
from urllib.parse import urlsplit

from aiohttp import web

from core.chemins import GLOBAL_DATA_DIR
from dashboard.authentification import Authentification
from dashboard.captcha import Captcha
from dashboard.compte import Compte
from dashboard.constantes import LOGGER
from dashboard.enregistrement import Enregistrement
from dashboard.images import MARGE_FORMULAIRE, Images
from dashboard.lecture import Lecture
from dashboard.pages import PAGES_SANS_LANGUE, Pages
from dashboard.premium import PremiumCompte
from dashboard.protection import Protection
from dashboard.publication import Publication
from dashboard.sauvegardes import Sauvegardes
from dashboard.sessions import Sessions

HOTES_LOCAUX = ("localhost", "127.0.0.1")
VARIABLES_REQUISES = ("DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET", "DASHBOARD_PUBLIC_URL")


def _verifier_url_publique(public_url):
    url = urlsplit(public_url)
    if (
        url.scheme not in ("https", "http")
        or not url.netloc
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or url.username
        or url.password
    ):
        raise ValueError("DASHBOARD_PUBLIC_URL doit être une URL publique HTTPS sans chemin.")
    if url.scheme != "https" and url.hostname not in HOTES_LOCAUX:
        raise ValueError("Le dashboard exige HTTPS hors développement local.")
    return url


def _proxys_de_confiance():
    try:
        return {
            ipaddress.ip_address(value.strip())
            for value in os.environ.get("TRUSTED_PROXY_IPS", "").split(",")
            if value.strip()
        }
    except ValueError as exc:
        raise ValueError("TRUSTED_PROXY_IPS contient une adresse IP invalide.") from exc


class Dashboard(
    Protection,
    Sessions,
    Pages,
    Captcha,
    Authentification,
    Lecture,
    Enregistrement,
    Publication,
    Images,
    Sauvegardes,
    Compte,
    PremiumCompte,
):
    def __init__(self, bot, client_id, client_secret, public_url, port):
        url = _verifier_url_publique(public_url)
        if not client_id.isascii() or not client_id.isdecimal():
            raise ValueError("DISCORD_CLIENT_ID doit être un identifiant numérique.")
        if not client_secret:
            raise ValueError("DISCORD_CLIENT_SECRET est vide.")
        if not 1 <= port <= 65535:
            raise ValueError("PORT doit être compris entre 1 et 65535.")
        self.bot = bot
        self.client_id = client_id
        self.client_secret = client_secret
        self.public_url = f"{url.scheme}://{url.netloc.lower()}"
        self.port = port
        self.secure_cookie = url.scheme == "https"
        self.started_at = time.time()
        self.trusted_proxies = _proxys_de_confiance()
        self.session_file = GLOBAL_DATA_DIR / "state" / "dashboard_sessions.json"
        self.captcha_fingerprints_file = GLOBAL_DATA_DIR / "state" / "captcha_ip_fingerprints.json"
        self.captcha_challenges = {}
        self.captcha_refreshes = {}
        self.captcha_lockouts = {}
        self.captcha_locks = {}
        self.captcha_cleanup_task = None
        self.sessions = self._load_sessions()
        self.states = {}
        self.rate_events = {}
        self.runner = None

    @property
    def redirect_uri(self):
        return f"{self.public_url}/oauth/callback"

    def _routes(self):
        serveur = "/api/guilds/{guild_id}"
        routes = [
            web.get("/", self._index),
            web.get("/robots.txt", self._robots),
            web.get("/.well-known/security.txt", self._security_txt),
            web.get("/.well-known/discord", self._discord_verification),
            web.get("/.well-known/discord/", self._discord_verification),
            web.get("/home", self._index),
            web.get("/oauth/callback", self._callback),
            web.get("/assets/{name:.+}", self._asset),
            web.get("/api/verify/challenge", self._captcha_challenge),
            web.post("/api/verify/complete", self._captcha_complete),
            web.get("/api/bootstrap", self._bootstrap),
            web.get("/api/session", self._session_state),
            web.get("/api/public/stats", self._public_stats),
            web.post("/api/logout", self._logout),
            web.delete("/api/account/data", self._delete_account_data),
            web.get("/api/account/premium", self._premium_account),
            web.delete("/api/account/premium/{guild_id}", self._premium_server_delete),
            web.get(serveur, self._guild_settings),
            web.patch(f"{serveur}/settings/{{feature}}", self._update_setting),
            web.post(f"{serveur}/webhook/send", self._send_webhook_message),
            web.post(f"{serveur}/messages/{{panel_id}}/publish", self._publish_message),
            web.post(f"{serveur}/tickets/publish", self._publish_ticket_panel),
            web.post(f"{serveur}/rules/publish", self._publish_rules),
            web.get(f"{serveur}/voice-preview", self._voice_preview),
            web.get(f"{serveur}/arrival-preview/{{event}}", self._arrival_preview_image),
            web.get(f"{serveur}/arrival-image/{{event}}", self._arrival_image),
            web.post(f"{serveur}/arrival-image/{{event}}", self._upload_arrival_image),
            web.delete(f"{serveur}/arrival-image/{{event}}", self._delete_arrival_image),
            web.get(f"{serveur}/ticket-preview", self._ticket_preview_image),
            web.get(f"{serveur}/ticket-image/{{system}}", self._ticket_image),
            web.post(f"{serveur}/ticket-image/{{system}}", self._upload_ticket_image),
            web.delete(f"{serveur}/ticket-image/{{system}}", self._delete_ticket_image),
            web.get(f"{serveur}/bot-identity", self._bot_identity),
            web.post(f"{serveur}/bot-identity/{{kind}}", self._upload_bot_image),
            web.delete(f"{serveur}/bot-identity/{{kind}}", self._delete_bot_image),
        ]
        for prefixe in ("/backup/v1", "/api/backup/v1"):
            routes += [
                web.get(f"{prefixe}/user", self._user_backups),
                web.delete(f"{prefixe}/user/{{backup_id}}", self._user_backup_delete),
                web.get(f"{prefixe}/{{serverid}}", self._backups_list),
                web.delete(f"{prefixe}/{{serverid}}/{{backup_id}}", self._backup_delete),
            ]
        routes += [web.get(f"/{page}", self._sans_langue) for page in PAGES_SANS_LANGUE]
        routes += [
            web.get("/legal/{page}", self._legal_sans_langue),
            web.get("/{lang}/verify", self._verify_page),
            web.get("/{lang}/home", self._localized_home_redirect),
            web.get("/{lang}/dash", self._localized_index),
            web.get("/{lang}/dashboard", self._localized_dashboard_redirect),
            web.get("/{lang}/premium", self._localized_index),
            web.get("/{lang}/settings", self._settings_page),
            web.get("/{lang}/legal", self._legal_root),
            web.get("/{lang}/legal/", self._legal_root),
            web.get("/{lang}/legal/{page}", self._legal_page),
            web.get("/{lang}/legal/{page}/", self._legal_page),
            web.get("/{lang}/login", self._login),
            web.get("/{lang}/", self._localized_root),
            web.get("/{lang}", self._localized_root),
            web.get("/{tail:.*}", self._not_found),
        ]
        return routes

    def _application(self):
        app = web.Application(
            client_max_size=self.MAX_ARRIVAL_IMAGE_UPLOAD + MARGE_FORMULAIRE,
            middlewares=[self._headers, self._throttle, self._guard],
        )
        app.add_routes(self._routes())
        return app

    async def start(self):
        try:
            self._purge_expired_captcha_fingerprints()
        except web.HTTPException:
            LOGGER.error("Empreintes captcha illisibles : la protection anti-double compte est suspendue.")
        self.runner = web.AppRunner(self._application(), access_log=None)
        await self.runner.setup()
        try:
            await web.TCPSite(self.runner, "0.0.0.0", self.port).start()
        except BaseException:
            await self.runner.cleanup()
            self.runner = None
            raise
        self.captcha_cleanup_task = asyncio.create_task(self._captcha_retention_loop())
        LOGGER.info("Dashboard MonBot démarré sur le port %s", self.port)

    async def close(self):
        if self.captcha_cleanup_task is not None:
            self.captcha_cleanup_task.cancel()
            await asyncio.gather(self.captcha_cleanup_task, return_exceptions=True)
            self.captcha_cleanup_task = None
        if self.runner is not None:
            await self.runner.cleanup()
            self.runner = None


async def start_dashboard(bot):
    valeurs = {nom: (os.environ.get(nom) or "").strip() for nom in VARIABLES_REQUISES}
    if not any(valeurs.values()):
        LOGGER.info("Dashboard désactivé : configure les secrets OAuth du dashboard.")
        return None
    manquantes = [nom for nom, valeur in valeurs.items() if not valeur]
    if manquantes:
        raise RuntimeError("Secrets du dashboard manquants : " + ", ".join(manquantes))
    try:
        port = int((os.environ.get("PORT") or "8080").strip())
    except ValueError as exc:
        raise RuntimeError("PORT doit être un nombre.") from exc
    dashboard = Dashboard(
        bot=bot,
        client_id=valeurs["DISCORD_CLIENT_ID"],
        client_secret=valeurs["DISCORD_CLIENT_SECRET"],
        public_url=valeurs["DASHBOARD_PUBLIC_URL"],
        port=port,
    )
    await dashboard.start()
    return dashboard
