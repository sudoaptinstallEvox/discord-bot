## By j6hf - langue.py
## Pas de betises avec mon bot

import json
import logging
from contextvars import ContextVar

from core.chemins import asset_path
from core.stockage import LANGUE_FILE, langue_data, sauvegarder_json


LANGUE_NOMS = {
    "fr": "Français",
    "en": "English",
}
LANGUES = tuple(LANGUE_NOMS)
_CATALOGUES = {}
_TRADUCTIONS_INVERSES = {}
_GUILD_CONTEXT = ContextVar("mybot_language_guild", default=None)
LOGGER = logging.getLogger("monbot.language")


def langue_serveur(guild_id) -> str:
    try:
        configuration = langue_data.get(str(int(guild_id)), {})
        code = configuration.get("langue", "fr") if isinstance(configuration, dict) else "fr"
        return code if code in LANGUES else "fr"
    except (TypeError, ValueError):
        return "fr"


def catalogue(code: str) -> dict:
    code = code if code in LANGUES else "fr"
    if code not in _CATALOGUES:
        chemin = asset_path("lang", f"{code}.json")
        try:
            contenu = json.loads(chemin.read_text(encoding="utf-8"))
            _CATALOGUES[code] = contenu if isinstance(contenu, dict) else {}
            if code not in ("fr", "en") and not _CATALOGUES[code]:
                LOGGER.info(
                    "Catalogue de langue %s vide; utilisation du repli anglais.",
                    code,
                )
        except (OSError, json.JSONDecodeError):
            LOGGER.warning(
                "Catalogue de langue %s indisponible; utilisation du repli anglais.",
                code,
            )
            _CATALOGUES[code] = catalogue("en") if code != "fr" else {}
    return _CATALOGUES[code]


def t(guild_id, cle: str, **valeurs) -> str:
    code = langue_serveur(guild_id)
    texte = catalogue(code).get(cle)
    if texte is None:
        fallback = catalogue("en") if code != "fr" else catalogue("fr")
        texte = fallback.get(cle, catalogue("fr").get(cle, cle))
    try:
        return texte.format(**valeurs)
    except (KeyError, ValueError):
        return texte


def definir_langue(guild_id, code: str) -> bool:
    if code not in LANGUES:
        return False
    langue_data[str(int(guild_id))] = {"langue": code}
    sauvegarder_json(LANGUE_FILE, langue_data)
    return True


def definir_contexte(guild_id):
    _GUILD_CONTEXT.set(guild_id)


def guild_contexte():
    return _GUILD_CONTEXT.get()


def traduire_texte(texte, guild_id=None):
    if texte is None or not isinstance(texte, str):
        return texte
    guild_id = guild_contexte() if guild_id is None else guild_id
    code = langue_serveur(guild_id)
    if code == "fr":
        return texte
    if code not in _TRADUCTIONS_INVERSES:
        francais = catalogue("fr")
        traductions = catalogue(code)
        anglais = catalogue("en")
        inverse = {}
        for cle, valeur in francais.items():
            inverse.setdefault(valeur, traductions.get(cle, anglais.get(cle, valeur)))
        _TRADUCTIONS_INVERSES[code] = inverse
    return _TRADUCTIONS_INVERSES[code].get(texte, texte)
