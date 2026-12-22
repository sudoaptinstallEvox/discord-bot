## By j6hf - journalisation.py
## Pas de betises avec mon bot

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from core.chemins import ROOT

NIVEAUX = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
MARQUEUR = "_monbot_journalisation"


def niveau_demande() -> int:
    nom = (os.environ.get("LOG_LEVEL") or "INFO").strip().upper()
    return getattr(logging, nom) if nom in NIVEAUX else logging.INFO


def configurer() -> None:
    racine = logging.getLogger()
    if getattr(racine, MARQUEUR, False):
        return

    niveau = niveau_demande()
    racine.setLevel(niveau)
    formateur = logging.Formatter(FORMAT)

    flux = logging.StreamHandler()
    flux.setFormatter(formateur)
    flux.setLevel(niveau)
    racine.addHandler(flux)

    try:
        dossier = ROOT / "save" / "logs"
        dossier.mkdir(parents=True, exist_ok=True)
        fichier = RotatingFileHandler(
            dossier / "monbot.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        fichier.setFormatter(formateur)
        fichier.setLevel(niveau)
        racine.addHandler(fichier)
    except OSError as erreur:
        racine.warning("Journal fichier indisponible : %s", erreur)

    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)

    setattr(racine, MARQUEUR, True)
