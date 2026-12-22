## By j6hf - image_bienvenue.py
## Pas de betises avec mon bot

import io


try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except Exception:
    Image = ImageDraw = ImageFont = ImageOps = None


LARGEUR, HAUTEUR = 1200, 400
_cache_fond = {}

COULEURS_BANNIERE = {
    "gris": (47, 49, 54),
    "vert": (35, 64, 48),
    "rouge": (64, 35, 38),
    "argent": (52, 56, 62),
    "violet": (48, 38, 64),
    "orange": (64, 48, 32),
    "bleu": (32, 48, 68),
}


def disponible() -> bool:
    return Image is not None


def optimiser_image_personnalisee(contenu: bytes, limite: int = 1024 * 1024) -> bytes:
    if Image is None:
        raise RuntimeError("Pillow est nécessaire pour traiter les images personnalisées.")
    try:
        with Image.open(io.BytesIO(contenu)) as source:
            if source.format not in {"PNG", "JPEG", "WEBP", "GIF"}:
                raise ValueError("Format d’image non pris en charge.")
            if source.width * source.height > 25_000_000:
                raise ValueError("L’image dépasse la limite de dimensions autorisée.")
            image = ImageOps.exif_transpose(source)
            image.seek(0)
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            image.thumbnail((1600, 900), Image.Resampling.LANCZOS)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Le fichier envoyé n’est pas une image valide.") from exc

    for quality in (82, 72, 62, 52, 42):
        sortie = io.BytesIO()
        image.save(sortie, format="WEBP", quality=quality, method=6)
        if sortie.tell() <= limite:
            return sortie.getvalue()
    raise ValueError("L’image optimisée dépasse la limite de stockage autorisée.")


def police(taille: int, gras: bool = True):
    if ImageFont is None:
        return None
    noms = (
        ("arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "arial.ttf")
        if gras
        else ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")
    )
    for nom in noms:
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            continue
    return ImageFont.load_default()


def _largeur(draw, texte, font):
    boite = draw.textbbox((0, 0), texte, font=font)
    return boite[2] - boite[0]


def _ajuster(draw, texte, taille, largeur_max, gras=True):
    while taille > 28:
        font = police(taille, gras=gras)
        if _largeur(draw, texte, font) <= largeur_max:
            return font, texte
        taille -= 2
    font = police(taille, gras=gras)
    while texte and _largeur(draw, texte + "…", font) > largeur_max:
        texte = texte[:-1]
    return font, (texte + "…" if texte else "…")


def _rgb(couleur):
    if isinstance(couleur, tuple) and len(couleur) >= 3:
        return tuple(int(v) for v in couleur[:3])
    if isinstance(couleur, str):
        return COULEURS_BANNIERE.get(couleur, COULEURS_BANNIERE["gris"])
    return COULEURS_BANNIERE["gris"]


def rendu_banniere(
    avatar_bytes: bytes | None,
    pseudo: str,
    serveur: str,
    numero: int | None,
    moment: str = "arrivee",
    couleur=None,
    guild_id: int | None = None,
) -> io.BytesIO | None:
    if Image is None:
        return None

    moment = moment if moment in ("arrivee", "depart") else "arrivee"
    depart = moment == "depart"
    fond_rgb = _rgb(couleur)
    fond = Image.new("RGB", (LARGEUR, HAUTEUR), fond_rgb)
    draw = ImageDraw.Draw(fond)

    cx, cy, rayon = 200, HAUTEUR // 2, 118
    draw.ellipse(
        (cx - rayon - 4, cy - rayon - 4, cx + rayon + 4, cy + rayon + 4),
        fill=(255, 255, 255),
    )

    if avatar_bytes:
        try:
            visage = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            filtre = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
            visage = visage.resize((rayon * 2, rayon * 2), filtre)
            masque = Image.new("L", (rayon * 2, rayon * 2), 0)
            ImageDraw.Draw(masque).ellipse((0, 0, rayon * 2 - 1, rayon * 2 - 1), fill=255)
            fond.paste(visage, (cx - rayon, cy - rayon), masque)
        except Exception:
            avatar_bytes = None

    if not avatar_bytes:
        draw.ellipse(
            (cx - rayon, cy - rayon, cx + rayon, cy + rayon),
            fill=(90, 94, 102),
        )
        initiale = ((pseudo or "M").strip()[:1].upper() or "M")
        draw.text((cx, cy), initiale, font=police(96), fill=(255, 255, 255), anchor="mm")

    zone_x = 380
    largeur_texte = LARGEUR - zone_x - 60
    titre = "Au revoir" if depart else "Bienvenue"
    font_titre, titre = _ajuster(draw, titre, 92, largeur_texte, gras=True)
    draw.text((zone_x, 78), titre, font=font_titre, fill=(255, 255, 255))

    sous = "sur le serveur Discord"
    font_sous = police(36, gras=False)
    draw.text((zone_x, 180), sous, font=font_sous, fill=(255, 255, 255))

    nom_serveur = (serveur or "Serveur").strip()
    font_serveur, nom_serveur = _ajuster(draw, nom_serveur, 56, largeur_texte, gras=True)
    draw.text((zone_x, 240), nom_serveur, font=font_serveur, fill=(255, 255, 255))

    sortie = io.BytesIO()
    fond.save(sortie, "PNG", optimize=True)
    sortie.seek(0)
    return sortie


def rendu_banniere_ticket(
    titre: str = "Support",
    sous_titre: str = "Ouvre un ticket pour être aidé",
    couleur=None,
) -> io.BytesIO | None:
    if Image is None:
        return None
    fond_rgb = _rgb(couleur or "gris")
    fond = Image.new("RGB", (LARGEUR, HAUTEUR), fond_rgb)
    draw = ImageDraw.Draw(fond)
    titre = (titre or "Support").strip() or "Support"
    sous_titre = (sous_titre or "").strip()
    font_titre, titre = _ajuster(draw, titre, 72, LARGEUR - 120, gras=True)
    draw.text((60, 130), titre, font=font_titre, fill=(255, 255, 255))
    if sous_titre:
        font_sous, sous_titre = _ajuster(draw, sous_titre, 32, LARGEUR - 120, gras=False)
        draw.text((60, 230), sous_titre, font=font_sous, fill=(230, 232, 235))
    sortie = io.BytesIO()
    fond.save(sortie, "PNG", optimize=True)
    sortie.seek(0)
    return sortie
