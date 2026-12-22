## By j6hf - schemas.py
## Pas de betises avec mon bot

SYSTEMES_MODULES = (
    {
        "id": "suggestions",
        "label": "Suggestions",
        "description": "Suggestions envoyées par les membres et leurs votes.",
        "fields": (
            ("actif", "bool", "Activer les suggestions"),
            ("salon_id", "channel", "Salon des suggestions"),
            ("role_vote_id", "role", "Rôle autorisé à voter"),
            ("role_staff_id", "role", "Rôle du staff"),
            ("salon_ok_id", "channel", "Salon des suggestions acceptées"),
            ("salon_ko_id", "channel", "Salon des suggestions refusées"),
            ("couleur", "choice", "Couleur",
             ("Argent", "Violet", "Lumineux", "Lavande", "Vert", "Orange", "Rouge")),
        ),
    },
    {
        "id": "tagroles",
        "label": "Rôles par tag",
        "description": "Attribue des rôles selon le tag de serveur affiché par le membre.",
        "fields": (
            ("actif", "bool", "Activer les rôles par tag"),
            ("tag", "text", "Tag du serveur"),
            ("roles_add", "roles", "Rôles à ajouter"),
            ("roles_remove", "roles", "Rôles à retirer"),
        ),
    },
    {
        "id": "absences",
        "label": "Absences",
        "description": "Déclarations d'absence du staff.",
        "fields": (
            ("actif", "bool", "Activer les absences"),
            ("salon_id", "channel", "Salon des absences"),
            ("role_gerer_id", "role", "Rôle qui gère les absences"),
            ("panel_salon_id", "channel", "Salon du panneau public"),
            ("panel_titre", "text", "Titre du panneau"),
            ("panel_texte", "textarea", "Texte du panneau"),
        ),
    },
    {
        "id": "hierarchie",
        "label": "Hiérarchie",
        "description": "Panneau public de la hiérarchie du serveur.",
        "fields": (
            ("actif", "bool", "Activer la hiérarchie"),
            ("salon_id", "channel", "Salon du panneau"),
            ("afficher_membres", "bool", "Afficher les membres"),
        ),
    },
    {
        "id": "invitations",
        "label": "Invitations",
        "description": "Suivi des invitations et annonce des arrivées.",
        "fields": (
            ("channel_id", "channel", "Salon des annonces d'invitation"),
            ("ping_nouveau_membre", "bool", "Mentionner le nouveau membre"),
        ),
    },
    {
        "id": "honeypot",
        "label": "Honeypot",
        "description": "Salon piège et sanction automatique.",
        "fields": (
            ("sanction", "choice", "Sanction", ("kick", "softban", "ban")),
            ("channel_id", "channel", "Salon piège"),
        ),
    },
    {
        "id": "service",
        "label": "Prise de service",
        "description": "Panneau de prise de service du staff.",
        "fields": (
            ("salon_id", "channel", "Salon du panneau"),
            ("panel_titre", "text", "Titre du panneau"),
            ("panel_texte", "textarea", "Texte du panneau"),
        ),
    },
    {
        "id": "statistiques",
        "label": "Statistiques",
        "description": "Compteurs affichés dans les salons ou dans un message.",
        "fields": (
            ("actif", "bool", "Activer les statistiques"),
            ("mode", "choice", "Mode", ("vocal", "message", "les_deux")),
            ("role_suivi_id", "role", "Rôle suivi"),
            ("categorie_id", "category", "Catégorie des salons de compteurs"),
            ("stats_vocal", "stats", "Compteurs vocaux"),
            ("stats_message", "stats", "Compteurs de message"),
        ),
    },
)

REGLEMENT_COULEURS = ("primary", "secondary", "success", "danger")

COMMANDES_TYPES = {
    "annonce": "Annonce",
    "info": "Information",
    "boutons": "Boutons",
    "mention": "Mention",
    "embed": "Envoyer un message enregistré",
    "role_add": "Ajouter un rôle",
    "role_remove": "Retirer un rôle",
}


COMMANDES_CONTENU = {
    "annonce": (
        ("titre", "text", "Titre"),
        ("description", "textarea", "Description"),
        ("couleur", "text", "Couleur (#RRGGBB)"),
        ("footer", "text", "Pied de page"),
        ("image", "text", "URL de l’image"),
        ("miniature", "text", "URL de la miniature"),
        ("mention_role_id", "role", "Rôle mentionné"),
    ),
    "info": (
        ("texte", "textarea", "Texte"),
        ("titre", "text", "Titre de l’embed"),
        ("couleur", "text", "Couleur (#RRGGBB)"),
        ("embed", "bool", "Afficher en embed"),
    ),
    "boutons": (
        ("titre", "text", "Titre"),
        ("description", "textarea", "Description"),
        ("boutons", "links", "Boutons"),
    ),
    "mention": (
        ("texte", "textarea", "Texte"),
        ("mention_role_id", "role", "Rôle mentionné"),
    ),
    "embed": (
        ("message_id", "saved_message", "Message enregistré"),
    ),
    "role_add": (
        ("role_id", "role", "Rôle à attribuer"),
    ),
    "role_remove": (
        ("role_id", "role", "Rôle à retirer"),
    ),
}

TICKET_PANEL_COLORS = {
    "violet": "#6C5CE7", "magenta": "#D946EF", "profond": "#4C1D95",
    "bleu": "#3B82F6", "cyan": "#06B6D4", "vert": "#22C55E",
    "citron": "#84CC16", "jaune": "#EAB308", "orange": "#F97316",
    "rouge": "#EF4444", "rose": "#EC4899", "gris": "#64748B",
}

LIMITES_TEXTE_COMMANDES = {
    "titre": 256,
    "description": 2000,
    "couleur": 7,
    "footer": 2048,
    "image": 500,
    "miniature": 500,
    "texte": 2000,
}
LIMITES_TEXTE_SYSTEMES = {"text": 256, "textarea": 2000}

LIBELLES_JOURNAUX = {
    "membres": "Membres",
    "messages": "Messages",
    "moderation": "Modération",
    "roles": "Rôles",
    "salons": "Salons",
    "serveur": "Serveur",
    "vocaux": "Vocaux",
    "mybot": "MonBot",
}
