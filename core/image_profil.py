## By j6hf - image_profil.py
## Pas de betises avec mon bot

import io
import math

from PIL import Image, ImageDraw, ImageFilter

from core.image_bienvenue import police

PALETTES_NIVEAU = {
    "gris": {
        "nom": "GRIS",
        "accent": (148, 163, 184),
        "accent_clair": (226, 232, 240),
        "fond_haut": (26, 29, 38),
        "fond_bas": (13, 14, 19),
        "panneau": (26, 28, 37),
        "barre": (58, 63, 77),
        "texte_clair": (241, 245, 249),
        "texte_doux": (176, 184, 196),
    },
    "violet": {
        "nom": "VIOLET",
        "accent": (139, 92, 246),
        "accent_clair": (196, 181, 253),
        "fond_haut": (32, 22, 54),
        "fond_bas": (14, 11, 28),
        "panneau": (29, 23, 48),
        "barre": (66, 54, 102),
        "texte_clair": (245, 240, 255),
        "texte_doux": (190, 178, 214),
    },
    "orange": {
        "nom": "ORANGE",
        "accent": (249, 115, 22),
        "accent_clair": (253, 186, 116),
        "fond_haut": (54, 28, 15),
        "fond_bas": (22, 13, 10),
        "panneau": (44, 27, 20),
        "barre": (92, 60, 44),
        "texte_clair": (255, 243, 233),
        "texte_doux": (214, 184, 164),
    },
    "jaune": {
        "nom": "JAUNE",
        "accent": (234, 179, 8),
        "accent_clair": (253, 224, 71),
        "fond_haut": (54, 43, 12),
        "fond_bas": (22, 18, 8),
        "panneau": (45, 37, 17),
        "barre": (92, 79, 44),
        "texte_clair": (255, 250, 224),
        "texte_doux": (214, 203, 164),
    },
}


def palette_niveau(niveau: int) -> dict:
    try:
        valeur = int(niveau)
    except (TypeError, ValueError):
        valeur = 0
    if valeur >= 50:
        return PALETTES_NIVEAU["jaune"]
    if valeur >= 25:
        return PALETTES_NIVEAU["orange"]
    if valeur >= 10:
        return PALETTES_NIVEAU["violet"]
    return PALETTES_NIVEAU["gris"]


def _interpole(debut: int, fin: int, ratio: float) -> int:
    return round(debut + (fin - debut) * ratio)


def _ajuster_texte(dessin, texte: str, taille: int, largeur: int):
    contenu = texte or "Membre"
    while taille > 20:
        font = police(taille)
        if dessin.textbbox((0, 0), contenu, font=font)[2] <= largeur:
            return font, contenu
        taille -= 2
    font = police(taille)
    while contenu and dessin.textbbox((0, 0), contenu + "…", font=font)[2] > largeur:
        contenu = contenu[:-1]
    return font, contenu + "…" if contenu else "Membre"


def _dessiner_texte(dessin, position, texte: str, font, couleur, **options) -> None:
    try:
        dessin.text(position, texte, font=font, fill=couleur, **options)
    except UnicodeError:
        dessin.text(
            position, texte.encode("ascii", "replace").decode("ascii"),
            font=font, fill=couleur, **options
        )


def _fond_degrade(largeur: int, hauteur: int, palette: dict):
    fond = Image.new("RGBA", (largeur, hauteur), palette["fond_bas"] + (255,))
    dessin = ImageDraw.Draw(fond, "RGBA")
    haut = palette["fond_haut"]
    bas = palette["fond_bas"]
    for y in range(hauteur):
        ratio = y / max(1, hauteur - 1)
        dessin.line(
            (0, y, largeur, y),
            fill=(
                _interpole(haut[0], bas[0], ratio),
                _interpole(haut[1], bas[1], ratio),
                _interpole(haut[2], bas[2], ratio),
                255,
            ),
        )
    return fond


def _ajouter_halos(fond, palette: dict):
    halos = Image.new("RGBA", fond.size, (0, 0, 0, 0))
    dessin = ImageDraw.Draw(halos, "RGBA")
    largeur, hauteur = fond.size
    dessin.ellipse(
        (-160, -190, largeur * 0.48, hauteur + 90),
        fill=palette["accent"] + (82,),
    )
    dessin.ellipse(
        (largeur * 0.68, hauteur * 0.25, largeur + 180, hauteur * 1.75),
        fill=palette["accent_clair"] + (46,),
    )
    return Image.alpha_composite(fond, halos.filter(ImageFilter.GaussianBlur(88)))


def _pilule(dessin, x: int, y: int, largeur: int, hauteur: int,
            texte: str, fond, couleur, taille: int = 16) -> None:
    dessin.rounded_rectangle(
        (x, y, x + largeur, y + hauteur),
        radius=hauteur // 2, fill=fond,
    )
    _dessiner_texte(
        dessin, (x + largeur / 2, y + hauteur / 2), texte,
        police(taille), couleur, anchor="mm",
    )


def _barre_progression(dessin, x: int, y: int, largeur: int, hauteur: int,
                       ratio: float, palette: dict) -> None:
    ratio = min(1.0, max(0.0, ratio))
    dessin.rounded_rectangle(
        (x, y, x + largeur, y + hauteur),
        radius=hauteur // 2, fill=palette["barre"] + (255,),
    )
    remplie = int(largeur * ratio)
    if remplie <= 0:
        return
    remplie = max(remplie, hauteur)
    dessin.rounded_rectangle(
        (x, y, x + remplie, y + hauteur),
        radius=hauteur // 2, fill=palette["accent"] + (255,),
    )
    if remplie > hauteur * 2:
        dessin.rounded_rectangle(
            (x + 5, y + 4, x + remplie - 5, y + hauteur // 2 - 1),
            radius=max(2, hauteur // 6),
            fill=palette["accent_clair"] + (145,),
        )


def _coller_avatar(fond, dessin, avatar, centre_x: int, centre_y: int,
                   rayon: int, palette: dict, pseudo: str) -> None:
    dessin.ellipse(
        (centre_x - rayon - 14, centre_y - rayon - 14,
         centre_x + rayon + 14, centre_y + rayon + 14),
        fill=palette["accent"] + (55,),
    )
    dessin.ellipse(
        (centre_x - rayon - 8, centre_y - rayon - 8,
         centre_x + rayon + 8, centre_y + rayon + 8),
        fill=palette["panneau"] + (255,),
        outline=palette["accent"] + (255,), width=4,
    )
    visage = None
    if avatar:
        try:
            visage = Image.open(io.BytesIO(avatar)).convert("RGBA")
            resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
            visage = visage.resize((rayon * 2, rayon * 2), resampling)
        except (OSError, ValueError):
            visage = None
    masque = Image.new("L", (rayon * 2, rayon * 2), 0)
    ImageDraw.Draw(masque).ellipse((0, 0, rayon * 2 - 1, rayon * 2 - 1), fill=255)
    if visage is not None:
        fond.paste(visage, (centre_x - rayon, centre_y - rayon), masque)
    else:
        dessin.ellipse(
            (centre_x - rayon, centre_y - rayon,
             centre_x + rayon, centre_y + rayon),
            fill=palette["barre"] + (255,),
        )
        initiale = (pseudo or "M").strip()[:1].upper()
        if not initiale.isascii():
            initiale = "?"
        _dessiner_texte(
            dessin, (centre_x, centre_y), initiale, police(88),
            palette["texte_clair"] + (255,), anchor="mm",
        )


def generer_carte_profil(
    pseudo: str,
    serveur: str,
    xp: int,
    niveau: int,
    progression: int,
    progression_max: int,
    solde: int,
    rang: int,
    badge: str | None,
    avatar: bytes | None,
) -> io.BytesIO:
    palette = palette_niveau(niveau)
    largeur, hauteur = 1000, 360
    fond = _ajouter_halos(_fond_degrade(largeur, hauteur, palette), palette)
    dessin = ImageDraw.Draw(fond, "RGBA")
    dessin.rounded_rectangle(
        (20, 20, 980, 340), radius=32,
        fill=palette["panneau"] + (232,),
        outline=palette["accent"] + (150,), width=2,
    )
    dessin.rounded_rectangle(
        (21, 76, 32, 284), radius=5,
        fill=palette["accent"] + (255,),
    )
    _coller_avatar(fond, dessin, avatar, 165, 180, 98, palette, pseudo)
    dessin = ImageDraw.Draw(fond, "RGBA")

    zone_x = 298
    _dessiner_texte(
        dessin, (zone_x, 50), "CARTE DE NIVEAU", police(16),
        palette["accent_clair"] + (255,),
    )
    font_pseudo, texte_pseudo = _ajuster_texte(dessin, pseudo, 40, 420)
    _dessiner_texte(
        dessin, (zone_x, 74), texte_pseudo, font_pseudo,
        palette["texte_clair"] + (255,),
    )

    _pilule(
        dessin, 772, 46, 180, 36, palette["nom"],
        palette["accent"] + (255,), (16, 14, 22, 255), 16,
    )
    _pilule(
        dessin, 772, 90, 180, 32, f"RANG #{rang}",
        palette["barre"] + (255,), palette["texte_clair"] + (255,), 15,
    )

    nom_serveur = (serveur or "Serveur").strip()
    if len(nom_serveur) > 38:
        nom_serveur = nom_serveur[:37] + "…"
    _dessiner_texte(
        dessin, (zone_x, 130), nom_serveur, police(18, gras=False),
        palette["texte_doux"] + (255,),
    )

    _pilule(
        dessin, zone_x, 170, 190, 40, f"NIVEAU {niveau}",
        palette["accent"] + (255,), (255, 255, 255, 255), 19,
    )
    _dessiner_texte(
        dessin, (zone_x + 212, 190), f"{xp:,} XP".replace(",", " "),
        police(20), palette["texte_clair"] + (255,), anchor="lm",
    )

    barre_x, barre_y, barre_largeur, barre_hauteur = zone_x, 232, 648, 18
    ratio = progression / max(1, progression_max)
    _barre_progression(
        dessin, barre_x, barre_y, barre_largeur, barre_hauteur, ratio, palette,
    )
    _dessiner_texte(
        dessin, (zone_x, 262),
        f"{xp:,} XP  ·  {progression:,} / {progression_max:,} XP".replace(",", " "),
        police(15), palette["texte_doux"] + (255,),
    )
    _dessiner_texte(
        dessin, (zone_x, 296),
        f"Portefeuille  {solde:,} pièces".replace(",", " "),
        police(18), (255, 221, 143, 255),
    )
    if badge:
        _dessiner_texte(
            dessin, (952, 302),
            (f"◆ {badge}")[:28], police(15),
            palette["accent_clair"] + (255,), anchor="rm",
        )

    resultat = io.BytesIO()
    fond.convert("RGB").save(resultat, format="PNG", optimize=True)
    resultat.seek(0)
    return resultat


def generer_carte_niveau(
    pseudo: str,
    serveur: str,
    xp_total: int,
    objectif: int,
    avatar: bytes | None,
) -> io.BytesIO:
    xp_total = max(0, int(xp_total))
    objectif = max(1, int(objectif or 1))
    niveau, _, _ = progression_xp(xp_total)
    palette = palette_niveau(niveau)
    largeur, hauteur = 1000, 340
    fond = _ajouter_halos(_fond_degrade(largeur, hauteur, palette), palette)
    dessin = ImageDraw.Draw(fond, "RGBA")
    dessin.rounded_rectangle(
        (20, 20, 980, 320), radius=32,
        fill=palette["panneau"] + (232,),
        outline=palette["accent"] + (150,), width=2,
    )
    dessin.rounded_rectangle(
        (21, 74, 32, 266), radius=5,
        fill=palette["accent"] + (255,),
    )
    _coller_avatar(fond, dessin, avatar, 165, 170, 92, palette, pseudo)
    dessin = ImageDraw.Draw(fond, "RGBA")

    zone_x = 298
    _dessiner_texte(
        dessin, (zone_x, 48), "PALIER ATTEINT", police(17),
        palette["accent_clair"] + (255,),
    )
    font_pseudo, texte_pseudo = _ajuster_texte(dessin, pseudo, 40, 420)
    _dessiner_texte(
        dessin, (zone_x, 72), texte_pseudo, font_pseudo,
        palette["texte_clair"] + (255,),
    )
    _pilule(
        dessin, 772, 44, 180, 36, palette["nom"],
        palette["accent"] + (255,), (16, 14, 22, 255), 16,
    )
    _pilule(
        dessin, 772, 88, 180, 32, f"NIVEAU {niveau}",
        palette["barre"] + (255,), palette["texte_clair"] + (255,), 15,
    )

    nom_serveur = (serveur or "Serveur").strip()
    if len(nom_serveur) > 38:
        nom_serveur = nom_serveur[:37] + "…"
    _dessiner_texte(
        dessin, (zone_x, 130), nom_serveur, police(18, gras=False),
        palette["texte_doux"] + (255,),
    )
    _dessiner_texte(
        dessin, (zone_x, 164), f"{xp_total:,} XP".replace(",", " "),
        police(30), palette["texte_clair"] + (255,),
    )

    ratio = 1.0 if xp_total >= objectif else xp_total / max(1, objectif)
    _barre_progression(dessin, zone_x, 220, 648, 18, ratio, palette)
    if xp_total >= objectif:
        detail = "Dernier palier atteint."
    else:
        detail = f"Prochain objectif : {objectif:,} XP".replace(",", " ")
    _dessiner_texte(
        dessin, (zone_x, 254), detail, police(17),
        palette["texte_doux"] + (255,),
    )

    resultat = io.BytesIO()
    fond.convert("RGB").save(resultat, format="PNG", optimize=True)
    resultat.seek(0)
    return resultat


def progression_xp(xp_total: int) -> tuple[int, int, int]:
    xp = max(0, int(xp_total))
    niveau = (math.isqrt(1 + 8 * (xp // 100)) - 1) // 2
    seuil = 100 * niveau * (niveau + 1) // 2
    prochain = 100 * (niveau + 1) * (niveau + 2) // 2
    return niveau, xp - seuil, prochain - seuil
