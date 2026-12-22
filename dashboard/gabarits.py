## By j6hf - gabarits.py
## Pas de betises avec mon bot

from html import escape

ERROR_PAGES = {
    "fr": {
        400: ("Requête invalide", "La demande n’a pas pu être traitée. Vérifie l’adresse et réessaie."),
        401: ("Connexion requise", "Connecte ton compte Discord pour ouvrir cette page."),
        403: ("Accès refusé", "Tu n’as pas la permission d’ouvrir cette page."),
        404: ("Page introuvable", "Cette page n’existe pas ou a été déplacée."),
        405: ("Méthode refusée", "Cette page ne peut pas être ouverte de cette façon."),
        409: ("Conflit", "La demande entre en conflit avec l’état actuel. Recharge la page."),
        410: ("Lien expiré", "Ce lien n’est plus valide. Demandes-en un nouveau."),
        413: ("Fichier trop lourd", "Le contenu envoyé dépasse la taille autorisée."),
        429: ("Trop de demandes", "Attends un instant, puis réessaie."),
        500: ("Erreur du serveur", "Une erreur interne est survenue. Réessaie dans un moment."),
        502: ("Service indisponible", "Un service externe ne répond pas. Réessaie dans un moment."),
        503: ("Service indisponible", "Le service est arrêté pour le moment. Réessaie plus tard."),
    },
    "en": {
        400: ("Invalid request", "The request could not be processed. Check the address and try again."),
        401: ("Sign-in required", "Sign in with Discord to open this page."),
        403: ("Access denied", "You do not have permission to open this page."),
        404: ("Page not found", "This page does not exist or has moved."),
        405: ("Method not allowed", "This page cannot be opened this way."),
        409: ("Conflict", "The request conflicts with the current state. Reload the page."),
        410: ("Link expired", "This link is no longer valid. Request a new one."),
        413: ("File too large", "The content sent exceeds the allowed size."),
        429: ("Too many requests", "Wait a moment, then try again."),
        500: ("Server error", "An internal error occurred. Try again in a moment."),
        502: ("Service unavailable", "An external service is not responding. Try again in a moment."),
        503: ("Service unavailable", "The service is stopped for now. Try again later."),
    },
}
ERREUR_INCONNUE = {
    "fr": ("Erreur", "La demande n’a pas pu aboutir. Réessaie dans un moment."),
    "en": ("Error", "The request could not be completed. Try again in a moment."),
}
LIENS = {
    "fr": {"accueil": "Retour à l’accueil", "panel": "Ouvrir le panel", "code": "Erreur"},
    "en": {"accueil": "Back to home", "panel": "Open the panel", "code": "Error"},
}
SCRIPT_THEME = (
    'if(window.self===window.top){try{var t=localStorage.getItem("monbot-theme")||"system";'
    "window.__siteStorage=true;"
    'var d=window.matchMedia("(prefers-color-scheme: dark)").matches;'
    'document.documentElement.dataset.theme=t==="system"?(d?"dark":"light"):t;}'
    'catch(e){window.__siteStorage=false;document.documentElement.dataset.theme="dark";}}'
    'else{window.__siteStorage=false;document.documentElement.dataset.theme="dark";}'
)


def titre_erreur(status, langue):
    return ERROR_PAGES.get(langue, ERROR_PAGES["fr"]).get(
        status, ERREUR_INCONNUE.get(langue, ERREUR_INCONNUE["fr"])
    )


def page_erreur(status, langue, nonce):
    liens = LIENS.get(langue, LIENS["fr"])
    titre, message = titre_erreur(status, langue)
    return (
        "<!doctype html>\n"
        f'<html lang="{escape(langue)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex">\n'
        f"<title>{escape(titre)} — MonBot</title>\n"
        '<link rel="icon" href="/assets/brand/favicon.svg" type="image/svg+xml">\n'
        f'<script nonce="{escape(nonce)}">{SCRIPT_THEME}</script>\n'
        '<link rel="stylesheet" href="/assets/css/style.css">\n'
        '<script src="/assets/js/theme.js"></script>\n'
        "</head>\n<body>\n"
        '<header class="topbar">\n'
        f'<a class="brand" href="/{langue}/">'
        '<span class="brand-mark" aria-hidden="true">'
        '<img src="/assets/brand/logo.svg" alt=""></span>'
        "<span><strong>MonBot</strong></span></a>\n"
        "</header>\n"
        '<main class="error-page">\n'
        f"<h1>{escape(titre)}</h1>\n"
        f"<p>{escape(message)}</p>\n"
        '<div class="error-actions">\n'
        f'<a class="button button-primary" href="/{langue}/">{liens["accueil"]}</a>\n'
        f'<a class="button button-quiet" href="/{langue}/dash">{liens["panel"]}</a>\n'
        "</div>\n"
        f'<p class="error-code">{liens["code"]} {int(status)}</p>\n'
        "</main>\n</body>\n</html>\n"
    )
