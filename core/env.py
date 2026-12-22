## By j6hf - env.py
## Pas de betises avec mon bot

import os
from pathlib import Path


def charger_env(chemin=None):
    fichier = Path(chemin) if chemin else Path(__file__).resolve().parents[1] / ".env"
    if not fichier.is_file():
        return
    for ligne in fichier.read_text(encoding="utf-8-sig").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        os.environ.setdefault(cle.strip(), valeur.strip().strip("\"'"))
