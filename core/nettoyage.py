## By j6hf - nettoyage.py
## Pas de betises avec mon bot

import os
import shutil
from pathlib import Path


def supprimer_pycache(racine: Path) -> int:
    supprimes = 0

    def signaler_erreur(erreur: OSError) -> None:
        print(f"[AVERTISSEMENT] Lecture impossible pendant le nettoyage : {erreur}")

    for parent, dossiers, _ in os.walk(racine, onerror=signaler_erreur):
        if "__pycache__" not in dossiers:
            continue
        chemin = Path(parent) / "__pycache__"
        dossiers.remove("__pycache__")
        try:
            if chemin.is_symlink():
                chemin.unlink()
            else:
                shutil.rmtree(chemin)
        except OSError as erreur:
            print(f"[AVERTISSEMENT] Suppression impossible ({chemin}) : {erreur}")
        else:
            supprimes += 1

    if supprimes:
        print(f"[OK] Caches Python supprimés : {supprimes}")
    return supprimes
