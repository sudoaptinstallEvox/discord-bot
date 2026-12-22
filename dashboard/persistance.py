## By j6hf - persistance.py
## Pas de betises avec mon bot

import json
import os
import tempfile
from pathlib import Path


def sauvegarder_json(fichier, data):
    from core.fichiers_serveur import write_dataset

    return write_dataset(Path(fichier).name, data)


def ecrire_json_prive(chemin, data):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    descripteur, nom = tempfile.mkstemp(prefix=f".{chemin.stem}-", suffix=".tmp", dir=chemin.parent)
    temporaire = Path(nom)
    try:
        with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as flux:
            json.dump(data, flux, ensure_ascii=False, separators=(",", ":"))
            flux.flush()
            os.fsync(flux.fileno())
        if os.name != "nt":
            os.chmod(temporaire, 0o600)
        os.replace(temporaire, chemin)
    except BaseException:
        temporaire.unlink(missing_ok=True)
        raise


def ecrire_image(chemin, contenu):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f"{chemin.name}.tmp")
    try:
        temporaire.write_bytes(contenu)
        os.replace(temporaire, chemin)
    except BaseException:
        temporaire.unlink(missing_ok=True)
        raise
