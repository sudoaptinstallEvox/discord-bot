## By j6hf - ui.py
## Pas de betises avec mon bot

import json
from core.chemins import asset_path
from core.configuration_globale import EMBED_CONFIG
import re

import discord
from core.langue import traduire_texte


def _couleur_configuree(nom):
    return discord.Color(int(EMBED_CONFIG["colors"][nom][1:], 16))


VIOLET = _couleur_configuree("primary")
VIOLET_LUMINEUX = _couleur_configuree("bright")
LAVANDE = _couleur_configuree("lavender")
VIOLET_PROFOND = _couleur_configuree("deep")
FOND = _couleur_configuree("background")
BOUTON_FOND = _couleur_configuree("button_background")

MAGENTA = VIOLET_LUMINEUX

COULEUR = VIOLET

SUCCES = _couleur_configuree("success")
ERREUR = _couleur_configuree("error")
AVERTISSEMENT = _couleur_configuree("warning")
INFO = _couleur_configuree("info")

VIOLET_ANCIEN = 0x8B5CF6


def normaliser_couleur(couleur):
    try:
        val = couleur.value if hasattr(couleur, "value") else int(couleur)
    except Exception:
        return COULEUR
    if val == VIOLET_ANCIEN:
        return VIOLET
    return couleur

GRIS = discord.ButtonStyle.secondary
ACTIF = discord.ButtonStyle.primary
ROUGE = discord.ButtonStyle.danger
VERT = discord.ButtonStyle.success

COEUR = "◇"
COEUR_VIDE = "◈"
FLECHE = "▸"
FLECHE_GAUCHE = "◂"
FLECHE_DROITE = "▸"
FLECHE_HAUT = "▴"
FLECHE_BAS = "▾"
SEPARATEUR = "━━━━━━━━━━━━━━━━"
SIGNATURE = "◇ MonBot"

COCHE = "✅"
CROIX = "❌"
AVERTISSEMENT_EMOJI = "⚠️"
INFO_EMOJI = "ℹ️"
ETOILE = "⭐"
ETOILE_VIDE = "☆"
CADRE = "◇"
CADRE_VIDE = "◻"
CARRE_VIOLET = "◽"
CARRE_VIDE = "◻"
ROND_VIOLET = "⚪"
ROND_VIDE = "⭘"
LOSANGE_VIOLET = "◇"
LOSANGE_VIDE = "◻"
FLECHE_DROITE_VIOLETTE = "▸"
FLECHE_GAUCHE_VIOLETTE = "◂"
POINT_VIOLET = "●"
POINT_VIDE = "○"
BARRE_PLEINE = "█"
BARRE_VIDE = "░"

LOSANGE = "◇"
COEUR = "◇"
COEUR_VIDE = "◈"


def statut(actif: bool, nom: str = "") -> str:
    marque = COCHE if actif else CROIX
    etat = "Activé" if actif else "Désactivé"
    return f"{marque} {nom} : {etat}".strip() if nom else f"{marque} {etat}"


BANNIERE_URL = None


_BOT = None
_EMOJIS_APPLICATION: dict | None = None

_RE_NOM_EMOJI = re.compile(r"(?<!<):([a-zA-Z0-9_]{2,32}):(?!\d)")
_EMOJIS_PERSONNALISES = {
    "❤️": "heart",
    "❤": "heart",
    "💜": "heart",
    "🌐": "globe",
    "🌍": "globe",
    "🌎": "globe",
    "🌏": "globe",
    "👥": "users",
    "👤": "user",
    "🤖": "robot",
    "⌨️": "terminal",
    "⌨": "terminal",
    "✅": "badge_check",
    "✔️": "check",
    "✔": "check",
    "☑️": "check",
    "❌": "cross",
    "✖️": "cross",
    "✖": "cross",
    "⛔": "ban",
    "📊": "chart",
    "📈": "chart",
    "📉": "chart",
    "⏱️": "clock",
    "⏱": "clock",
    "🕐": "clock",
    "🕒": "clock",
    "🚀": "rocket",
    "📅": "calendar",
    "🗓️": "calendar",
    "🗓": "calendar",
    "🛫": "plane",
    "🛬": "log_in",
    "🎫": "ticket",
    "📝": "doc",
    "📄": "file_text",
    "📋": "file_text",
    "🗒️": "scroll_text",
    "🗒": "scroll_text",
    "💬": "scroll_text",
    "⚙️": "gear",
    "⚙": "gear",
    "🔒": "lock",
    "🔓": "unlock",
    "🛡️": "shield",
    "🛡": "shield",
    "🔗": "link",
    "🔔": "bell",
    "⚡": "bolt",
    "🏆": "trophy",
    "🚩": "flag",
    "📣": "megaphone",
    "📢": "megaphone",
    "✏️": "pencil",
    "✏": "pencil",
    "💾": "database",
    "🔑": "key",
    "🗑️": "trash",
    "🔄": "refresh",
    "👁️": "eye",
    "🐞": "bug",
    "🔨": "hammer",
    "🎁": "gift",
    "👑": "crown",
    "🪙": "coins",
    "🤍": "heart",
    "⭐": "star",
    "🌟": "star",
    "🥇": "medal_gold",
    "🥈": "medal_silver",
    "🥉": "medal_bronze",
    "🟢": "circle_green",
    "🟡": "circle_yellow",
    "⚫": "circle_black",
    "🌙": "moon",
    "🎭": "theater",
    "🔊": "speaker",
    "🔉": "speaker",
    "🎧": "headphones",
    "🎙️": "microphone",
    "🎙": "microphone",
    "🏠": "house",
    "🧷": "pin",
    "📁": "folder",
    "🆕": "new",
    "📥": "inbox",
    "📤": "outbox",
    "⏸️": "pause",
    "⏸": "pause",
    "▶️": "arrow_right",
    "▶": "arrow_right",
}


def definir_bot(bot) -> None:
    global _BOT
    _BOT = bot


_IDS_APPLICATION: set | None = None


_ALIASES_ICONES = {
    "cross": ("x", "x_"),
    "x": ("x_", "cross"),
    "users": ("user",),
    "book": ("scroll_text", "doc"),
    "megaphone": ("message", "bell"),
    "hash": ("message",),
    "terminal": ("scroll_text", "doc"),
    "key": ("lock",),
    "database": ("file_text", "doc"),
    "coins": ("crown", "star"),
    "rocket": ("bolt",),
    "arrow_right": ("arrow_left",),
    "wrench": ("hammer",),
    "message": ("scroll_text",),
    "plus": ("badge_check", "check"),
    "minus": ("x", "cross"),
    "mail": ("mail_plus",),
}


def definir_emojis_application(emojis) -> None:
    global _EMOJIS_APPLICATION, _IDS_APPLICATION
    liste = list(emojis)
    _EMOJIS_APPLICATION = {
        str(emoji.name): str(emoji)
        for emoji in liste
        if getattr(emoji, "name", None)
    }
    _IDS_APPLICATION = {
        str(emoji.id)
        for emoji in liste
        if getattr(emoji, "id", None)
    }
    _relier_pack()


def habiller(texte):
    if texte is None:
        return None
    texte = str(texte)
    if not texte:
        return texte
    def remplacer(match):
        emoji = icone(match.group(1))
        return str(emoji) if emoji is not None else match.group(0)

    texte = _RE_NOM_EMOJI.sub(remplacer, texte)
    for pictogramme, nom in sorted(
        _EMOJIS_PERSONNALISES.items(),
        key=lambda element: len(element[0]),
        reverse=True,
    ):
        emoji = icone(nom)
        if emoji is not None:
            texte = texte.replace(pictogramme, str(emoji))
    return texte


_FICHIER_EMOJIS = asset_path("emojie", "emojies.json")
_RE_EMOJI_DISCORD = re.compile(r"^<a?:[A-Za-z0-9_]{2,32}:\d{15,22}>$")


def _charger_emojis_personnalises():
    try:
        contenu = json.loads(_FICHIER_EMOJIS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    emojis = contenu.get("emojis", contenu) if isinstance(contenu, dict) else {}
    if not isinstance(emojis, dict):
        return {}
    return {
        str(nom).lower(): valeur.strip()
        for nom, valeur in emojis.items()
        if isinstance(nom, str)
        and isinstance(valeur, str)
        and _RE_EMOJI_DISCORD.fullmatch(valeur.strip())
    }


_EMOJIS_CONFIGURES = _charger_emojis_personnalises()


def recharger_emojis_personnalises():
    _EMOJIS_CONFIGURES.clear()
    _EMOJIS_CONFIGURES.update(_charger_emojis_personnalises())
    _relier_pack()


def emojifier_brut(texte):
    if texte is None:
        return None
    texte = str(texte)

    def resoudre(nom, secours):
        personnalise = _EMOJIS_CONFIGURES.get(nom.lower())
        if personnalise and _id_application_valide(personnalise):
            return personnalise
        icone_existante = icone(nom)
        return str(icone_existante) if icone_existante else secours

    texte = _RE_NOM_EMOJI.sub(
        lambda match: resoudre(match.group(1), match.group(0)), texte
    )
    for pictogramme, nom in sorted(
        _EMOJIS_PERSONNALISES.items(), key=lambda element: len(element[0]), reverse=True
    ):
        texte = texte.replace(pictogramme, resoudre(nom, pictogramme))
    return texte


_EMOJI = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "←-⇿"
    "⌀-⏿"
    "☀-➿"
    "⬀-⯿"
    "〰〽"
    "️‍"
    "]+"
)


def sans_emoji(texte):
    if not texte:
        return texte
    texte = _EMOJI.sub("", texte)
    return re.sub(r"\s{2,}", " ", texte).strip()


def harmoniser(texte):
    return habiller(texte)


_FICHIER_ICONES = asset_path("icons", "icons.json")


def _charger_icones():
    try:
        return json.loads(_FICHIER_ICONES.read_text(encoding="utf-8"))
    except Exception:
        return {}


ICONES = _charger_icones()


def recharger_icones():
    ICONES.clear()
    ICONES.update(_charger_icones())
    _relier_pack()


def icone(nom):
    if not nom:
        return None
    cle = nom.lower().replace("-", "_")
    candidats = [nom, cle]
    for alias in _ALIASES_ICONES.get(cle, ()):
        candidats.extend((alias, alias.replace("-", "_")))
    brut = None
    if _EMOJIS_APPLICATION is not None:
        for candidat in candidats:
            brut = _EMOJIS_APPLICATION.get(candidat)
            if brut:
                break
    if not brut:
        for candidat in candidats:
            brut = _EMOJIS_CONFIGURES.get(candidat.lower())
            if brut:
                break
    if not brut:
        for candidat in candidats:
            brut = ICONES.get(candidat) or ICONES.get(candidat.replace("-", "_"))
            if brut:
                break
    if not brut:
        return None
    if not _id_application_valide(brut):
        return None
    try:
        return discord.PartialEmoji.from_str(brut)
    except Exception:
        return None


def _id_application_valide(emoji_texte) -> bool:
    if _IDS_APPLICATION is None:
        return False
    identifiant = re.search(r":(\d+)>$", str(emoji_texte))
    return bool(identifiant) and identifiant.group(1) in _IDS_APPLICATION


def emoji_composant(valeur, guild=None):
    if not valeur:
        return None
    try:
        emoji = discord.PartialEmoji.from_str(str(valeur).strip())
    except Exception:
        return None
    if emoji.id:
        if _IDS_APPLICATION is not None and str(emoji.id) in _IDS_APPLICATION:
            return emoji
        if guild is not None:
            for item in getattr(guild, "emojis", ()) or ():
                if item.id == emoji.id and getattr(item, "available", True):
                    return emoji
        return None
    if not any(ord(caractere) > 0x2000 for caractere in (emoji.name or "")):
        return None
    return emoji


_PACK_RELIÉS = {
    "COCHE": "badge_check",
    "CROIX": "cross",
    "ETOILE": "star",
    "LOSANGE": "heart",
    "COEUR": "heart",
}

_PACK_SECOURS = {
    "COCHE": "✓",
    "CROIX": "✕",
    "ETOILE": "✦",
    "LOSANGE": "◆",
    "COEUR": "◆",
}


def _relier_pack():
    for var, nom in _PACK_RELIÉS.items():
        em = icone(nom)
        globals()[var] = str(em) if em is not None else _PACK_SECOURS[var]
    try:
        globals()["SIGNATURE"] = f"◇ MonBot"
    except Exception:
        pass


_relier_pack()


class BotEmbed(discord.Embed):
    def add_field(self, *, name, value, inline=True):
        return super().add_field(name=habiller(name), value=habiller(value), inline=inline)

    def set_field_at(self, index, *, name, value, inline=True):
        return super().set_field_at(
            index, name=habiller(name), value=habiller(value), inline=inline
        )

    def set_author(self, *, name=None, **kwargs):
        return super().set_author(name=habiller(name), **kwargs)

    def set_footer(self, *, text=None, **kwargs):
        return super().set_footer(text=habiller(text), **kwargs)


def embed(titre=None, description=None, *, sous_titre=None, banniere=False,
          signature=True, couleur=None, miniature=None, brut=False, **kwargs):
    couleur_legace = kwargs.pop("color", None)
    couleur_legace = kwargs.pop("colour", couleur_legace)
    if couleur is None and couleur_legace is not None:
        couleur = normaliser_couleur(couleur_legace)
    alias = kwargs.pop("title", None)
    if titre is None:
        titre = alias

    if not brut:
        titre = traduire_texte(titre)
        description = traduire_texte(description)
        sous_titre = traduire_texte(sous_titre)
    titre = emojifier_brut(titre) if brut else habiller(titre)
    if titre:
        titre = f"{COEUR}  {titre}"

    if sous_titre:
        description = f"-# {sous_titre}\n\n{description}" if description else f"-# {sous_titre}"
    if description:
        description = emojifier_brut(description) if brut else habiller(description)

    if couleur is None or not EMBED_CONFIG["bypass_explicit_color"]:
        couleur = _couleur_configuree("primary")

    e = BotEmbed(
        title=titre,
        description=description,
        color=couleur,
        **kwargs,
    )
    if signature and (EMBED_CONFIG["footer"]["text"] or EMBED_CONFIG["footer"]["icon_url"]):
        e.set_footer(
            text=(emojifier_brut(EMBED_CONFIG["footer"]["text"]) if brut else habiller(traduire_texte(EMBED_CONFIG["footer"]["text"]))) or None,
            icon_url=EMBED_CONFIG["footer"]["icon_url"],
        )
    if banniere and BANNIERE_URL:
        e.set_image(url=BANNIERE_URL)
    if miniature:
        try:
            e.set_thumbnail(url=miniature)
        except Exception:
            pass
    return e


def avatar_bot(interaction) -> str | None:
    try:
        user = interaction.client.user
        return user.display_avatar.url if user else None
    except Exception:
        return None


def vignette_bot(interaction, embed):
    try:
        if getattr(getattr(embed, "thumbnail", None), "url", None):
            return embed
        url = avatar_bot(interaction)
        if url:
            embed.set_thumbnail(url=url)
    except Exception:
        pass
    return embed


def champ(nom):
    texte = sans_emoji(traduire_texte(nom))
    if not texte:
        return f"{FLECHE_DROITE} {nom}"
    n = texte.lower()
    for motif, cle, _ in CHAMP_EMOJIS:
        if motif in n:
            icone_txt = icone(cle)
            if icone_txt:
                return f"{icone_txt} {texte}"
            break
    return f"{FLECHE_DROITE} {texte}"


CHAMP_EMOJIS = [
    ("serveur", "globe", "🌍"),
    ("membres cumulés", "users", "👥"),
    ("total des comptes", "users", "👥"),
    ("membre", "user", "👥"),
    ("participant", "user", "👥"),
    ("users", "users", "👥"),
    ("concern", "user", "👤"),
    ("cible", "user", "👤"),
    ("auteur", "user", "👤"),
    ("assign", "user", "👤"),
    ("ouvert", "ticket", "🎫"),
    ("géré par", "user", "👤"),
    ("gere par", "user", "👤"),
    ("organisateur", "user", "👤"),
    ("demand", "user", "👤"),
    ("pseudo", "user", "👤"),
    ("affichage", "star", "🏷️"),
    ("bot", "robot", "🤖"),
    ("commande", "terminal", "⌨️"),
    ("statut", "badge_check", "✅"),
    ("priorite", "bolt", "⚡"),
    ("priorité", "bolt", "⚡"),
    ("état", "check", "✅"),
    ("etat", "check", "✅"),
    ("durée", "clock", "⏱️"),
    ("duree", "clock", "⏱️"),
    ("en ligne depuis", "clock", "⏱️"),
    ("démar", "rocket", "🚀"),
    ("demar", "rocket", "🚀"),
    ("uptime", "clock", "⏱️"),
    ("attente", "clock", "⏱️"),
    ("date", "calendar", "📅"),
    ("cré", "calendar", "📅"),
    ("cre", "calendar", "📅"),
    ("raison", "doc", "📝"),
    ("note", "star", "⭐"),
    ("précision", "scroll_text", "🗒️"),
    ("precision", "scroll_text", "🗒️"),
    ("message", "scroll_text", "💬"),
    ("salon", "hash", "💬"),
    ("condition", "scroll_text", "🗒️"),
    ("protection", "shield", "🛡️"),
    ("niveau", "star", "⭐"),
    ("récompense", "gift", "🎁"),
    ("recompense", "gift", "🎁"),
    ("gagnant", "trophy", "🏆"),
    ("progression", "chart", "📊"),
    ("statistique", "chart", "📊"),
    ("stats", "chart", "📊"),
    ("protection", "shield", "🛡️"),
    ("menace", "bug", "🐞"),
    ("verrouillage", "lock", "🔒"),
    ("alerte", "mail_plus", "✉️"),
    ("rappel", "bell", "🔔"),
    ("signalement", "flag", "🚩"),
    ("annonce", "megaphone", "📣"),
    ("giveaway", "megaphone", "📣"),
    ("suggestion", "pencil", "✏️"),
    ("règlement", "book", "📖"),
    ("reglement", "book", "📖"),
    ("permission", "key", "🔑"),
    ("whitelist", "key", "🔑"),
    ("kick auto", "hammer", "🔨"),
    ("sanction", "hammer", "🔨"),
    ("blacklist", "hammer", "🔨"),
    ("invitation", "link", "🔗"),
    ("lien", "link", "🔗"),
    ("profil", "link", "🔗"),
    ("points positifs", "check", "✅"),
    ("points à", "scroll_text", "🗒️"),
    ("points a", "scroll_text", "🗒️"),
    ("ajout", "badge_check", "➕"),
    ("retir", "cross", "➖"),
    ("arriv", "log_in", "🛬"),
    ("départ", "plane", "🛫"),
    ("depart", "plane", "🛫"),
    ("avant", "log_in", "↩️"),
    ("après", None, "➡️"),
    ("apres", None, "➡️"),
    ("décision", "badge_check", "✔️"),
    ("decision", "badge_check", "✔️"),
    ("détail", "doc", "📋"),
    ("detail", "doc", "📋"),
    ("résumé", "doc", "📋"),
    ("resume", "doc", "📋"),
    ("avis", "star", "⭐"),
    ("ticket", "ticket", "🎫"),
    ("vocal", "mic", "🎙️"),
    ("sauvegarde", "database", "💾"),
    ("backup", "database", "💾"),
    ("contenu", "scroll_text", "🗣️"),
    ("configur", "gear", "⚙️"),
    ("id", "badge_check", "📌"),
]


def panneau(*enfants, accent=None):
    return discord.ui.Container(*enfants, accent_colour=accent or COULEUR)


def separateur(grand=True):
    espace = discord.SeparatorSpacing.large if grand else discord.SeparatorSpacing.small
    return discord.ui.Separator(visible=True, spacing=espace)


def ligne():
    return SEPARATEUR


def barre(valeur, maximum, taille=12):
    if maximum <= 0:
        pleins = 0
    else:
        pleins = max(0, min(taille, round(taille * valeur / maximum)))
    return BARRE_PLEINE * pleins + BARRE_VIDE * (taille - pleins)


def bouton(label=None, *, ico=None, destructif=False, actif=False, vert=False, **kwargs):
    kwargs.pop("style", None)
    kwargs.pop("emoji", None)
    if destructif:
        style = ROUGE
    elif vert:
        style = VERT
    elif actif:
        style = ACTIF
    else:
        style = GRIS
    texte = sans_emoji(traduire_texte(label)) if label else None
    emoji_obj = icone(ico)
    if not texte and emoji_obj is None and "custom_id" not in kwargs:
        texte = "•"
    return discord.ui.Button(
        label=texte,
        emoji=emoji_obj,
        style=style,
        **kwargs,
    )


def embed_succes(titre=None, description=None, **kwargs):
    kwargs.setdefault("couleur", SUCCES)
    return embed(titre, description, **kwargs)


def embed_erreur(titre=None, description=None, **kwargs):
    kwargs.setdefault("couleur", ERREUR)
    return embed(titre, description, **kwargs)


def embed_avertissement(titre=None, description=None, **kwargs):
    kwargs.setdefault("couleur", AVERTISSEMENT)
    return embed(titre, description, **kwargs)


def titre_categorie(icone_nom: str, titre: str) -> str:
    return f"### {icone(icone_nom) or FLECHE_DROITE} {sans_emoji(traduire_texte(titre))}"


def champ_statut(nom: str, actif: bool) -> tuple:
    return (champ(nom), statut(actif))

