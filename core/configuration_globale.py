## By j6hf - configuration_globale.py
## Pas de betises avec mon bot

import json
import logging
import os
import re
import tempfile
from pathlib import Path
from string import Formatter

from core.chemins import ROOT

CONFIG_DIR = ROOT / "config"
STATUS_CONFIG_FILE = CONFIG_DIR / "status.json"
LEGACY_ACTIVITY_CONFIG_FILE = CONFIG_DIR / "activity_config.json"
ACTIVITY_CONFIG_FILE = STATUS_CONFIG_FILE
BOT_CONFIG_FILE = CONFIG_DIR / "bot.json"
EMBED_CONFIG_FILE = CONFIG_DIR / "embed_config.json"
FOUNDER_CONFIG_FILE = CONFIG_DIR / "founder_config.json"
AVIS_CONFIG_FILE = CONFIG_DIR / "avis.json"
LOGGER = logging.getLogger("mybot.config")

_BOT_DEFAULTS = {"parametre": "Private", "status": "Disponible"}
_ACTIVITY_DEFAULTS = {
    "support_guild_id": "0",
    "support_voice_channel_id": "",
    "support_server": "https://discord.gg/ton-serveur",
    "rotation_seconds": 60,
    "statuses": [
        "◇ MonBot • Support 24/7",
        "◇ MonBot • Simple et efficace",
        "📊 {servers_ttlcount} serveurs • {members_ttlcount} membres uniques",
        "🔗 {support_server}",
        "Commandes : /help",
    ],
}
_BOT_MODES = {"private": "Private", "public": "Public"}
_BOT_STATUSES = {
    "disponible": "Disponible",
    "en maintenance": "En Maintenance",
}
_FOUNDER_DEFAULTS = {"userid": []}
_AVIS_DEFAULTS = {"WebhookURL": "", "AntiSpam": 172800}
_EMBED_DEFAULTS = {
    "colors": {
        "primary": "#B7BEC8",
        "bright": "#D8DEE8",
        "lavender": "#E7EBF0",
        "deep": "#717985",
        "background": "#191B20",
        "button_background": "#2C3037",
        "success": "#3DD68C",
        "error": "#E5484D",
        "warning": "#F5A524",
        "info": "#B7BEC8",
    },
    "footer": {"text": "◇ MonBot", "icon_url": None},
    "bypass_explicit_color": True,
}
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_AVIS_WEBHOOK_RE = re.compile(
    r"^https://(?:(?:canary|ptb)\.)?(?:discord\.com|discordapp\.com)/api/webhooks/\d+/[\w.-]+/?$"
)
_STATUS_PLACEHOLDERS = frozenset({
    "servers", "members", "servers_ttlcount", "members_ttlcount",
    "support_server", "prefix",
})


def _write_json(path: Path, value: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_DIR.is_symlink() or CONFIG_DIR.resolve().parent != ROOT.resolve():
        raise ValueError(f"Dossier de configuration invalide : {CONFIG_DIR}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=CONFIG_DIR
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Nettoyage du fichier temporaire impossible : %s", temporary)
        raise


def _read_json(path: Path, defaults: dict) -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_DIR.is_symlink() or CONFIG_DIR.resolve().parent != ROOT.resolve():
        raise ValueError(f"Dossier de configuration invalide : {CONFIG_DIR}")
    if path.is_symlink():
        raise ValueError(f"Fichier de configuration symbolique refusé : {path}")
    if not path.exists():
        _write_json(path, defaults)
        return json.loads(json.dumps(defaults))
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("Fichier de configuration trop volumineux.")
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise RuntimeError(f"Configuration illisible : {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"La configuration doit être un objet JSON : {path}")
    return value


def _load_founder_config() -> dict:
    raw = _read_json(FOUNDER_CONFIG_FILE, _FOUNDER_DEFAULTS)
    valeurs = raw.get("userid")
    if not isinstance(valeurs, list):
        valeurs = []
    owners = [int(v) for v in valeurs if str(v).isascii() and str(v).isdecimal() and int(v) > 0]
    if not owners:
        LOGGER.warning("Aucun owner dans %s, mets ton ID Discord dedans.", FOUNDER_CONFIG_FILE)
    return {"userid": owners}


def _load_bot_config() -> dict:
    raw = _read_json(BOT_CONFIG_FILE, _BOT_DEFAULTS)
    mode = raw.get("parametre")
    status = raw.get("status")
    if not isinstance(mode, str) or mode.casefold() not in _BOT_MODES:
        LOGGER.warning(
            "Paramètre bot invalide dans %s; le mode Private sera utilisé.",
            BOT_CONFIG_FILE,
        )
        mode = _BOT_DEFAULTS["parametre"]
    else:
        mode = _BOT_MODES[mode.casefold()]
    if not isinstance(status, str) or status.casefold() not in _BOT_STATUSES:
        LOGGER.warning(
            "Statut bot invalide dans %s; le statut Disponible sera utilisé.",
            BOT_CONFIG_FILE,
        )
        status = _BOT_DEFAULTS["status"]
    else:
        status = _BOT_STATUSES[status.casefold()]
    return {"parametre": mode, "status": status}


def _status_template_valid(status: str) -> bool:
    try:
        return all(
            field is None or (
                field in _STATUS_PLACEHOLDERS and not format_spec and conversion is None
            )
            for _, field, format_spec, conversion in Formatter().parse(status)
        )
    except ValueError:
        return False


def _load_activity_config() -> dict:
    if STATUS_CONFIG_FILE.exists():
        raw = _read_json(STATUS_CONFIG_FILE, _ACTIVITY_DEFAULTS)
        if LEGACY_ACTIVITY_CONFIG_FILE.exists() and raw == _ACTIVITY_DEFAULTS:
            legacy = _read_json(LEGACY_ACTIVITY_CONFIG_FILE, _ACTIVITY_DEFAULTS)
            if legacy != _ACTIVITY_DEFAULTS:
                raw = legacy
                _write_json(STATUS_CONFIG_FILE, raw)
                LOGGER.info("Configuration personnalisée migrée depuis %s.", LEGACY_ACTIVITY_CONFIG_FILE)
    elif LEGACY_ACTIVITY_CONFIG_FILE.exists():
        raw = _read_json(LEGACY_ACTIVITY_CONFIG_FILE, _ACTIVITY_DEFAULTS)
        _write_json(STATUS_CONFIG_FILE, raw)
        LOGGER.info("Configuration des statuts migrée vers %s.", STATUS_CONFIG_FILE)
    else:
        raw = _read_json(STATUS_CONFIG_FILE, _ACTIVITY_DEFAULTS)
    interval = raw.get("rotation_seconds", _ACTIVITY_DEFAULTS["rotation_seconds"])
    if isinstance(interval, bool) or not isinstance(interval, int) or not 30 <= interval <= 3600:
        LOGGER.warning("Intervalle de rotation invalide dans %s; 60 secondes seront utilisées",
                       ACTIVITY_CONFIG_FILE)
        interval = _ACTIVITY_DEFAULTS["rotation_seconds"]

    raw_statuses = raw.get("statuses", _ACTIVITY_DEFAULTS["statuses"])
    if not isinstance(raw_statuses, list) or len(raw_statuses) > 10:
        LOGGER.warning("Liste de statuts invalide dans %s; valeurs par défaut utilisées",
                       ACTIVITY_CONFIG_FILE)
        raw_statuses = _ACTIVITY_DEFAULTS["statuses"]
    statuses = []
    for status in raw_statuses:
        if (not isinstance(status, str) or not status.strip() or len(status) > 128
                or not _status_template_valid(status)):
            LOGGER.warning("Statut invalide ignoré dans %s", ACTIVITY_CONFIG_FILE)
            continue
        statuses.append(status.strip())

    support_server = raw.get("support_server", _ACTIVITY_DEFAULTS["support_server"])
    if (not isinstance(support_server, str) or len(support_server) > 2048
            or not support_server.startswith("https://")):
        LOGGER.warning(
            "Lien support invalide dans %s; valeur par défaut utilisée.",
            ACTIVITY_CONFIG_FILE,
        )
        support_server = _ACTIVITY_DEFAULTS["support_server"]

    support_guild_id = raw.get("support_guild_id", _ACTIVITY_DEFAULTS["support_guild_id"])
    support_voice_channel_id = raw.get(
        "support_voice_channel_id", _ACTIVITY_DEFAULTS["support_voice_channel_id"]
    )
    for name, value, required in (
        ("support_guild_id", support_guild_id, True),
        ("support_voice_channel_id", support_voice_channel_id, False),
    ):
        if value in ("", None) and not required:
            continue
        if (isinstance(value, bool) or not str(value).isascii()
                or not str(value).isdecimal() or not 0 <= int(value) < 2**64):
            raise ValueError(f"{name} invalide dans {ACTIVITY_CONFIG_FILE}")

    configuration = {
        "support_guild_id": str(int(support_guild_id)),
        "support_voice_channel_id": (
            str(int(support_voice_channel_id)) if support_voice_channel_id else ""
        ),
        "support_server": support_server,
        "rotation_seconds": interval,
        "statuses": statuses,
    }
    try:
        LEGACY_ACTIVITY_CONFIG_FILE.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        LOGGER.warning(
            "Ancienne configuration non supprimée (%s) : %s",
            LEGACY_ACTIVITY_CONFIG_FILE,
            exc,
        )
    else:
        LOGGER.info("Ancienne configuration supprimée : %s", LEGACY_ACTIVITY_CONFIG_FILE)
    return configuration


def _load_embed_config() -> dict:
    raw = _read_json(EMBED_CONFIG_FILE, _EMBED_DEFAULTS)
    raw_colors = raw.get("colors")
    if not isinstance(raw_colors, dict):
        LOGGER.warning("Palette invalide dans %s ; palette par défaut utilisée", EMBED_CONFIG_FILE)
        raw_colors = {}
    colors = {}
    for name, default in _EMBED_DEFAULTS["colors"].items():
        value = raw_colors.get(name, default)
        if not isinstance(value, str) or not _COLOR_RE.fullmatch(value):
            LOGGER.warning("Couleur invalide '%s' dans %s ; valeur par défaut utilisée", name, EMBED_CONFIG_FILE)
            value = default
        colors[name] = value.upper()

    raw_footer = raw.get("footer")
    if not isinstance(raw_footer, dict):
        LOGGER.warning("Pied de page invalide dans %s ; pied de page par défaut utilisé", EMBED_CONFIG_FILE)
        raw_footer = {}
    footer_text = raw_footer.get("text", _EMBED_DEFAULTS["footer"]["text"])
    if not isinstance(footer_text, str) or len(footer_text) > 2048:
        LOGGER.warning("Texte de pied de page invalide dans %s ; valeur par défaut utilisée", EMBED_CONFIG_FILE)
        footer_text = _EMBED_DEFAULTS["footer"]["text"]
    icon_url = raw_footer.get("icon_url")
    if icon_url is not None and (
        not isinstance(icon_url, str)
        or len(icon_url) > 2048
        or not icon_url.startswith(("https://", "http://"))
    ):
        LOGGER.warning("URL du pied de page invalide dans %s ; icône désactivée", EMBED_CONFIG_FILE)
        icon_url = None

    bypass = raw.get("bypass_explicit_color", True)
    if not isinstance(bypass, bool):
        LOGGER.warning("Option bypass_explicit_color invalide dans %s ; valeur par défaut utilisée", EMBED_CONFIG_FILE)
        bypass = True
    return {
        "colors": colors,
        "footer": {"text": footer_text, "icon_url": icon_url},
        "bypass_explicit_color": bypass,
    }


def _load_avis_config() -> dict:
    raw = _read_json(AVIS_CONFIG_FILE, _AVIS_DEFAULTS)
    webhook_url = raw.get("WebhookURL", _AVIS_DEFAULTS["WebhookURL"])
    if not isinstance(webhook_url, str) or (
        webhook_url and not _AVIS_WEBHOOK_RE.fullmatch(webhook_url.strip())
    ):
        LOGGER.warning(
            "WebhookURL invalide dans %s ; la réception des avis est désactivée",
            AVIS_CONFIG_FILE,
        )
        webhook_url = ""
    else:
        webhook_url = webhook_url.strip()

    anti_spam = raw.get("AntiSpam", _AVIS_DEFAULTS["AntiSpam"])
    if (isinstance(anti_spam, bool) or not isinstance(anti_spam, int)
            or not 0 <= anti_spam <= 31_536_000):
        LOGGER.warning(
            "AntiSpam invalide dans %s ; délai de deux jours utilisé",
            AVIS_CONFIG_FILE,
        )
        anti_spam = _AVIS_DEFAULTS["AntiSpam"]
    return {"WebhookURL": webhook_url, "AntiSpam": anti_spam}


ACTIVITY_CONFIG = _load_activity_config()
BOT_CONFIG = _load_bot_config()
FOUNDER_CONFIG = _load_founder_config()
EMBED_CONFIG = _load_embed_config()
AVIS_CONFIG = _load_avis_config()
