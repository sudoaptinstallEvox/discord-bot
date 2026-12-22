## By j6hf - niveaux.py
## Pas de betises avec mon bot

from core import ui


NIVEAUX = {
    1: {
        "nom": "Standard",
        "couleur": ui.SUCCES,
        "description": "Surveillance active, alertes informatives, "
                       "réponses limitées et sûres.",
        "facteur_seuils": 1.0,
        "actions_auto": {"supprimer", "avertir", "mute"},
        "cooldown_alerte": 600,
        "ping_critique_seulement": True,
        "renfort_auto": False,
    },
    2: {
        "nom": "Renforcée",
        "couleur": ui.INFO,
        "description": "Détection plus rapide, alertes prioritaires, "
                       "réponses automatiques si l'auteur est identifié.",
        "facteur_seuils": 0.75,
        "actions_auto": {"supprimer", "avertir", "mute",
                         "strip_roles", "supprimer_webhook",
                         "expulser_bot", "retirer_roles_ajouteur"},
        "cooldown_alerte": 480,
        "ping_critique_seulement": False,
        "renfort_auto": True,
    },
    3: {
        "nom": "Maximale",
        "couleur": ui.AVERTISSEMENT,
        "description": "Seuils stricts, alertes critiques, réponses "
                       "graduées et mesures temporaires possibles.",
        "facteur_seuils": 0.5,
        "actions_auto": {"supprimer", "avertir", "mute",
                         "strip_roles", "supprimer_webhook",
                         "expulser_bot", "retirer_roles_ajouteur",
                         "expulser", "bannir",
                         "expulser_ajouteur", "bannir_ajouteur"},
        "cooldown_alerte": 360,
        "ping_critique_seulement": False,
        "renfort_auto": True,
    },
}

CLE_VALIDE = (1, 2, 3)


def infos(niveau: int) -> dict:
    return NIVEAUX.get(niveau, NIVEAUX[1])


def nom(niveau: int) -> str:
    return f"{infos(niveau)['nom']} (Niveau {niveau})"


def facteur_seuils(conf_serveur: dict) -> float:
    try:
        niveau = int(conf_serveur.get("niveau", 2))
    except Exception:
        niveau = 2
    f = infos(niveau)["facteur_seuils"]

    if conf_serveur.get("_renfort"):
        f *= 0.5

    return f


def action_auto_permise(conf_serveur: dict, action: str) -> bool:
    try:
        niveau = int(conf_serveur.get("niveau", 2))
    except Exception:
        niveau = 2
    return action in infos(niveau)["actions_auto"]


def cooldown_alerte(conf_serveur: dict) -> int:
    try:
        niveau = int(conf_serveur.get("niveau", 2))
    except Exception:
        niveau = 2
    return infos(niveau)["cooldown_alerte"]


def ping_sur_critique_seulement(conf_serveur: dict) -> bool:
    try:
        niveau = int(conf_serveur.get("niveau", 2))
    except Exception:
        niveau = 2
    return infos(niveau)["ping_critique_seulement"]


def lignes_regles(niveau: int) -> list:
    d = infos(niveau)
    e_cloche = str(ui.icone("mail_plus") or "")
    e_engrenage = str(ui.icone("gear") or "")
    lignes = [
        f"Seuils × {d['facteur_seuils']:.2f}",
        f"{e_cloche}{' ' if e_cloche else ''}Alerte "
        + ("discret : ping uniquement sur les incidents critiques"
           if d["ping_critique_seulement"]
           else "prioritaire : ping sur chaque incident"),
        f"{e_engrenage}{' ' if e_engrenage else ''}Actions auto : "
        + ", ".join(sorted(d["actions_auto"])),
    ]
    if d["renfort_auto"]:
        e_renfort = str(ui.icone("shield_check") or "")
        lignes.append(f"{e_renfort}{' ' if e_renfort else ''}Renfort "
                      "automatique des seuils pendant un incident")
    return lignes

