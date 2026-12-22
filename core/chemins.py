## By j6hf - chemins.py
## Pas de betises avec mon bot

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLOBAL_DATA_DIR = ROOT / "save" / "global_v2"
ASSETS_DIR = ROOT / "assets"

DATA_FILES = {
    "config.json": "config",
    "reglement.json": "config",
    "autoroles.json": "config",
    "autoroles_vocal.json": "config",
    "ticket_config.json": "config",
    "arrivee_depart.json": "config",
    "honeypot.json": "config",
    "verification.json": "config",
    "logs_config.json": "config",
    "statistiques_config.json": "config",
    "permissions_config.json": "config",
    "whitelist.json": "config",
    "hierarchie_config.json": "config",
    "commandes_personnalisees.json": "config",
    "tagroles.json": "config",
    "tickets.json": "state",
    "tickets_archives.json": "state",
    "invitations.json": "state",
    "prise_service.json": "state",
    "avis.json": "state",
    "avis_cooldowns.json": "state",
    "evenements.json": "state",
    "giveaways.json": "state",
    "economie_config.json": "config",
    "vocal_support.json": "config",
    "pingvocal.json": "config",
    "langue.json": "config",
    "messages_panel.json": "config",
    "notifications.json": "config",
    "moderation_state.json": "state",
    "warnings.json": "state",
    "sondages.json": "state",
    "owner_data.json": "state",
    "stats_globales.json": "state",
    "absences.json": "state",
    "smartlog.json": "state",
    "suggestions.json": "state",
    "premium_data.json": "state",
    "niveaux.json": "state",
    "economie.json": "state",
    "vocal_bot.json": "state",
    "securite.json": "security",
    "securite_state.json": "security",
    "backups.json": "backups",
    "antiraid.json": "archive/security",
    "antiraid_state.json": "archive/security",
}


def data_path(name: str | Path) -> Path:
    path = Path(name)
    if path.is_absolute():
        return path
    filename = path.name
    for marker in (".corrompu-", ".tmp"):
        if marker in filename:
            filename = filename.split(marker, 1)[0]
    category = DATA_FILES.get(filename)
    if category == "config":
        folder = "configuration"
    elif category in ("security", "archive/security"):
        folder = "security"
    elif category == "backups":
        folder = "backups"
    else:
        folder = "state"
    return GLOBAL_DATA_DIR / folder / filename


def asset_path(*parts: str) -> Path:
    return ASSETS_DIR.joinpath(*parts)


def _move_once(source: Path, target: Path) -> None:
    if not source.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and target.is_dir():
        for child in source.iterdir():
            _move_once(child, target / child.name)
        try:
            source.rmdir()
        except OSError:
            pass
        return
    if target.exists():
        return
    shutil.move(str(source), str(target))


def migrate_legacy_layout() -> None:
    asset_path("icons", "pack").mkdir(parents=True, exist_ok=True)
    asset_path("tickets").mkdir(parents=True, exist_ok=True)

    _move_once(ROOT / "icons.json", asset_path("icons", "icons.json"))
    _move_once(ROOT / "icons", asset_path("icons", "pack"))
    _move_once(ROOT / "ticket_images", asset_path("tickets"))


migrate_legacy_layout()

