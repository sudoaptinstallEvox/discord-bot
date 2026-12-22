## By j6hf - constantes.py
## Pas de betises avec mon bot

import logging
from urllib.parse import urlencode

import discord

from core.chemins import ROOT

LOGGER = logging.getLogger("monbot.dashboard")

SESSION_COOKIE = "monbot_session"
STATE_COOKIE = "monbot_oauth_state"
LANGUAGE_COOKIE = "monbot_language"
LANGUAGE_COOKIE_TTL = 365 * 24 * 60 * 60
LEGAL_PAGES = {"notice", "privacy", "terms", "cookies"}
DASHBOARD_DIR = ROOT / "dashboard"
DISCORD_PROOF_FILE = DASHBOARD_DIR / ".well-known" / "discord"
BRAND_DIR = ROOT / "assets" / "brand"
ASSET_FILES = {
    "css/style.css": DASHBOARD_DIR / "css" / "style.css",
    "js/app.js": DASHBOARD_DIR / "js" / "app.js",
    **{
        f"js/{fichier.relative_to(DASHBOARD_DIR / 'js').as_posix()}": fichier
        for fichier in sorted((DASHBOARD_DIR / "js" / "panneau").rglob("*.js"))
    },
    "js/i18n.js": DASHBOARD_DIR / "js" / "i18n.js",
    "js/legal.js": DASHBOARD_DIR / "js" / "legal.js",
    "js/theme.js": DASHBOARD_DIR / "js" / "theme.js",
    "js/settings.js": DASHBOARD_DIR / "js" / "settings.js",
    "js/verify.js": DASHBOARD_DIR / "js" / "verify.js",
    "data/emojis.json": DASHBOARD_DIR / "data" / "emojis.json",
    "brand/logo.svg": BRAND_DIR / "logo.svg",
    "brand/avatar.png": BRAND_DIR / "logo.png",
    "brand/favicon.svg": BRAND_DIR / "favicon.svg",
    "favicon.svg": BRAND_DIR / "favicon.svg",
}
SESSION_TTL = 30 * 24 * 60 * 60
STATE_TTL = 10 * 60
PUBLIC_API_PAGES = {
    "/api/verify/challenge",
    "/api/verify/complete",
    "/api/public/stats",
    "/api/session",
}
CAPTCHA_FINGERPRINT_TTL = 30 * 24 * 60 * 60
CAPTCHA_CHALLENGE_TTL = 5 * 60
CAPTCHA_MAX_REFRESHES = 2
CAPTCHA_REFRESH_COOLDOWN = 30 * 60
MAX_ACTIVE_SESSIONS = 500
MAX_PENDING_OAUTH_STATES = 5000
MAX_SESSIONS_PAR_COMPTE = 10
RATE_WINDOW = 60
RATE_LIMITS = {"api": 120, "apercu": 60, "auth": 20, "captcha": 40, "lourd": 20}
MAX_RATE_KEYS = 5000
MANAGE_GUILD = 1 << 5
ADMINISTRATOR = 1 << 3
INVITE_PERMISSIONS = discord.Permissions(
    add_reactions=True,
    attach_files=True,
    ban_members=True,
    change_nickname=True,
    connect=True,
    create_instant_invite=True,
    deafen_members=True,
    embed_links=True,
    kick_members=True,
    manage_channels=True,
    manage_guild=True,
    manage_messages=True,
    manage_nicknames=True,
    manage_roles=True,
    manage_webhooks=True,
    mention_everyone=True,
    moderate_members=True,
    move_members=True,
    mute_members=True,
    priority_speaker=True,
    read_message_history=True,
    send_messages=True,
    speak=True,
    use_external_emojis=True,
    use_voice_activation=True,
    view_audit_log=True,
    view_channel=True,
)


def invite_url(client_id: str, guild_id: str | None = None) -> str:
    parametres = {
        "client_id": client_id,
        "permissions": INVITE_PERMISSIONS.value,
        "integration_type": "0",
        "scope": "bot",
    }
    if guild_id:
        parametres["guild_id"] = guild_id
        parametres["disable_guild_select"] = "true"
    return "https://discord.com/oauth2/authorize?" + urlencode(parametres)
