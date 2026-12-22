## By j6hf - evenements.py
## Pas de betises avec mon bot

import time
from dataclasses import dataclass

from core import ui


INFORMATIF = "informatif"
SUSPECT = "suspect"
CRITIQUE = "critique"

COULEURS = {
    INFORMATIF: ui.VIOLET,
    SUSPECT: ui.AVERTISSEMENT,
    CRITIQUE: ui.ERREUR,
}

_ICONE_SEVERITE = {
    INFORMATIF: "doc",
    SUSPECT: "shield",
    CRITIQUE: "cross",
}


def emoji_severite(severite: str) -> str:
    e = ui.icone(_ICONE_SEVERITE.get(severite, "shield"))
    return str(e) if e else ""

FENETRE_DEFAUT = 30.0


@dataclass
class Evenement:
    type: str
    guild_id: int
    t: float = None
    auteur_id: int = None
    cible: str = ""
    poids: float = 1.0
    gravite: int = 1
    confiable: bool = False
    detail: str = ""

    def __post_init__(self):
        if self.t is None:
            self.t = time.time()
        if not self.detail:
            self.detail = self.type.replace("_", " ")


LIBELLES = {
    "vague_arrivees": "Arrivée massive de membres",
    "mini_vague": "Vagues d'arrivées rapprochées",
    "comptes_recents": "Comptes trop récents",
    "compte_suspect": "Comptes au profil similaire",
    "depart_rapide": "Membres qui partent juste après leur arrivée",
    "spam_flood": "Flood de messages",
    "spam_dupliques": "Messages identiques répétés",
    "spam_salon": "Spam dans plusieurs salons",
    "mention_massive": "Mentions massives",
    "mention_everyone": "Mention @everyone / @here",
    "invitation": "Invitation Discord non autorisée",
    "lien_interdit": "Lien interdit",
    "bot_ajoute": "Bot ajouté au serveur",
    "destruction_serveur": "Destruction du serveur",
    "creation_massive": "Créations massives de ressources",
    "modifications_repetees": "Modifications répétées de ressources",
    "webhook_suspect": "Webhook créé suspect",
}


def libelle_type(type_incident: str) -> str:
    if type_incident in LIBELLES:
        return LIBELLES[type_incident]
    return type_incident.replace("_", " ").capitalize()

