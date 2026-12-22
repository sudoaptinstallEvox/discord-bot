## By j6hf - tickets.py
## Pas de betises avec mon bot

import asyncio
import datetime
import html
import io
import os
import re
import secrets
import unicodedata
import urllib.parse
import uuid
from pathlib import Path

import discord
from core import ui
from discord.ext import commands, tasks

from core.stockage import ticket_config, tickets_data, tickets_archives, sauvegarder_json, TICKET_CONFIG_FILE, TICKETS_FILE, TICKETS_ARCHIVES_FILE
from core.chemins import ROOT, asset_path
from core.tickets_persistants import (
    restaurer_tickets_ouverts,
    supprimer_instantane_ticket,
    synchroniser_tickets_ouverts,
)
from core.erreurs import message_erreur

def _est_serveur_support(guild_id) -> bool:
    try:
        from cogs.proprietaire_bot import SUPPORT_GUILD_ID
        return int(guild_id) == int(SUPPORT_GUILD_ID)
    except Exception:
        return False

TICKET_IMAGES_DIR = asset_path("tickets")


def _ticket_image_path(path):
    if not path:
        return None
    path = Path(path)
    return path if path.is_absolute() else ROOT / path

DELAI_INACTIVITE_DEFAUT_MIN = 24 * 60
DELAI_FERMETURE_AUTO = 24 * 3600
EMOJI_TICKET_SALON = "🎫"
_ALPHABET_CODE_TICKET = "abcdefghijklmnopqrstuvwxyz0123456789"


def generer_code_ticket(longueur: int = 4) -> str:
    return "".join(secrets.choice(_ALPHABET_CODE_TICKET) for _ in range(longueur))


async def repondre_sans_echec(interaction: discord.Interaction, texte: str) -> None:
    try:
        await interaction.followup.send(texte, ephemeral=True)
        return
    except discord.HTTPException:
        pass

    try:
        await interaction.channel.send(
            f"{interaction.user.mention} {texte}", delete_after=15)
    except discord.HTTPException:
        pass


_CLIENT = None


_APP_EMOJIS = {}


def _premier_grapheme(chaine: str) -> str:
    out : list[str] = []
    attente_zwj = False
    for ch in chaine:
        cp = ord(ch)
        if cp == 0x200D:
            if out:
                out.append(ch)
                attente_zwj = True
            continue
        if attente_zwj:
            out.append(ch)
            attente_zwj = False
            continue
        if not out:
            out.append(ch)
        else:
            break
    return "".join(out)


_PRESENTATION_DEFAUT = {0x2049, 0x274C, 0x2752, 0x2753, 0x2754, 0x2755,
                        0x2757}


def _normaliser_unicode_nom(nom: str) -> str:
    nom = _premier_grapheme((nom or "").strip())
    out = ""
    for ch in nom:
        if ch == "\uFE0F":
            prev = ord(out[-1]) if out else 0
            if (prev in _PRESENTATION_DEFAUT) or prev >= 0x1F000:
                continue
        out += ch
    for parasite in ("\u200E", "\u200F", "\u200B"):
        if out.endswith(parasite):
            out = out[:-1]
    return out


def _emoji_vivant(e):
    if e is None:
        return None
    if not getattr(e, "id", None):
        return e
    if _CLIENT is not None:
        actuel = _CLIENT.get_emoji(e.id)
        if actuel is not None:
            return actuel
    return _APP_EMOJIS.get(e.id)


_emojis_sur = True


def _icone_sur(nom: str):
    if not _emojis_sur:
        return None
    try:
        return _emoji_vivant(ui.icone(nom))
    except Exception:
        return None


async def _edit_sans_echec(interaction, fabrique_vue):
    global _emojis_sur
    try:
        await interaction.response.edit_message(content=None,
                                                view=fabrique_vue())
        return
    except discord.HTTPException as e:
        if "emoji" not in str(e).lower():
            raise
    _emojis_sur = False
    try:
        await interaction.response.edit_message(content=None,
                                                view=fabrique_vue())
        print("⚠️ Tickets : écran réaffiché sans émojis (émoji invalide)")
    finally:
        _emojis_sur = True


def _e(ico_nom: str, repli: str = "") -> str:
    try:
        e = _icone_sur(ico_nom)
        return str(e) if e else repli
    except Exception:
        return repli


def _txt_titre(titre: str, corps: str = "", sous_titre: str = "Tickets") -> str:
    t = ui.sans_emoji(titre)
    texte = f"# {ui.LOSANGE}  {t}".strip()
    if sous_titre:
        texte += f"\n-# {sous_titre}"
    if corps:
        texte += "\n\n" + ui.harmoniser(corps)
    return texte


def _rang(*items) -> discord.ui.ActionRow:
    ligne = discord.ui.ActionRow()
    for i in items:
        ligne.add_item(i)
    return ligne


class _PBouton(discord.ui.Button):
    def __init__(self, vue, nom: str, label: str,
                 ico: str | None = None,
                 style: discord.ButtonStyle | None = None,
                 custom_id: str | None = None):
        super().__init__(
            label=label,
            emoji=_icone_sur(ico),
            style=style or ui.GRIS,
            custom_id=custom_id)
        self._vue = vue
        self._nom = nom

    async def callback(self, interaction: discord.Interaction):
        await getattr(self._vue, self._nom)(interaction, self)


class _TicketSousVue(discord.ui.LayoutView):
    def __init__(self, setup_view, *, timeout=300, titre="", corps="",
                 premium_feature=False):
        super().__init__(timeout=timeout)
        self.setup_view = setup_view
        self.guild_id = setup_view.guild_id
        self.user_id = getattr(setup_view, "user_id", None)
        self.premium_feature = premium_feature
        if titre or corps:
            self.add_item(discord.ui.TextDisplay(
                _txt_titre(titre, corps)))

    @property
    def num(self) -> int:
        num = getattr(self.setup_view, "num", None)
        return num if num in (1, 2, 3) else 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        uid = getattr(self, "user_id", None)
        if (uid and interaction.user.id != uid) or interaction.guild_id != self.guild_id:
            try:
                await interaction.response.send_message(
                    "Ce panneau ne correspond pas à ton serveur ou à ton compte.",
                    ephemeral=True)
            except Exception:
                pass
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "tickets.gerer")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            try:
                await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            except Exception:
                pass
            return False
        if self.num != 1 or self.premium_feature:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier les options Premium.",
                    ephemeral=True)
                return False
        return True

TICKET_MENU_ACTIONS = [
    ("gerer", "Gérer le ticket", "gear"),
    ("ajouter_personne", "Ajouter un membre", "check"),
    ("retirer_personne", "Retirer un membre", "cross"),
    ("fermer", "Fermer le ticket", "lock"),
]

TICKET_STAFF_ACTIONS = [
    ("prendre_en_charge", "Prendre en charge", "badge_check"),
    ("liberer", "Libérer le ticket", "arrow_left"),
    ("transferer", "Transférer à un staff", "mail_plus"),
    ("priorite", "Redéfinir la priorité", "star"),
    ("stats", "Statistiques du staff", "chart"),
    ("demande_fermeture", "Demande de fermeture", "clock"),
]

PRIORITES = [
    ("basse", "Basse"),
    ("normale", "Normale"),
    ("haute", "Haute"),
    ("urgente", "Urgente"),
]

PRIO_ICONES = {
    "basse": "prio_basse",
    "normale": "prio_normale",
    "haute": "prio_haute",
    "urgente": "prio_urgente",
}

PRIO_PASTILLES = {
    "basse": "🟢",
    "normale": "🔵",
    "haute": "🟠",
    "urgente": "🔴",
}

PRIORITE_MODES = {
    "aucun": "Désactivée",
    "avant": "Avant ouverture",
    "apres": "Après ouverture",
}


def _options_priorite() -> list:
    opts = []
    for code, libelle in PRIORITES:
        ico = _icone_sur(PRIO_ICONES.get(code))
        if ico:
            opts.append(discord.SelectOption(label=libelle, value=code,
                                             emoji=ico))
        else:
            opts.append(discord.SelectOption(label=f"{PRIO_PASTILLES.get(code, '')} {libelle}",
                                             value=code))
    return opts


def _label_prio(code: str) -> str:
    libelle = _libelle_priorite(code)
    if ui.icone(PRIO_ICONES.get(code)):
        return libelle
    return f"{PRIO_PASTILLES.get(code, '')} {libelle}"

PERIODES_STATS = [(7, "7 derniers jours"), (30, "30 derniers jours"), (0, "Toute l'historique")]

MAX_ARCHIVES = 500

MAX_BADGES = 12
MAX_ROLES_BADGE = 10
ORDRE_PRIORITE = {"basse": 0, "normale": 1, "haute": 2, "urgente": 3}

COULEURS_PRESETS = [
    ("violet", "Argent Bot", "⚪", ui.VIOLET),
    ("magenta", "Magenta", "🟪", ui.VIOLET_LUMINEUX),
    ("profond", "Violet profond", "🟣", ui.VIOLET_PROFOND),
    ("bleu", "Bleu", "🔵", discord.Color(0x3B82F6)),
    ("cyan", "Cyan", "🔵", discord.Color(0x06B6D4)),
    ("vert", "Vert", "🟢", ui.SUCCES),
    ("citron", "Citron", "🟢", discord.Color(0x84CC16)),
    ("jaune", "Jaune", "🟡", discord.Color(0xEAB308)),
    ("orange", "Orange", "🟠", ui.AVERTISSEMENT),
    ("rouge", "Rouge", "🔴", ui.ERREUR),
    ("rose", "Rose", "🩷", discord.Color(0xEC4899)),
    ("gris", "Ardoise", "⚫", discord.Color(0x64748B)),
]


def _couleur_panneau(conf: dict) -> discord.Color:
    code = conf.get("couleur")
    if isinstance(code, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", code):
        return discord.Color(int(code[1:], 16))
    for nom, _lib, _pastille, coul in COULEURS_PRESETS:
        if nom == code:
            return coul
    return ui.VIOLET


def _label_couleur_panneau(conf: dict) -> str:
    code = conf.get("couleur")
    for nom, lib, pastille, _coul in COULEURS_PRESETS:
        if nom == code:
            return f"{pastille} {lib}"
    return "⚪ Argent Bot"


_RE_EMOJI_COMPLET = re.compile(r"^<a?:(\w+):(\d+)>$")


def analyser_emoji(texte, guild=None, bot=None) -> dict:
    texte = (texte or "").strip()
    if not texte:
        return {"ok": True, "valeur": None, "erreur": None, "apercu": None}

    m = _RE_EMOJI_COMPLET.match(texte)
    if m:
        eid = int(m.group(2))
        asset_emoji = ui.icone(m.group(1))
        if asset_emoji is not None and asset_emoji.id == eid:
            v = str(asset_emoji)
            return {"ok": True, "valeur": v, "erreur": None,
                    "apercu": v}
        emoji = None
        if bot is not None:
            try:
                emoji = bot.get_emoji(eid)
            except Exception:
                emoji = None
        if emoji is None:
            emoji = _APP_EMOJIS.get(eid)
        if emoji is None:
            return {
                "ok": False, "valeur": None, "apercu": None,
                "erreur": ("**Emoji introuvable** : MonBot ne connaît pas "
                           "cet ID. Assure-toi que le bot est sur le "
                           "serveur qui détient cet emoji, puis réessaie."),
            }
        v = f"<{'a' if emoji.animated else ''}:{emoji.name}:{emoji.id}>"
        return {"ok": True, "valeur": v, "erreur": None, "apercu": v}

    if texte.startswith(":") and texte.endswith(":") and len(texte) > 2:
        nom = texte[1:-1]
        asset_emoji = ui.icone(nom)
        if asset_emoji and asset_emoji.id:
            v = str(asset_emoji)
            return {"ok": True, "valeur": v, "erreur": None,
                    "apercu": v}
        cands = []
        if bot is not None:
            for g in (getattr(bot, "guilds", None) or []):
                try:
                    for e in g.emojis:
                        if e.name == nom:
                            cands.append(e)
                except Exception:
                    pass
            for e in _APP_EMOJIS.values():
                if e.name == nom:
                    cands.append(e)
        vus = set()
        cands = [c for c in cands if not (c.id in vus or vus.add(c.id))]
        if not cands:
            return {
                "ok": False, "valeur": None, "apercu": None,
                "erreur": ("**Emoji introuvable** : aucun emoji nommé "
                           f"`{texte}` auquel MonBot a accès. Vérifie le nom "
                           "collé depuis Discord, ou colle le format "
                           "complet `<:nom:ID>` (clic droit sur l'emoji)."),
            }
        if len(cands) > 1:
            def _str_emoji(e):
                try:
                    return (f"<{'a' if e.animated else ''}:"
                            f"{e.name}:{e.id}>")
                except Exception:
                    return "?"
            liste = " · ".join(f"`{_str_emoji(c)}`" for c in cands[:8])
            return {
                "ok": False, "valeur": None, "apercu": None,
                "erreur": ("**Plusieurs emojis** portent ce nom : " + liste +
                           "\nColle le **format complet** `<:nom:ID>` pour "
                           "choisir l'emoji exact."),
            }
        c = cands[0]
        v = f"<{'a' if c.animated else ''}:{c.name}:{c.id}>"
        return {"ok": True, "valeur": v, "erreur": None, "apercu": v}

    e = emoji_pour_option(texte)
    if e:
        return {"ok": True, "valeur": str(e), "erreur": None, "apercu": str(e)}

    return {
        "ok": False, "valeur": None, "apercu": None,
        "erreur": ("**Emoji invalide** : colle directement l'emoji copié "
                   "depuis Discord (`😀`, `<:nom:1234567890>`, "
                   "`<a:nom:1234567890>`) ou son nom `:nom:`."),
    }


def get_badges_conf(guild_id: int) -> dict:
    conf = ticket_config.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        ticket_config[str(guild_id)] = conf
    conf.setdefault("badges_roles", [])
    if not isinstance(conf["badges_roles"], list):
        conf["badges_roles"] = []
    conf.setdefault("badge_mode", "tous")
    if conf["badge_mode"] not in ("tous", "principal"):
        conf["badge_mode"] = "tous"
    return conf


def _badge_norm(b: dict) -> dict | None:
    if not isinstance(b, dict):
        return None
    roles = b.get("role_ids")
    if not isinstance(roles, list):
        roles = [b["role_id"]] if b.get("role_id") else []
    roles = [int(r) for r in roles if r]
    try:
        prio = max(0, int(b.get("priorite", 100)))
    except (TypeError, ValueError):
        prio = 100
    return {
        "id": b.get("id") or uuid.uuid4().hex[:8],
        "nom": (b.get("nom") or "Badge").strip()[:50] or "Badge",
        "emoji": b.get("emoji") or None,
        "role_ids": roles,
        "actif": bool(b.get("actif", True)),
        "priorite": prio,
    }


def _badges_tries(conf: dict) -> list:
    badges = []
    for i, b in enumerate(conf.get("badges_roles", [])):
        bn = _badge_norm(b)
        if bn:
            badges.append((bn, i))
    badges.sort(key=lambda t: (-t[0]["priorite"], t[1]))
    return [bn for bn, _i in badges]


def calculer_badges(guild, membre, conf=None) -> list:
    if guild is None:
        return []
    try:
        from cogs.premium import premium_actif
        if not premium_actif(guild.id):
            return []
    except Exception:
        return []
    try:
        conf = conf or get_badges_conf(guild.id)
        ids = {getattr(r, "id", None) for r in (getattr(membre, "roles", []) or [])}
        ids.discard(None)
        applicables = []
        for bn in _badges_tries(conf):
            if not bn["actif"]:
                continue
            if any(rid in ids for rid in bn["role_ids"]):
                applicables.append({"id": bn["id"], "nom": bn["nom"],
                                    "emoji": bn["emoji"]})
        mode = conf.get("badge_mode", "tous")
        if mode == "principal":
            applicables = applicables[:1]
        return applicables[:5]
    except Exception:
        return []


def texte_badges(badges: list) -> str:
    morceaux = []
    for b in (badges or []):
        if isinstance(b, dict) and (b.get("nom") or b.get("emoji")):
            morceaux.append(f"{b.get('emoji') or '✦'} {b.get('nom')}".strip())
    return " · ".join(morceaux)[:1000]


def emojis_badges_nom(badges: list) -> str:
    morceaux = []
    for b in (badges or []):
        if isinstance(b, dict):
            nom = unicodedata.normalize(
                "NFKD", str(b.get("nom") or "")).encode("ascii", "ignore").decode()
            nom = re.sub(r"[^a-zA-Z0-9]+", "-", nom).strip("-").lower()
            if nom:
                morceaux.append(nom[:12])
    return ("-" + "-".join(morceaux[:2]))[:28]


def inactivite_conf(guild_id: int, num: int = 1) -> dict:
    conf_sys = get_ticket_conf(guild_id, num)
    ia = conf_sys.get("inactivite")
    if not isinstance(ia, dict):
        ia = {}
        conf_sys["inactivite"] = ia
    ia.setdefault("actif", False)
    try:
        delai = int(ia.get("delai", DELAI_INACTIVITE_DEFAUT_MIN))
    except (TypeError, ValueError):
        delai = DELAI_INACTIVITE_DEFAUT_MIN
    ia["delai"] = delai if delai > 0 else DELAI_INACTIVITE_DEFAUT_MIN
    return ia

def get_ticket_conf(guild_id: int, num: int = 1) -> dict:

    conf = ticket_config.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        ticket_config[str(guild_id)] = conf

    if num in (2, 3):
        sous = conf.get("systemes")
        if not isinstance(sous, dict):
            sous = {}
            conf["systemes"] = sous
        sysd = sous.get(str(num))
        if not isinstance(sysd, dict):
            sysd = {}
            sous[str(num)] = sysd
        sysd.setdefault("titre", None)
        sysd.setdefault("description", None)
        sysd.setdefault("image_path", None)
        sysd.setdefault("image_url", None)
        sysd.setdefault("raisons", [])
        sysd.setdefault("priorite_mode", "aucun")
        sysd.setdefault("texte_ouverture", None)
        sysd.setdefault("texte_fermeture", None)
        sysd.setdefault("couleur", None)
        sysd.setdefault("image_dans_embed", False)
        sysd.setdefault("mode_affichage", "embed")
        sysd.setdefault("mode_choix", "menu")
        sysd.setdefault("actif", True)
        sysd.setdefault("auteur", None)
        sysd.setdefault("auteur_image", None)
        sysd.setdefault("miniature", None)
        sysd.setdefault("pied_de_page", None)
        return sysd

    conf.setdefault("titre", None)
    conf.setdefault("description", None)
    conf.setdefault("image_path", None)
    conf.setdefault("raisons", [])
    conf.setdefault("logs_salon_id", None)
    conf.setdefault("priorite_mode", "aucun")
    conf.setdefault("texte_ouverture", None)
    conf.setdefault("texte_fermeture", None)
    conf.setdefault("couleur", None)
    conf.setdefault("image_dans_embed", False)
    conf.setdefault("mode_affichage", "embed")
    conf.setdefault("mode_choix", "menu")
    conf.setdefault("moderator_role_ids", [])
    conf.setdefault("extra_role_ids", [])
    conf.setdefault("actif", True)
    conf.setdefault("approbation_requise", False)
    conf.setdefault("salon_demandes_id", None)
    conf.setdefault("motif_requis", False)

    return conf


def get_raison(guild_id: int, raison_id: str, num: int = 1):
    conf = get_ticket_conf(guild_id, num)
    raisons_normalisees(conf)
    for raison in conf["raisons"]:
        if raison["id"] == raison_id:
            return raison

    return None


def trouver_raison(guild_id: int, raison_id: str):
    for num in (1, 2, 3):
        raison = get_raison(guild_id, raison_id, num)
        if raison:
            return num, raison
    return None, None


def raisons_normalisees(conf: dict) -> list:
    raisons = conf.get("raisons")
    if not isinstance(raisons, list):
        raisons = []
        conf["raisons"] = raisons
    for r in raisons:
        if not isinstance(r, dict):
            continue
        r.setdefault("actif", True)
        r.setdefault("motif_requis", False)
        r.setdefault("role_ids", [r["role_id"]] if r.get("role_id") else [])
        if r.get("category_id") and not r.get("categorie_id"):
            r["categorie_id"] = r["category_id"]
        if r.get("categorie_id") and not r.get("category_id"):
            r["category_id"] = r["categorie_id"]
        r.setdefault("access_role_ids", [])


def roles_staff_de(guild, data: dict = None, raison: dict = None) -> list:
    ids = []
    try:
        if raison is not None:
            ids = list(raison.get("role_ids") or [])
            if raison.get("role_id") and raison["role_id"] not in ids:
                ids.append(raison["role_id"])
        elif data is not None:
            ids = list(data.get("role_ids") or [])
            if data.get("role_id") and data["role_id"] not in ids:
                ids.append(data["role_id"])
    except Exception:
        ids = []
    roles = []
    vus = set()
    for rid in ids:
        try:
            rid = int(rid)
        except (TypeError, ValueError):
            continue
        if rid in vus:
            continue
        vus.add(rid)
        role = guild.get_role(rid) if guild else None
        if role is not None:
            roles.append(role)
    return roles


def roles_generaux_ticket_de(guild, cle: str) -> list:
    if guild is None:
        return []
    root = ticket_config.get(str(guild.id), {})
    ids = root.get(cle, []) if isinstance(root, dict) else []
    if not isinstance(ids, list):
        return []
    roles = []
    seen = set()
    for role_id in ids:
        try:
            role_id = int(role_id)
        except (TypeError, ValueError):
            continue
        role = guild.get_role(role_id)
        if role is not None and role_id not in seen:
            roles.append(role)
            seen.add(role_id)
    return roles


def CUSTOM_ID_PANEL(num: int) -> str:
    if num == 2:
        return "ticket_panel_select_2"
    if num == 3:
        return "ticket_panel_select_3"
    return "ticket_panel_select"


def numero_du_custom_id(custom_id: str) -> int:
    if custom_id == "ticket_panel_select_2":
        return 2
    if custom_id == "ticket_panel_select_3":
        return 3
    return 1


def _est_nom_emoji_unicode(nom: str) -> bool:
    return any(ord(c) > 0x2000 for c in (nom or ""))


def emoji_pour_option(emoji_str):
    if not _emojis_sur:
        return None
    if not emoji_str:
        return None
    try:
        e = discord.PartialEmoji.from_str(emoji_str.strip())
    except Exception:
        return None
    if e.id:
        return _emoji_vivant(e)
    if not _est_nom_emoji_unicode(e.name):
        return None
    nom = _normaliser_unicode_nom(e.name)
    if not nom or not _est_nom_emoji_unicode(nom):
        return None
    return _emoji_vivant(discord.PartialEmoji(name=nom, animated=False))


def emoji_pour_raison(emoji_str):
    return emoji_pour_option(emoji_str) or discord.PartialEmoji(name="🎫")


def parse_emoji(emoji_str):

    if not emoji_str:
        return None

    try:
        return discord.PartialEmoji.from_str(emoji_str.strip())
    except Exception:
        return None


def sauvegarder_tickets():
    for ticket in tickets_data.values():
        if not isinstance(ticket, dict):
            continue
        session_id = ticket.get("session_id")
        if not isinstance(session_id, str) or re.fullmatch(r"[a-f0-9]{32}", session_id) is None:
            ticket["session_id"] = uuid.uuid4().hex
    sauvegarder_json(TICKETS_FILE, tickets_data)
    synchroniser_tickets_ouverts(tickets_data)


def sauvegarder_ticket_config():
    from core.fichiers_serveur import write_dataset

    write_dataset(TICKET_CONFIG_FILE, ticket_config)


async def log_ticket_event(guild: discord.Guild, embed: discord.Embed, file: discord.File = None):

    logs_id = get_ticket_conf(guild.id).get("logs_salon_id")

    if not logs_id:
        return

    salon = guild.get_channel(logs_id)

    if salon is None:
        return

    try:
        if file:
            await salon.send(embed=embed, file=file)
        else:
            await salon.send(embed=embed)
    except Exception as e:
        print(f"⚠️ Impossible d'envoyer le log de ticket : {e}")


_TRANSCRIPT_EMOJI = re.compile(r"<(a?):([A-Za-z0-9_]+):(\d+)>")
_TRANSCRIPT_IMAGE_HOSTS = {
    "cdn.discordapp.com",
    "cdn.discordapp.net",
    "media.discordapp.net",
}


def _transcript_url(url):
    valeur = str(url or "").strip()
    try:
        parse = urllib.parse.urlsplit(valeur)
    except ValueError:
        return None
    if parse.scheme.casefold() not in ("http", "https") or not parse.hostname:
        return None
    return html.escape(valeur, quote=True)


def _transcript_image_url(url):
    valeur = str(url or "").strip()
    try:
        parse = urllib.parse.urlsplit(valeur)
    except ValueError:
        return None
    hote = (parse.hostname or "").casefold()
    if (parse.scheme.casefold() != "https"
            or not (hote in _TRANSCRIPT_IMAGE_HOSTS
                    or hote.endswith(".discordapp.net"))):
        return None
    return html.escape(valeur, quote=True)


def _transcript_text(value):
    texte = str(value or "")
    reserves = {}

    def reserver(match, bloc):
        jeton = f"BLOCTRANSCRIPT{uuid.uuid4().hex}END"
        code = html.escape(match.group(1), quote=True)
        if bloc:
            reserves[jeton] = f"<pre><code>{code}</code></pre>"
        else:
            reserves[jeton] = f'<code class="inline-code">{code}</code>'
        return jeton

    texte = re.sub(
        r"```(?:[A-Za-z0-9_+-]*\n)?(.*?)```",
        lambda match: reserver(match, True), texte, flags=re.DOTALL)
    texte = re.sub(
        r"`([^`\n]+)`",
        lambda match: reserver(match, False), texte)

    def formater(texte_brut):
        rendu = html.escape(texte_brut, quote=True)
        rendu = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>",
                       rendu, flags=re.DOTALL)
        rendu = re.sub(r"~~(.+?)~~", r"<del>\1</del>",
                       rendu, flags=re.DOTALL)
        rendu = re.sub(r"__(.+?)__", r"<u>\1</u>",
                       rendu, flags=re.DOTALL)
        rendu = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)",
                       r"<em>\1</em>", rendu)
        rendu = re.sub(r"(?<!_)_([^_\n]+)_(?!_)",
                       r"<em>\1</em>", rendu)
        rendu = re.sub(r"\|\|(.+?)\|\|",
                       r'<span class="spoiler">\1</span>',
                       rendu, flags=re.DOTALL)
        return rendu.replace("\n", "<br>")

    parties = []
    debut = 0
    for match in _TRANSCRIPT_EMOJI.finditer(texte):
        parties.append(formater(texte[debut:match.start()]))
        extension = "gif" if match.group(1) else "png"
        nom = html.escape(match.group(2), quote=True)
        identifiant = match.group(3)
        parties.append(
            f'<img class="emoji" src="https://cdn.discordapp.com/emojis/'
            f'{identifiant}.{extension}?size=48" alt=":{nom}:" loading="lazy">')
        debut = match.end()
    parties.append(formater(texte[debut:]))
    rendu = "".join(parties)
    for jeton, code in reserves.items():
        rendu = rendu.replace(jeton, code)
    return rendu


def _transcript_image(url, alt, classe="embed-image"):
    source = _transcript_image_url(url)
    if source is None:
        return ""
    description = html.escape(str(alt or ""), quote=True)
    return (
        f'<a class="media-link" href="{source}" target="_blank" '
        f'rel="noopener noreferrer"><img class="{classe}" src="{source}" '
        f'alt="{description}" loading="lazy"></a>'
    )


def _transcript_embed(embed):
    try:
        data = embed.to_dict()
    except (AttributeError, TypeError, ValueError):
        return ""

    try:
        couleur = f"#{int(data.get('color', 0xB7BEC8)) & 0xFFFFFF:06x}"
    except (TypeError, ValueError):
        couleur = "#b7bec8"

    parties = []
    auteur = data.get("author") or {}
    if auteur.get("name"):
        icone = _transcript_image(
            auteur.get("icon_url"), auteur.get("name"), "embed-author-icon")
        lien = _transcript_url(auteur.get("url"))
        nom = _transcript_text(auteur["name"])
        if lien:
            nom = f'<a href="{lien}" target="_blank" rel="noopener noreferrer">{nom}</a>'
        parties.append(f'<div class="embed-author">{icone}{nom}</div>')

    if data.get("title"):
        titre = _transcript_text(data["title"])
        lien = _transcript_url(data.get("url"))
        if lien:
            titre = f'<a href="{lien}" target="_blank" rel="noopener noreferrer">{titre}</a>'
        parties.append(f'<div class="embed-title">{titre}</div>')

    if data.get("description"):
        parties.append(
            f'<div class="embed-description">'
            f'{_transcript_text(data["description"])}</div>')

    champs = []
    for champ in data.get("fields") or []:
        nom = _transcript_text(champ.get("name") or " ")
        valeur = _transcript_text(champ.get("value") or " ")
        inline = " inline" if champ.get("inline") else ""
        champs.append(
            f'<div class="embed-field{inline}"><strong>{nom}</strong>'
            f'<div>{valeur}</div></div>')
    if champs:
        parties.append(f'<div class="embed-fields">{"".join(champs)}</div>')

    miniature = data.get("thumbnail") or {}
    image = data.get("image") or {}
    medias = []
    if miniature.get("url"):
        medias.append(_transcript_image(
            miniature["url"], "Miniature de l’embed", "embed-thumbnail"))
    if image.get("url"):
        medias.append(_transcript_image(image["url"], "Image de l’embed"))
    medias = [media for media in medias if media]
    if medias:
        parties.append("".join(medias))
    else:
        for media in (image.get("url"), miniature.get("url")):
            lien = _transcript_url(media)
            if lien:
                parties.append(
                    f'<a class="external-media" href="{lien}" target="_blank" '
                    'rel="noopener noreferrer">Ouvrir le média externe</a>')

    pied = data.get("footer") or {}
    pied_texte = _transcript_text(pied.get("text") or "")
    if data.get("timestamp"):
        pied_texte = (f"{pied_texte} · " if pied_texte else "") + _transcript_text(
            data["timestamp"])
    if pied_texte:
        icone = _transcript_image(
            pied.get("icon_url"), pied.get("text"), "embed-footer-icon")
        parties.append(f'<div class="embed-footer">{icone}{pied_texte}</div>')

    return (
        f'<article class="embed-card" style="--embed-color:{couleur}">'
        f'{"".join(parties)}</article>'
    )


def _transcript_attachment(attachment):
    nom_brut = str(getattr(attachment, "filename", "Fichier"))
    nom = html.escape(nom_brut, quote=True)
    url = _transcript_url(getattr(attachment, "url", None))
    type_mime = str(getattr(attachment, "content_type", "") or "")
    est_image = (type_mime.startswith("image/")
                 or os.path.splitext(nom_brut)[1].casefold()
                 in {".png", ".jpg", ".jpeg", ".gif", ".webp"})
    image = ""
    if est_image and url:
        image = _transcript_image(
            getattr(attachment, "url", None), nom_brut, "attachment-image")
    taille = max(0, int(getattr(attachment, "size", 0) or 0))
    taille_texte = (f"{taille / 1024:.1f} Ko" if taille < 1024 * 1024
                    else f"{taille / (1024 * 1024):.1f} Mo")
    if url:
        nom_html = (
            f'<a href="{url}" target="_blank" rel="noopener noreferrer">'
            f'{nom}</a>')
    else:
        nom_html = nom
    return (
        f'<div class="attachment">{image}<div class="attachment-info">'
        f'<span class="attachment-icon">↧</span><div>{nom_html}'
        f'<small>{taille_texte}</small></div></div></div>'
    )


def _transcript_message(message):
    auteur = message.author
    nom = (getattr(auteur, "display_name", None)
           or getattr(auteur, "name", None) or str(auteur))
    avatar = _transcript_image_url(
        getattr(getattr(auteur, "display_avatar", None), "url", None))
    if avatar:
        avatar_html = f'<img class="avatar" src="{avatar}" alt="" loading="lazy">'
    else:
        initiale = html.escape((nom[:1] or "?").upper(), quote=True)
        avatar_html = f'<span class="avatar avatar-fallback">{initiale}</span>'

    date = getattr(message, "created_at", None)
    if date is not None:
        try:
            date_label = date.strftime("%d/%m/%Y %H:%M:%S UTC")
            date_iso = html.escape(date.isoformat(), quote=True)
        except (AttributeError, ValueError):
            date_label = "Heure inconnue"
            date_iso = ""
    else:
        date_label = "Heure inconnue"
        date_iso = ""
    horaire = (f'<time datetime="{date_iso}">{html.escape(date_label)}</time>'
               if date_iso else html.escape(date_label))

    badge = ('<span class="bot-badge">BOT</span>'
             if getattr(auteur, "bot", False) else "")
    contenu = (getattr(message, "clean_content", None)
               or getattr(message, "content", None) or "")
    embeds = [_transcript_embed(embed)
              for embed in (getattr(message, "embeds", None) or [])]
    embeds = [embed for embed in embeds if embed]
    pieces = [_transcript_attachment(attachment)
              for attachment in (getattr(message, "attachments", None) or [])]

    reference = getattr(message, "reference", None)
    reponse = getattr(reference, "resolved", None) if reference else None
    citation = ""
    if reponse is not None:
        auteur_reponse = getattr(reponse, "author", None)
        nom_reponse = (getattr(auteur_reponse, "display_name", None)
                       or getattr(auteur_reponse, "name", None)
                       or "Message supprimé")
        contenu_reponse = (getattr(reponse, "clean_content", None)
                           or getattr(reponse, "content", None) or "")
        citation = (
            f'<div class="reply-preview">↪ Réponse à '
            f'<strong>{_transcript_text(nom_reponse)}</strong>: '
            f'{_transcript_text(contenu_reponse[:240])}</div>')

    reactions = []
    for reaction in (getattr(message, "reactions", None) or []):
        emoji = _transcript_text(str(getattr(reaction, "emoji", "")))
        nombre = max(0, int(getattr(reaction, "count", 0) or 0))
        reactions.append(
            f'<span class="reaction">{emoji} <b>{nombre}</b></span>')
    reactions_html = (f'<div class="reactions">{"".join(reactions)}</div>'
                      if reactions else "")

    contenu_html = _transcript_text(contenu)
    si_vide = (not contenu and not embeds and not pieces)
    corps = (f'<div class="message-content">{contenu_html}</div>'
             if contenu else (
                 '<div class="message-content muted">(sans texte)</div>'
                 if si_vide else ""))
    jump = _transcript_url(getattr(message, "jump_url", None))
    lien_message = (
        f'<a class="message-link" href="{jump}" target="_blank" '
        'rel="noopener noreferrer">Ouvrir dans Discord</a>'
        if jump else "")
    modifie = getattr(message, "edited_at", None)
    badge_modifie = ("<span class=\"edited\">(modifié)</span>"
                     if modifie else "")

    return (
        '<article class="message">'
        f'<div class="avatar-wrap">{avatar_html}</div>'
        '<div class="message-body">'
        f'{citation}<div class="message-header">'
        f'<span class="author">{_transcript_text(nom)}</span>{badge}{badge_modifie}'
        f'<span class="timestamp">{horaire}</span>{lien_message}</div>'
        f'{corps}{"".join(pieces)}{"".join(embeds)}{reactions_html}'
        '</div></article>'
    )


async def build_transcript_bytes(channel: discord.TextChannel) -> bytes:
    messages = []
    async for message in channel.history(limit=1000, oldest_first=True):
        messages.append(_transcript_message(message))

    nom_salon = str(getattr(channel, "name", "ticket"))
    nom_serveur = str(getattr(getattr(channel, "guild", None), "name", "Serveur"))
    exported = discord.utils.utcnow().strftime("%d/%m/%Y %H:%M UTC")
    salon_html = _transcript_text(f"#{nom_salon}")
    serveur_html = _transcript_text(nom_serveur)
    if not messages:
        messages_html = '<div class="empty">Aucun message dans ce ticket.</div>'
    else:
        messages_html = "".join(messages)

    document = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https://cdn.discordapp.com https://*.discordapp.net; style-src 'unsafe-inline'; base-uri 'none';">
<title>Transcript {salon_html}</title>
<style>
:root{{color-scheme:dark;--bg:#191b20;--panel:#23262d;--raised:#1c1f25;--text:#e5e8ed;--muted:#9aa2ad;--accent:#b7bec8;--line:#3f444e}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
a{{color:#00a8fc;text-decoration:none}}a:hover{{text-decoration:underline}}
.topbar{{height:56px;background:var(--panel);border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 max(22px,calc((100vw - 1060px)/2));position:sticky;top:0;z-index:2}}
.brand{{font-weight:750;letter-spacing:.02em}}.brand-mark{{color:#d8dee8}}.export-tag{{color:var(--muted);font-size:12px}}
main{{max-width:1060px;margin:34px auto;padding:0 22px}}
.summary{{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;padding:26px 28px;background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px;margin-bottom:26px}}
.eyebrow,.section-label{{color:var(--muted);font-size:11px;font-weight:750;letter-spacing:.12em;text-transform:uppercase}}
h1{{font-size:26px;line-height:1.2;margin:7px 0}}.server{{color:var(--muted);margin:0}}
.stats{{display:flex;gap:20px;flex-wrap:wrap}}.stat{{min-width:76px}}.stat span{{display:block;color:var(--muted);font-size:11px;text-transform:uppercase}}.stat strong{{font-size:18px}}
.section-label{{margin:0 0 12px 4px}}.messages{{display:grid;gap:2px}}
.message{{display:grid;grid-template-columns:42px minmax(0,1fr);gap:14px;padding:12px 18px;border-radius:6px}}.message:hover{{background:#2e3035}}
.avatar-wrap{{padding-top:2px}}.avatar{{width:40px;height:40px;border-radius:50%;object-fit:cover;background:#4f545c;display:grid;place-items:center}}.avatar-fallback{{font-weight:700;color:white}}
.message-body{{min-width:0}}.message-header{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-height:23px;margin-bottom:3px}}.author{{font-weight:650;color:#f2f3f5}}.bot-badge{{font-size:9px;line-height:15px;padding:0 5px;border-radius:3px;background:#7d8693;color:#fff;font-weight:750}}.timestamp,.edited{{font-size:11px;color:var(--muted)}}.message-link{{font-size:11px;margin-left:auto}}
.message-content{{white-space:normal;overflow-wrap:anywhere}}.message-content.muted{{color:var(--muted);font-style:italic}}.emoji{{width:1.35em;height:1.35em;vertical-align:-.3em;object-fit:contain}}
.message-content code,.embed-card code{{font: .9em ui-monospace,SFMono-Regular,Consolas,monospace;background:#1e1f22;border-radius:3px;padding:2px 4px}}.message-content pre,.embed-card pre{{margin:8px 0;padding:9px 11px;background:#1e1f22;border-radius:5px;overflow:auto;white-space:pre-wrap}}.message-content pre code,.embed-card pre code{{padding:0;background:transparent}}.spoiler{{background:#202225;color:transparent;border-radius:3px;padding:0 3px}}.spoiler:hover{{color:inherit}}
.embed-card{{max-width:620px;margin-top:8px;padding:12px 14px;background:var(--panel);border-left:4px solid var(--embed-color);border-radius:4px;overflow:hidden}}.embed-author{{display:flex;align-items:center;gap:7px;font-size:12px;font-weight:650;margin-bottom:8px}}.embed-author-icon,.embed-footer-icon{{width:18px;height:18px;object-fit:cover;border-radius:50%}}.embed-title{{font-weight:700;margin-bottom:5px}}.embed-description{{font-size:14px;overflow-wrap:anywhere}}.embed-fields{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:10px}}.embed-field{{min-width:0;overflow-wrap:anywhere}}.embed-field.inline{{grid-column:span 1}}.embed-field:not(.inline){{grid-column:1/-1}}.embed-field strong{{display:block;margin-bottom:3px}}.embed-thumbnail{{float:right;width:min(80px,25%);max-height:120px;object-fit:cover;border-radius:4px;margin:0 0 8px 12px}}.embed-image{{display:block;width:auto;max-width:100%;max-height:420px;object-fit:contain;border-radius:4px;margin-top:10px}}.embed-footer{{display:flex;align-items:center;gap:6px;margin-top:10px;color:var(--muted);font-size:11px}}.external-media{{display:inline-block;margin-top:8px;font-size:12px}}
.attachment{{max-width:540px;margin-top:8px;padding:10px;background:var(--panel);border:1px solid var(--line);border-radius:6px}}.attachment-image{{display:block;max-width:100%;max-height:360px;object-fit:contain;border-radius:4px;margin-bottom:8px}}.attachment-info{{display:flex;align-items:center;gap:10px;overflow-wrap:anywhere}}.attachment-icon{{width:32px;height:32px;display:grid;place-items:center;background:var(--raised);border-radius:5px;font-size:20px}}.attachment-info small{{display:block;color:var(--muted);font-size:11px}}.reply-preview{{color:var(--muted);font-size:12px;border-left:2px solid #4e5058;padding-left:9px;margin-bottom:5px;overflow-wrap:anywhere}}.reactions{{display:flex;gap:5px;flex-wrap:wrap;margin-top:7px}}.reaction{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:1px 8px;font-size:12px}}
.empty{{padding:30px;text-align:center;background:var(--panel);border-radius:8px;color:var(--muted)}}footer{{max-width:1060px;margin:30px auto;padding:16px 22px;border-top:1px solid var(--line);color:var(--muted);font-size:11px}}
@media(max-width:680px){{main{{margin-top:16px;padding:0 10px}}.summary{{display:block;padding:18px}}.stats{{margin-top:18px}}.message{{padding:10px 6px;grid-template-columns:34px minmax(0,1fr);gap:10px}}.avatar{{width:34px;height:34px}}.embed-fields{{grid-template-columns:1fr}}.embed-field.inline{{grid-column:1/-1}}.message-link{{margin-left:0}}}}
</style>
</head>
<body>
<header class="topbar"><div class="brand"><span class="brand-mark">MONBOT</span> · Transcript</div><div class="export-tag">Exporté le {html.escape(exported, quote=True)}</div></header>
<main>
<section class="summary"><div><div class="eyebrow">Historique du ticket</div><h1>{salon_html}</h1><p class="server">{serveur_html}</p></div><div class="stats"><div class="stat"><span>Messages</span><strong>{len(messages)}</strong></div><div class="stat"><span>Salon</span><strong>#{html.escape(str(getattr(channel, 'id', '—')), quote=True)}</strong></div></div></section>
<div class="section-label">Conversation</div>
<section class="messages">{messages_html}</section>
</main>
<footer>Transcript HTML généré par MonBot</footer>
</body>
</html>"""

    return document.encode("utf-8")


def _fichier_transcript(donnees: bytes, channel) -> discord.File:
    nom_salon = str(getattr(channel, "name", "ticket"))
    nom_fichier = re.sub(r"[^a-zA-Z0-9_-]+", "-", nom_salon).strip("-") or "ticket"
    return discord.File(fp=io.BytesIO(donnees), filename=f"transcript-{nom_fichier}.html")


async def build_transcript(channel: discord.TextChannel) -> discord.File:
    return _fichier_transcript(await build_transcript_bytes(channel), channel)


async def _ticket_a_discussion(channel, data: dict | None) -> bool:
    message_id = (data or {}).get("message_id")
    async for message in channel.history(limit=1000, oldest_first=True):
        if message.author.bot:
            continue
        if message_id and message.id == message_id:
            continue
        return True
    return False


def _membres_du_ticket(channel) -> list:
    membres = []
    vus = set()
    for cible, droits in channel.overwrites.items():
        if not isinstance(cible, discord.Member) or cible.bot:
            continue
        if not getattr(droits, "view_channel", False):
            continue
        if cible.id in vus:
            continue
        vus.add(cible.id)
        membres.append(cible)
    return membres


class TicketTitreDescriptionModal(discord.ui.Modal, title="Titre et description du panel"):

    def __init__(self, setup_view):

        super().__init__()
        self.setup_view = setup_view

        conf = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1))

        self.titre_input = discord.ui.TextInput(
            label="Titre", default=conf["titre"] or "", max_length=256
        )
        self.description_input = discord.ui.TextInput(
            label="Description",
            style=discord.TextStyle.paragraph,
            default=conf["description"] or "",
            max_length=4000
        )

        self.add_item(self.titre_input)
        self.add_item(self.description_input)

    async def on_submit(self, interaction: discord.Interaction):

        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        conf["titre"] = self.titre_input.value
        conf["description"] = self.description_input.value
        sauvegarder_ticket_config()

        await interaction.response.edit_message(
            view=self.setup_view.rafraichir()
        )


class TicketRaisonModal(discord.ui.Modal, title="Raison du ticket"):

    def __init__(self, setup_view, raison_id=None):

        super().__init__()
        self.setup_view = setup_view
        self.raison_id = raison_id

        existant = get_raison(setup_view.guild_id, raison_id, getattr(setup_view, "num", 1)) if raison_id else None

        self.nom_input = discord.ui.TextInput(
            label="Nom de la raison",
            default=(existant["nom"] if existant else ""),
            max_length=100
        )
        self.description_input = discord.ui.TextInput(
            label="Description",
            style=discord.TextStyle.paragraph,
            default=(existant["description"] if existant else ""),
            max_length=500,
            required=False
        )
        self.emoji_input = discord.ui.TextInput(
            label="Emoji : colle-le directement",
            placeholder="😀  ·  <:nom:123456789012345678>  ·  <a:nom:...>  ·  :nom:",
            default=(existant["emoji"] if existant and existant.get("emoji") else ""),
            max_length=100,
            required=False
        )

        self.add_item(self.nom_input)
        self.add_item(self.description_input)
        self.add_item(self.emoji_input)

    async def on_submit(self, interaction: discord.Interaction):

        analyse = analyser_emoji(self.emoji_input.value, interaction.guild, interaction.client)
        emoji_final = analyse["valeur"]

        apercu = (f"# {emoji_final} {self.nom_input.value}"
                  if emoji_final else f"# {self.nom_input.value}")

        corps = (
            f"{apercu}\n\n"
            "Sélection le(s) **rôle(s) staff** qui pourront voir et "
            "prendre en charge cette raison, ainsi que la "
            "**catégorie** dans laquelle les tickets de cette raison "
            "seront créés, puis clique sur Valider."
        )
        if self.emoji_input.value.strip() and not analyse["ok"]:
            corps += "\n\n⚠️ " + analyse["erreur"]

        view = TicketRaisonFinalizeView(
            setup_view=self.setup_view,
            raison_id=self.raison_id,
            nom=self.nom_input.value,
            description=self.description_input.value,
            emoji=emoji_final,
            guild=interaction.guild,
            corps=corps,
        )

        await interaction.response.edit_message(view=view)


class TicketRaisonRoleSelect(discord.ui.RoleSelect):

    def __init__(self, roles_existants=None):
        kwargs = dict(
            placeholder="Rôle(s) staff de cette raison (plusieurs possibles)",
            min_values=1,
            max_values=MAX_ROLES_BADGE,
            row=0
        )
        try:
            if roles_existants and all(r is not None for r in roles_existants):
                kwargs["default_values"] = list(roles_existants)
        except Exception:
            pass
        super().__init__(**kwargs)

    async def callback(self, interaction: discord.Interaction):
        self.view.roles_choisis = list(self.values)
        await interaction.response.defer()


class TicketRaisonCategorieSelect(discord.ui.ChannelSelect):

    def __init__(self, categorie_existante=None):
        kwargs = dict(
            placeholder="Catégorie de stockage des tickets",
            channel_types=[discord.ChannelType.category],
            min_values=1,
            max_values=1,
            row=1
        )
        try:
            if categorie_existante is not None:
                kwargs["default_values"] = [categorie_existante]
        except Exception:
            pass
        super().__init__(**kwargs)

    async def callback(self, interaction: discord.Interaction):
        self.view.categorie = self.values[0]
        await interaction.response.defer()


class _VerrouSetup:
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        uid = getattr(getattr(self, "setup_view", None), "user_id", None)
        guild_id = getattr(getattr(self, "setup_view", None), "guild_id", None)
        if (uid and interaction.user.id != uid) or (guild_id and interaction.guild_id != guild_id):
            try:
                await interaction.response.send_message(
                    "Ce panneau ne correspond pas à ton serveur ou à ton compte.",
                    ephemeral=True)
            except Exception:
                pass
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "tickets.gerer")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            try:
                await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            except Exception:
                pass
            return False
        if self.num != 1:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier les options Premium.",
                    ephemeral=True)
                return False
        return True


class TicketRaisonFinalizeView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view, raison_id, nom, description, emoji,
                 guild=None, corps=""):

        super().__init__(setup_view, timeout=300,
                         titre="Configuration de la raison", corps=corps)

        self.setup_view = setup_view
        self.raison_id = raison_id
        self.nom = nom
        self.description = description
        self.emoji = emoji
        self.roles_choisis = []
        self.categorie = None
        self.actif = True

        roles_existants = None
        categorie_existante = None
        existant = None
        try:
            existant = get_raison(setup_view.guild_id, raison_id,
                                  getattr(setup_view, "num", 1)) if raison_id else None
        except Exception:
            existant = None
        if existant:
            self.actif = bool(existant.get("actif", True))
            conf = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1))
            raisons_normalisees(conf)
            ids = existant.get("role_ids") or ([existant["role_id"]] if existant.get("role_id") else [])
            if guild is not None:
                roles_existants = [guild.get_role(int(i)) for i in ids]
                roles_existants = [r for r in roles_existants if r is not None]
                if existant.get("categorie_id"):
                    categorie_existante = guild.get_channel(int(existant["categorie_id"]))

        self.roles_choisis = list(roles_existants) if roles_existants else []
        self.categorie = categorie_existante

        self.add_item(_rang(TicketRaisonRoleSelect(roles_existants)))
        self.add_item(_rang(TicketRaisonCategorieSelect(categorie_existante)))
        self.add_item(_rang(_PBouton(
            self, "basculer_actif",
            f"Activée : {'Oui' if self.actif else 'Non'}",
            ico="check" if self.actif else "cross",
            style=discord.ButtonStyle.success if self.actif else ui.GRIS)))
        self.add_item(_rang(
            _PBouton(self, "valider", "Valider", ico="check",
                     style=discord.ButtonStyle.success),
            _PBouton(self, "annuler", "Annuler", ico="cross")))

    async def basculer_actif(self, interaction, button):
        self.actif = not self.actif
        button.label = f"Activée : {'Oui' if self.actif else 'Non'}"
        button.style = discord.ButtonStyle.success if self.actif else discord.ButtonStyle.gray
        button.emoji = _icone_sur("check") if self.actif else _icone_sur("cross")
        await interaction.response.edit_message(view=self)

    async def valider(self, interaction, button):

        for item in self.walk_children():
            if isinstance(item, TicketRaisonRoleSelect) and item.values:
                self.roles_choisis = list(item.values)
            elif isinstance(item, TicketRaisonCategorieSelect) and item.values:
                self.categorie = item.values[0]

        if not self.roles_choisis:
            await interaction.response.send_message(
                "Veuillez sélectionner au moins un rôle staff avant de valider.",
                ephemeral=True
            )
            return

        if not self.categorie:
            await interaction.response.send_message(
                "Veuillez sélectionner une catégorie avant de valider.",
                ephemeral=True
            )
            return

        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        raisons_normalisees(conf)

        ids = []
        for r in self.roles_choisis:
            if r.id not in ids:
                ids.append(r.id)

        nouvelle_raison = {
            "id": self.raison_id or uuid.uuid4().hex[:8],
            "nom": self.nom,
            "description": self.description,
            "emoji": self.emoji,
            "actif": self.actif,
            "role_id": (ids[0] if ids else None),
            "role_ids": ids,
            "categorie_id": self.categorie.id
        }

        if self.raison_id:
            conf["raisons"] = [
                nouvelle_raison if r["id"] == self.raison_id else r
                for r in conf["raisons"]
            ]
        else:
            conf["raisons"].append(nouvelle_raison)

        sauvegarder_ticket_config()

        await interaction.response.edit_message(
            content=None,
            view=self.setup_view.rafraichir()
        )
        await repondre_sans_echec(
            interaction,
            f"Raison enregistrée ({'activée' if self.actif else 'désactivée'}).")

    async def annuler(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            view=self.setup_view.rafraichir()
        )


def build_raison_options(guild_id: int, num: int = 1,
                         seulement_actives: bool = False,
                         avec_etat: bool = False):
    conf = get_ticket_conf(guild_id, num)
    raisons_normalisees(conf)

    options = []
    for r in conf["raisons"]:
        if seulement_actives and not r.get("actif", True):
            continue
        etat = ("Activée" if r.get("actif", True) else "Désactivée")
        description = (r.get("description") or "")[:100] or None
        if avec_etat:
            description = etat if not description else f"{etat} — {description}"[:100]
        options.append(
            discord.SelectOption(
                label=r["nom"][:100], value=r["id"],
                description=description,
                emoji=emoji_pour_raison(r.get("emoji"))
            )
        )

    if not options:
        options = [discord.SelectOption(label="Aucune raison", value="none")]

    return options


def _raisons_configurees(setup_view) -> list:
    conf = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1))
    raisons_normalisees(conf)
    return conf["raisons"]


LIBELLES_ACTION_RAISON = {
    "modifier": "Modifier",
    "supprimer": "Supprimer",
    "deplacer": "Déplacer",
}


class _RaisonBouton(discord.ui.Button):
    def __init__(self, setup_view, raison, action: str, accessoire: bool = False):
        self.setup_view = setup_view
        self.raison_id = raison["id"]
        self.action = action
        inactif = not raison.get("actif", True)
        if accessoire:
            label = LIBELLES_ACTION_RAISON[action]
            style = (discord.ButtonStyle.danger if action == "supprimer"
                     else discord.ButtonStyle.primary)
        else:
            label = str(raison.get("nom") or "").strip() or "Raison sans nom"
            if inactif:
                label = f"{label} · Désactivée"
            style = (discord.ButtonStyle.gray if inactif
                     else discord.ButtonStyle.primary)
        super().__init__(
            label=label[:80],
            emoji=emoji_pour_raison(raison.get("emoji")),
            style=style)

    async def callback(self, interaction: discord.Interaction):
        if self.action == "modifier":
            await interaction.response.send_modal(
                TicketRaisonModal(self.setup_view, raison_id=self.raison_id))
            return
        if self.action == "supprimer":
            num = getattr(self.setup_view, "num", 1)
            conf = get_ticket_conf(self.setup_view.guild_id, num)
            conf["raisons"] = [r for r in conf["raisons"]
                               if r["id"] != self.raison_id]
            sauvegarder_ticket_config()
            await _edit_sans_echec(interaction, self.setup_view.rafraichir)
            await repondre_sans_echec(interaction, "Raison supprimée.")
            return
        vue = TicketDeplacerActionView(self.setup_view, self.raison_id)
        await _edit_sans_echec(interaction, lambda: vue)


class _RaisonSection(discord.ui.Section):
    def __init__(self, setup_view, raison, action: str):
        icone = emoji_pour_raison(raison.get("emoji"))
        nom = str(raison.get("nom") or "").strip() or "Raison sans nom"
        texte = f"# {icone} {nom}" if icone else f"# {nom}"
        description = (raison.get("description") or "").strip()
        if description:
            texte += f"\n-# {description[:150]}"
        if not raison.get("actif", True):
            texte += "\n-# désactivée — ignorée sur le panel public"
        super().__init__(
            discord.ui.TextDisplay(texte),
            accessory=_RaisonBouton(setup_view, raison, action, accessoire=True))


def _poser_les_raisons(vue, setup_view, action: str):
    raisons = _raisons_configurees(setup_view)
    if not raisons:
        vue.add_item(discord.ui.TextDisplay(
            "-# Aucune raison : ajoute-en d'abord (bouton « Ajouter »)."))
        return

    n = len(raisons)
    if n <= 10:
        for raison in raisons:
            vue.add_item(_RaisonSection(setup_view, raison, action))
        return

    def _boutons_par_rangée(largeur):
        rangée = []
        for raison in raisons:
            rangée.append(_RaisonBouton(setup_view, raison, action))
            if len(rangée) == largeur:
                vue.add_item(_rang(*rangée))
                rangée = []
        if rangée:
            vue.add_item(_rang(*rangée))

    largeur = 3 if n <= 28 else 5
    _boutons_par_rangée(largeur)
    vue.add_item(discord.ui.TextDisplay(
        f"-# {n} raisons — émoji de la raison à gauche, nom à droite."))


class TicketModifierSelect(discord.ui.Select):
    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez la raison à modifier...",
            options=build_raison_options(setup_view.guild_id, getattr(setup_view, "num", 1), avec_etat=True),
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        if self.values[0] == "none":
            await interaction.response.send_message("Aucune raison à modifier.", ephemeral=True)
            return

        await interaction.response.send_modal(
            TicketRaisonModal(self.setup_view, raison_id=self.values[0])
        )


def _avec_repli_select(vue, setup_view, action: str):
    n = len(_raisons_configurees(setup_view))
    if n > 31:
        classe = {"modifier": TicketModifierSelect,
                  "supprimer": TicketSuppressionSelect,
                  "deplacer": TicketDeplacerSelect}[action]
        vue.add_item(_rang(classe(setup_view)))
        return
    _poser_les_raisons(vue, setup_view, action)


class TicketModifierView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=180,
                         titre="Modifier une raison",
                         corps="Choisis la raison à modifier, puis reviens "
                               "ou ouvre un autre écran.")
        self.setup_view = setup_view
        _avec_repli_select(self, setup_view, "modifier")
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await _edit_sans_echec(interaction, self.setup_view.rafraichir)


class TicketSuppressionSelect(discord.ui.Select):
    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez la raison à supprimer...",
            options=build_raison_options(setup_view.guild_id, getattr(setup_view, "num", 1), avec_etat=True),
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        if self.values[0] == "none":
            await interaction.response.send_message("Aucune raison à supprimer.", ephemeral=True)
            return

        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        conf["raisons"] = [r for r in conf["raisons"] if r["id"] != self.values[0]]
        sauvegarder_ticket_config()

        await _edit_sans_echec(interaction, self.setup_view.rafraichir)
        await repondre_sans_echec(interaction, "Raison supprimée.")


class TicketSuppressionView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=180,
                         titre="Supprimer une raison",
                         corps="Choisis la raison à supprimer (action "
                               "définitive, sans confirmation).")
        self.setup_view = setup_view
        _avec_repli_select(self, setup_view, "supprimer")
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await _edit_sans_echec(interaction, self.setup_view.rafraichir)


class TicketDeplacerSelect(discord.ui.Select):
    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez la raison à déplacer...",
            options=build_raison_options(setup_view.guild_id, getattr(setup_view, "num", 1), avec_etat=True),
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        if self.values[0] == "none":
            await interaction.response.send_message("Aucune raison à déplacer.", ephemeral=True)
            return

        view = TicketDeplacerActionView(self.setup_view, self.values[0])
        await _edit_sans_echec(interaction, lambda: view)


class TicketDeplacerFirstView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=180,
                         titre="Déplacer une raison",
                         corps="Choisis la raison à déplacer, puis monte "
                               "ou descend-la dans la liste.")
        self.setup_view = setup_view
        _avec_repli_select(self, setup_view, "deplacer")
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await _edit_sans_echec(interaction, self.setup_view.rafraichir)


class TicketDeplacerActionView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view, raison_id):
        conf = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1))
        lignes = []
        emojis = {r["id"]: emoji_pour_raison(r.get("emoji"))
                  for r in conf["raisons"]}
        for i, r in enumerate(conf["raisons"], start=1):
            marque = " (sélectionnée)" if r["id"] == raison_id else ""
            icone = emojis.get(r["id"])
            prefixe = f"{icone} " if icone else ""
            lignes.append(f"**{i}.** {prefixe}{r['nom']}{marque}")
        super().__init__(setup_view, timeout=180,
                         titre="Déplacer la raison",
                         corps="\n".join(lignes) or "*Aucune raison.*")
        self.setup_view = setup_view
        self.raison_id = raison_id
        self.add_item(_rang(
            _PBouton(self, "monter", "Monter", ico="check",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "descendre", "Descendre", ico="check",
                     style=discord.ButtonStyle.primary)))
        self.add_item(_rang(
            _PBouton(self, "termine", "Terminé", ico="check",
                     style=discord.ButtonStyle.success)))

    def _index(self):
        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        for i, r in enumerate(conf["raisons"]):
            if r["id"] == self.raison_id:
                return i
        return None

    async def monter(self, interaction, button):

        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        i = self._index()

        if i is None or i == 0:
            await interaction.response.defer()
            return

        conf["raisons"][i - 1], conf["raisons"][i] = conf["raisons"][i], conf["raisons"][i - 1]
        sauvegarder_ticket_config()

        v = TicketDeplacerActionView(self.setup_view, self.raison_id)
        await _edit_sans_echec(interaction, lambda: v)

    async def descendre(self, interaction, button):

        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        i = self._index()

        if i is None or i >= len(conf["raisons"]) - 1:
            await interaction.response.defer()
            return

        conf["raisons"][i + 1], conf["raisons"][i] = conf["raisons"][i], conf["raisons"][i + 1]
        sauvegarder_ticket_config()

        v = TicketDeplacerActionView(self.setup_view, self.raison_id)
        await _edit_sans_echec(interaction, lambda: v)

    async def termine(self, interaction, button):
        await _edit_sans_echec(interaction, self.setup_view.rafraichir)


class TicketResetConfirmView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=60,
                         titre="Réinitialiser la configuration",
                         corps=("Cela supprime le titre, la description, "
                                "l'image et **toutes les raisons** de ce "
                                "système. Le salon de logs, les badges et "
                                "l'inactivité sont conservés. Confirmer ?"))
        self.setup_view = setup_view
        self.add_item(_rang(
            _PBouton(self, "confirmer", "Confirmer", ico="check",
                     style=discord.ButtonStyle.danger),
            _PBouton(self, "annuler", "Annuler", ico="cross")))

    async def confirmer(self, interaction, button):
        num = getattr(self.setup_view, "num", 1)

        entree = ticket_config.setdefault(str(self.setup_view.guild_id), {})
        if not isinstance(entree, dict):
            entree = {}
            ticket_config[str(self.setup_view.guild_id)] = entree

        if num == 1:
            ancien_chemin = entree.get("image_path")
            ancien_fichier = _ticket_image_path(ancien_chemin)
            if ancien_fichier and ancien_fichier.exists():
                try:
                    ancien_fichier.unlink()
                except OSError:
                    pass
            entree["titre"] = None
            entree["description"] = None
            entree["image_path"] = None
            entree["raisons"] = []
            entree["priorite_mode"] = "aucun"
        else:
            sous = entree.get("systemes")
            slot = sous.get(str(num)) if isinstance(sous, dict) else None
            ancien_chemin = slot.get("image_path") if isinstance(slot, dict) else None
            ancien_fichier = _ticket_image_path(ancien_chemin)
            if ancien_fichier and ancien_fichier.exists():
                try:
                    ancien_fichier.unlink()
                except OSError:
                    pass
            if isinstance(sous, dict):
                anciens_reglages = {}
                if isinstance(slot, dict) and isinstance(slot.get("inactivite"), dict):
                    anciens_reglages["inactivite"] = slot["inactivite"]
                sous[str(num)] = anciens_reglages

        sauvegarder_ticket_config()

        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir()
        )
        await repondre_sans_echec(interaction, "Configuration réinitialisée.")

    async def annuler(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir()
        )


def build_ticket_public_embed(guild_id: int, num: int = 1) -> discord.Embed:

    conf = get_ticket_conf(guild_id, num)
    guild = _CLIENT.get_guild(int(guild_id)) if _CLIENT else None
    title = ui.habiller(conf["titre"]) or f"Support de {getattr(guild, 'name', 'votre serveur')}"

    embed = ui.embed(
        title,
        ui.habiller(conf["description"])
        or "Veuillez sélectionner une raison ci-dessous pour ouvrir un ticket.",
        couleur=_couleur_panneau(conf),
        brut=True,
    )

    auteur = ui.habiller(conf.get("auteur"))
    if auteur:
        embed.set_author(name=auteur[:256], icon_url=conf.get("auteur_image") or None)
    if conf.get("miniature"):
        embed.set_thumbnail(url=conf["miniature"])
    if conf.get("pied_de_page"):
        embed.set_footer(text=ui.habiller(conf["pied_de_page"])[:2048])

    image_url = conf.get("image_url")
    if image_url:
        embed.set_image(url=image_url)
    chemin = conf.get("image_path")

    chemin_fichier = _ticket_image_path(chemin)
    if chemin_fichier and chemin_fichier.exists():
        embed.set_image(url=f"attachment://{os.path.basename(chemin)}")

    return embed


def build_ticket_public_content(guild_id: int, num: int = 1) -> str:
    conf = get_ticket_conf(guild_id, num)
    guild = _CLIENT.get_guild(int(guild_id)) if _CLIENT else None
    titre = ui.habiller(conf.get("titre")) or f"Support de {getattr(guild, 'name', 'votre serveur')}"
    description = ui.habiller(conf.get("description"))
    return f"### {titre}\n{description}" if description else f"### {titre}"


async def envoyer_panel_ticket(salon, guild_id, num, view, fichier=None):
    conf = get_ticket_conf(guild_id, num)
    options = {
        "view": view,
        "allowed_mentions": discord.AllowedMentions.none(),
    }
    if conf.get("mode_affichage", "embed") == "contenu":
        options["content"] = build_ticket_public_content(guild_id, num)
    else:
        options["embed"] = build_ticket_public_embed(guild_id, num)
    if fichier is not None:
        if "embed" in options and not conf.get("image_url"):
            options["embed"].set_image(url=f"attachment://{fichier.filename}")
        options["file"] = fichier
    await salon.send(**options)


def build_ticket_public_image_file(guild_id: int, num: int = 1):
    conf = get_ticket_conf(guild_id, num)
    chemin = conf.get("image_path")

    chemin_fichier = _ticket_image_path(chemin)
    if chemin_fichier and chemin_fichier.exists():
        return discord.File(chemin_fichier, filename=os.path.basename(chemin))

    if conf.get("image_url"):
        return None

    try:
        from core.image_bienvenue import rendu_banniere_ticket
        guild = _CLIENT.get_guild(int(guild_id)) if _CLIENT else None
        server_name = getattr(guild, "name", "votre serveur") if guild else "votre serveur"
        titre = (conf.get("titre") or f"Support de {server_name}").strip()
        buffer = rendu_banniere_ticket(
            titre=titre,
            sous_titre="Ouvre un ticket pour être aidé",
            couleur="gris",
        )
        if buffer is None:
            return None
        return discord.File(buffer, filename=f"monbot-support-{guild_id}-{num}.png")
    except (ImportError, OSError, ValueError, TypeError):
        return None

    return None


_RE_CID_BTN_PANEL = re.compile(
    r"ticket_panel_btn:(?P<num>[1-3]):(?P<rid>[A-Za-z0-9_\-]{1,32})")


class BoutonPanelPersistant(discord.ui.DynamicItem[discord.ui.Button],
                            template=r"ticket_panel_btn:(?P<num>[1-3]):(?P<rid>[A-Za-z0-9_\-]{1,32})"):
    def __init__(self, num: int, raison_id: str, libelle: str | None = None,
                 emoji=None, row=None):
        bouton = discord.ui.Button(
            label=(libelle or "Ticket")[:80],
            emoji=emoji,
            style=discord.ButtonStyle.primary,
            custom_id=f"ticket_panel_btn:{num}:{raison_id}",
            row=row)
        super().__init__(bouton)
        self.num = num if num in (1, 2, 3) else 1
        self.raison_id = raison_id
        self.libelle = libelle

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        num = int(match["num"])
        rid = match["rid"]
        conf = get_ticket_conf(interaction.guild_id, num)
        donnee = next((r for r in (conf.get("raisons") or [])
                       if r.get("id") == rid), None)
        libelle = str((donnee or {}).get("nom") or "Ticket")
        emoji = emoji_pour_raison((donnee or {}).get("emoji"))
        return cls(num=num, raison_id=rid, libelle=libelle, emoji=emoji)

    async def callback(self, interaction: discord.Interaction):
        if self.num != 1:
            await interaction.response.send_message(
                "Ce panneau de tickets a été remplacé. Utilise le panneau actif du serveur.",
                ephemeral=True,
            )
            return
        mode = get_ticket_conf(interaction.guild.id, self.num).get(
            "priorite_mode", "aucun")
        if mode == "avant":
            v = TicketOuverturePrioriteView(self.raison_id, num=self.num)
            await interaction.response.send_message(
                embed=ui.embed("Priorité du ticket",
                               "Quelle est la priorité de ton ticket ?",
                               sous_titre="Tickets"),
                view=v, ephemeral=True)
            await reset_panel_select(interaction, interaction.guild.id,
                                     self.num)
            return
        await demander_ouverture_ticket(interaction, self.raison_id, num=self.num)


def _raison_de_custom_id(guild_id: int, num: int, rid: str) -> dict | None:
    try:
        conf = get_ticket_conf(guild_id, num)
    except Exception:
        return None
    for r in (conf.get("raisons") or []):
        if r.get("id") == rid:
            return r
    return None


_RE_CID_OUVRIR_PANEL = re.compile(r"ticket_panel_ouvrir:(?P<num>[1-3])")


class BoutonOuverturePersistant(discord.ui.DynamicItem[discord.ui.Button],
        template=r"ticket_panel_ouvrir:(?P<num>[1-3])"):
    def __init__(self, num: int = 1):
        super().__init__(discord.ui.Button(
            label="Ouvrir un ticket",
            emoji=_icone_sur("ticket"),
            style=discord.ButtonStyle.primary,
            custom_id=f"ticket_panel_ouvrir:{num}"))
        self.num = num if num in (1, 2, 3) else 1

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["num"]))

    async def callback(self, interaction: discord.Interaction):
        if self.num != 1:
            await interaction.response.send_message(
                "Ce panneau de tickets a été remplacé. Utilise le panneau actif du serveur.",
                ephemeral=True,
            )
            return
        guild_id = interaction.guild_id
        root = ticket_config.get(str(guild_id), {})
        conf = get_ticket_conf(guild_id, self.num)
        if not root.get("actif", True) or not conf.get("actif", True):
            await interaction.response.send_message(
                "L’ouverture des tickets est actuellement désactivée.",
                ephemeral=True,
            )
            return
        raisons_normalisees(conf)
        actives = [r for r in conf["raisons"]
                   if r.get("actif", True) and r.get("id")]
        if not actives:
            await interaction.response.send_message(
                "Aucune catégorie de ticket n’est disponible.",
                ephemeral=True,
            )
            return
        raison_id = actives[0]["id"] if len(actives) == 1 else None
        motif_requis = (conf.get("mode_choix") == "boutons"
                        or bool(raison_id and motif_requis_pour(
                            guild_id, raison_id, self.num)))
        if raison_id is not None and not motif_requis:
            await ouvrir_ticket(interaction, raison_id, num=self.num)
            return
        await interaction.response.send_modal(TicketOuvertureModal(
            num=self.num, raisons=actives, raison_id=raison_id,
            motif_requis=motif_requis,
        ))


def build_ticket_panel_v2(guild_id: int, num: int = 1, actives=None,
                          sans_emojis: bool = False, image_urls=None):
    conf = get_ticket_conf(guild_id, num)
    if actives is None:
        raisons_normalisees(conf)
        actives = [r for r in conf["raisons"] if r.get("actif", True)]

    if len(actives) > 25:
        return None

    titre = ui.habiller(conf.get("titre")) or "Support"
    desc = ui.habiller(conf.get("description")) or None

    pan = ui.panneau(accent=_couleur_panneau(conf))
    pan.add_item(discord.ui.TextDisplay(f"### {titre}"))
    if desc:
        pan.add_item(discord.ui.TextDisplay(desc))
    pan.add_item(ui.separateur())

    chemin = conf.get("image_path")
    chemin_fichier = _ticket_image_path(chemin)
    if chemin_fichier and chemin_fichier.exists():
        base = os.path.basename(chemin)
        media = (image_urls or {}).get(base) or f"attachment://{base}"
        pan.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(
            media=media)))
        pan.add_item(ui.separateur())

    options = [
        discord.SelectOption(
            label=str(r.get("nom") or "").strip()[:100] or "Raison",
            value=r["id"],
            description=(r.get("description") or "")[:100] or None,
            emoji=emoji_pour_raison(None if sans_emojis else r.get("emoji")),
        )
        for r in actives
    ]

    menu = discord.ui.Select(
        placeholder="Sélectionnez une raison pour ouvrir un ticket",
        custom_id=CUSTOM_ID_PANEL(num),
        options=options,
        min_values=1,
        max_values=1,
        row=0)
    pan.add_item(_rang(menu))

    vue = discord.ui.LayoutView(timeout=None)
    vue.add_item(pan)
    return vue


class TicketPanelSelect(discord.ui.Select):

    def __init__(self, options=None, num: int = 1):
        super().__init__(
            placeholder="Sélectionnez une raison pour ouvrir un ticket",
            custom_id=CUSTOM_ID_PANEL(num),
            options=options or [discord.SelectOption(label="placeholder", value="placeholder")]
        )
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        if self.num != 1:
            await interaction.response.send_message(
                "Ce panneau de tickets a été remplacé. Utilise le panneau actif du serveur.",
                ephemeral=True,
            )
            return
        mode = get_ticket_conf(interaction.guild.id, self.num).get("priorite_mode", "aucun")
        if mode == "avant":
            v = TicketOuverturePrioriteView(self.values[0], num=self.num)
            await interaction.response.send_message(
                embed=ui.embed("Priorité du ticket",
                               "Quelle est la priorité de ton ticket ?",
                               sous_titre="Tickets"),
                view=v, ephemeral=True)
            await reset_panel_select(interaction, interaction.guild.id,
                                     self.num)
            return
        await demander_ouverture_ticket(interaction, self.values[0], num=self.num)


class TicketOuverturePrioriteView(discord.ui.View):
    def __init__(self, raison_id: str, num: int = 1, texte=None):
        super().__init__(timeout=180)
        self.raison_id = raison_id
        self.num = num
        self.texte = texte
        self.add_item(_OuverturePrioriteSelect(raison_id, num, texte=texte))


class _OuverturePrioriteSelect(discord.ui.Select):
    def __init__(self, raison_id: str, num: int = 1, texte=None):
        super().__init__(placeholder="Choisis la priorité...",
                         options=_options_priorite(), min_values=1, max_values=1)
        self.raison_id = raison_id
        self.num = num
        self.texte = texte

    async def callback(self, interaction: discord.Interaction):
        if self.texte is None:
            await demander_ouverture_ticket(
                interaction, self.raison_id, priorite=self.values[0], num=self.num
            )
            return
        await finaliser_ouverture(
            interaction, self.raison_id, self.num, self.values[0], self.texte
        )


def build_ticket_panel_view(options=None, num: int = 1, guild_id: int | None = None,
                            sans_emojis: bool = False) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    conf = get_ticket_conf(guild_id, num) if guild_id else None
    if conf and conf.get("mode_choix") == "boutons":
        view.add_item(BoutonOuverturePersistant(num))
        return view
    view.add_item(TicketPanelSelect(options=options, num=num))
    return view


async def finaliser_ouverture(interaction, raison_id, num, priorite, texte):
    root = ticket_config.get(str(interaction.guild_id), {})
    raison = get_raison(interaction.guild_id, raison_id, num)
    if raison is None:
        await interaction.response.send_message(
            "Ce motif n’existe plus.", ephemeral=True
        )
        return
    if not root.get("approbation_requise"):
        await ouvrir_ticket(
            interaction, raison_id, priorite=priorite,
            num=num, request_text=texte,
        )
        return
    salon_demandes = interaction.guild.get_channel(
        int(root.get("salon_demandes_id") or 0))
    if not isinstance(salon_demandes, discord.TextChannel):
        await interaction.response.send_message(
            "Le salon des demandes n’est pas configuré ou n’existe plus.",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    request_id = uuid.uuid4().hex[:12]
    requests = root.setdefault("demandes_approbation", {})
    cutoff = discord.utils.utcnow().timestamp() - 30 * 24 * 60 * 60
    for old_id, old_request in tuple(requests.items()):
        try:
            old_created_at = float(old_request.get("created_at") or 0)
        except (AttributeError, TypeError, ValueError):
            old_created_at = 0
        if old_created_at < cutoff:
            requests.pop(old_id, None)
    if any(
        isinstance(pending, dict)
        and pending.get("status") == "pending"
        and pending.get("user_id") == interaction.user.id
        for pending in requests.values()
    ):
        await interaction.followup.send(
            "Tu as déjà une demande en attente de réponse du staff.", ephemeral=True
        )
        return
    if sum(
        1 for pending in requests.values()
        if isinstance(pending, dict) and pending.get("status") == "pending"
    ) >= 500:
        await interaction.followup.send(
            "Le salon des demandes est temporairement saturé. Réessaie plus tard.",
            ephemeral=True,
        )
        return
    requests[request_id] = {
        "user_id": interaction.user.id,
        "reason_id": raison_id,
        "system": num,
        "priority": priorite or "normale",
        "text": (texte or "")[:1000],
        "status": "pending",
        "created_at": discord.utils.utcnow().timestamp(),
    }
    sauvegarder_ticket_config()
    embed = ui.embed(
        f"Demande de ticket · {raison.get('nom') or 'Support'}",
        texte or "Aucun motif renseigné.",
        sous_titre=f"Demande de {interaction.user}",
    )
    embed.add_field(name="Demandeur", value=interaction.user.mention, inline=True)
    embed.add_field(name="Motif", value=raison.get("nom") or "Support", inline=True)
    try:
        await salon_demandes.send(
            embed=embed,
            view=TicketApprovalView(interaction.guild_id, request_id),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.HTTPException:
        requests.pop(request_id, None)
        sauvegarder_ticket_config()
        await interaction.followup.send(
            "La demande n’a pas pu être envoyée au staff.", ephemeral=True
        )
        return
    await interaction.followup.send(
        "Ta demande a été envoyée au staff. Tu recevras une réponse après examen.",
        ephemeral=True,
    )


class TicketOuvertureModal(discord.ui.Modal, title="Ouvrir un ticket"):
    def __init__(self, num=1, raisons=None, raison_id=None, priorite=None,
                 motif_requis=False):
        super().__init__(timeout=300)
        self.num = num
        self.raison_id = raison_id
        self.priorite = priorite
        self.categorie = None
        self.motif = None
        if raison_id is None and raisons:
            self.categorie = discord.ui.Select(
                placeholder="Choisis une catégorie",
                options=[
                    discord.SelectOption(
                        label=str(r.get("nom") or "Ticket")[:100],
                        value=str(r.get("id") or ""),
                        description=(r.get("description") or "")[:100] or None,
                        emoji=emoji_pour_raison(r.get("emoji")),
                    )
                    for r in raisons[:25]
                ],
                min_values=1,
                max_values=1,
            )
            self.add_item(discord.ui.Label(
                text="Catégorie", component=self.categorie))
        if motif_requis:
            self.motif = discord.ui.TextInput(
                label=None,
                placeholder="Expliquez brièvement votre demande…",
                style=discord.TextStyle.paragraph,
                max_length=1000,
                required=True,
            )
            self.add_item(discord.ui.Label(
                text="Motif", component=self.motif))

    async def on_submit(self, interaction: discord.Interaction):
        raison_id = self.raison_id
        if self.categorie is not None and self.categorie.values:
            raison_id = self.categorie.values[0]
        if not raison_id:
            await interaction.response.send_message(
                "Choisis une catégorie.", ephemeral=True
            )
            return
        texte = self.motif.value.strip() if self.motif is not None else ""
        conf = get_ticket_conf(interaction.guild_id, self.num)
        if (conf.get("priorite_mode") == "avant"
                and self.priorite not in PRIO_PASTILLES):
            await interaction.response.send_message(
                embed=ui.embed(
                    "Priorité du ticket",
                    "Choisis une priorité avant la création du salon.",
                    sous_titre="Tickets",
                ),
                view=TicketOuverturePrioriteView(
                    raison_id, num=self.num, texte=texte),
                ephemeral=True,
            )
            return
        await finaliser_ouverture(
            interaction, raison_id, self.num, self.priorite, texte
        )


class TicketApprovalButton(discord.ui.DynamicItem[discord.ui.Button],
        template=r"ticket_approval:(?P<decision>approve|deny):(?P<guild_id>\d{5,22}):(?P<request_id>[a-f0-9]{12})"):
    def __init__(self, decision, guild_id, request_id):
        button = discord.ui.Button(
            label="Accepter" if decision == "approve" else "Refuser",
            style=discord.ButtonStyle.success if decision == "approve" else discord.ButtonStyle.danger,
            custom_id=f"ticket_approval:{decision}:{guild_id}:{request_id}",
        )
        super().__init__(button)
        self.decision = decision
        self.guild_id = int(guild_id)
        self.request_id = request_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["decision"], match["guild_id"], match["request_id"])

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild_id != self.guild_id:
            await interaction.response.send_message("Cette demande appartient à un autre serveur.", ephemeral=True)
            return
        root = ticket_config.get(str(self.guild_id), {})
        request = root.get("demandes_approbation", {}).get(self.request_id)
        if not isinstance(request, dict) or request.get("status") != "pending":
            await interaction.response.send_message("Cette demande a déjà été traitée.", ephemeral=True)
            return
        reason = get_raison(self.guild_id, request.get("reason_id"), request.get("system", 1))
        role_ids = {str(role_id) for role_id in (root.get("moderator_role_ids") or [])}
        role_ids.update(str(role_id) for role_id in ((reason or {}).get("role_ids") or []))
        can_review = bool(
            interaction.user.guild_permissions.administrator
            or interaction.user.guild_permissions.manage_guild
            or role_ids.intersection(str(role.id) for role in interaction.user.roles)
        )
        if not can_review:
            await interaction.response.send_message("Tu n’as pas accès à la validation des tickets.", ephemeral=True)
            return
        requester = interaction.guild.get_member(int(request["user_id"]))
        if requester is None:
            try:
                requester = await interaction.guild.fetch_member(int(request["user_id"]))
            except discord.HTTPException:
                requester = None
        if self.decision == "deny":
            request["status"] = "denied"
            sauvegarder_ticket_config()
            await interaction.response.edit_message(content="Demande refusée.", embed=None, view=None)
            if requester:
                try:
                    await requester.send("Ta demande de ticket a été refusée par le staff.")
                except discord.HTTPException:
                    pass
            return
        if requester is None:
            await interaction.response.send_message("Le demandeur a quitté le serveur.", ephemeral=True)
            return
        request["status"] = "approved"
        sauvegarder_ticket_config()
        existing_ticket_ids = {
            str(channel_id) for channel_id, data in tickets_data.items()
            if isinstance(data, dict)
            and data.get("guild_id") == self.guild_id
            and data.get("createur_id") == requester.id
            and data.get("raison_id") == request.get("reason_id")
            and data.get("systeme", 1) == request.get("system", 1)
        }
        await ouvrir_ticket(
            interaction, request["reason_id"],
            priorite=request.get("priority", "normale"), num=request.get("system", 1),
            requester=requester, request_text=request.get("text", ""),
        )
        ticket_created = any(
            str(channel_id) not in existing_ticket_ids
            and isinstance(data, dict)
            and data.get("guild_id") == self.guild_id
            and data.get("createur_id") == requester.id
            and data.get("raison_id") == request.get("reason_id")
            and data.get("systeme", 1) == request.get("system", 1)
            for channel_id, data in tickets_data.items()
        )
        if not ticket_created:
            if existing_ticket_ids:
                try:
                    await interaction.message.edit(
                        content="Demande acceptée · le demandeur a déjà un ticket ouvert.",
                        embed=None, view=None,
                    )
                except discord.HTTPException:
                    pass
                return
            request["status"] = "pending"
            sauvegarder_ticket_config()
            try:
                await interaction.message.edit(
                    content="La création du ticket a échoué. Vérifie la configuration puis réessaie.",
                    view=TicketApprovalView(self.guild_id, self.request_id),
                )
            except discord.HTTPException:
                pass
            return
        try:
            await interaction.message.edit(content="Demande acceptée · ticket créé.", embed=None, view=None)
        except discord.HTTPException:
            pass


class TicketApprovalView(discord.ui.View):
    def __init__(self, guild_id, request_id):
        super().__init__(timeout=None)
        self.add_item(TicketApprovalButton("approve", guild_id, request_id))
        self.add_item(TicketApprovalButton("deny", guild_id, request_id))


def motif_requis_pour(guild_id: int, raison_id: str, num: int = 1) -> bool:
    conf = get_ticket_conf(guild_id, num)
    if conf.get("mode_choix") == "boutons":
        return True
    if not raison_id:
        return False
    raison = get_raison(guild_id, raison_id, num)
    return bool(raison.get("motif_requis", False)) if raison else False


async def demander_ouverture_ticket(interaction, raison_id, num=1, priorite=None):
    root = ticket_config.get(str(interaction.guild_id), {})
    conf = get_ticket_conf(interaction.guild_id, num)
    if not root.get("actif", True) or not conf.get("actif", True):
        await interaction.response.send_message("L’ouverture des tickets est actuellement désactivée.", ephemeral=True)
        return
    if conf.get("priorite_mode") == "avant" and priorite is None:
        await interaction.response.send_message(
            embed=ui.embed("Priorité du ticket", "Choisis une priorité avant la création du salon.", sous_titre="Tickets"),
            view=TicketOuverturePrioriteView(raison_id, num=num), ephemeral=True,
        )
        await reset_panel_select(interaction, interaction.guild_id, num)
        return
    if _info_panel_de(getattr(interaction, "message", None))[0]:
        await reset_panel_select(interaction, interaction.guild_id, num)
    if motif_requis_pour(interaction.guild_id, raison_id, num):
        await interaction.response.send_modal(TicketOuvertureModal(
            num=num, raison_id=raison_id, priorite=priorite,
            motif_requis=True,
        ))
        return
    await finaliser_ouverture(interaction, raison_id, num, priorite, "")


class TicketDeploySalonSelect(discord.ui.ChannelSelect):

    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez le salon où déployer le panel",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        if getattr(self.setup_view, "num", 1) != 1:
            try:
                from cogs.premium import premium_editeur_autorise
                if not premium_editeur_autorise(self.setup_view.guild_id, interaction.user.id):
                    await interaction.response.send_message(
                        "Seul le compte Premium lié à ce serveur peut modifier ces systèmes.",
                        ephemeral=True)
                    return
            except Exception:
                await interaction.response.send_message(
                    "⛔ Vérification Premium indisponible.", ephemeral=True)
                return

        num = getattr(self.setup_view, "num", 1)
        conf = get_ticket_conf(self.setup_view.guild_id, num)
        raisons_normalisees(conf)
        actives = [r for r in conf["raisons"] if r.get("actif", True)]

        if not actives:
            await interaction.response.send_message(
                "Configure au moins un motif **actif** avant de déployer le panneau.",
                ephemeral=True
            )
            return

        salon = interaction.guild.get_channel(self.values[0].id)

        if salon is None:
            await interaction.response.send_message("Salon introuvable.", ephemeral=True)
            return

        await interaction.response.defer()

        def _emoji_sur(r):
            return emoji_pour_raison(r.get("emoji"))

        options = [
            discord.SelectOption(
                label=r["nom"][:100],
                value=r["id"],
                description=(r["description"] or "")[:100] or None,
                emoji=_emoji_sur(r)
            )
            for r in actives
        ]
        view = build_ticket_panel_view(options=options, num=num, guild_id=self.setup_view.guild_id)
        fichier = build_ticket_public_image_file(self.setup_view.guild_id, num)

        try:
            await envoyer_panel_ticket(
                salon, self.setup_view.guild_id, num, view, fichier
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Il me manque la permission d’écrire dans ce salon.",
                ephemeral=True
            )
            return
        except (discord.HTTPException, ValueError) as e:
            if "emoji" not in str(e).lower():
                await interaction.followup.send(
                    f"Impossible de déployer le panel : `{message_erreur(e)}`", ephemeral=True
                )
                return
            options = [
                discord.SelectOption(
                    label=r["nom"][:100],
                    value=r["id"],
                    description=(r["description"] or "")[:100] or None,
                )
                for r in actives
            ]
            view = build_ticket_panel_view(
                options=options, num=num, guild_id=self.setup_view.guild_id,
                sans_emojis=True,
            )
            try:
                fichier2 = build_ticket_public_image_file(self.setup_view.guild_id, num)
                await envoyer_panel_ticket(
                    salon, self.setup_view.guild_id, num, view, fichier2
                )
            except (discord.HTTPException, ValueError) as e2:
                await interaction.followup.send(
                    f"Impossible de déployer le panel : `{message_erreur(e2)}`", ephemeral=True
                )
                return
            await interaction.followup.send(
                "⚠️ Un ou plusieurs **emojis de raisons** sont invalides : le panel a été "
                "déployé **sans emojis**. Corrige-les dans /config → Tickets (en éditant "
                "la raison, emoji).", ephemeral=True
            )

        await interaction.edit_original_response(
            content=None,
            view=self.setup_view.rafraichir()
        )
        await repondre_sans_echec(
            interaction, f"Panel déployé dans {salon.mention}.")


class TicketDeployView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=180,
                         titre="Déployer le panel",
                         corps=("Sélectionne le salon où envoyer le panel "
                                "de tickets."))
        self.setup_view = setup_view
        self.add_item(_rang(TicketDeploySalonSelect(setup_view)))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir()
        )


class TicketLogsSalonSelect(discord.ui.ChannelSelect):

    def __init__(self, setup_view):
        super().__init__(
            placeholder="Sélectionnez le salon de logs",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
            row=0
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction):

        conf = get_ticket_conf(self.setup_view.guild_id)
        conf["logs_salon_id"] = self.values[0].id
        sauvegarder_ticket_config()

        salon = interaction.guild.get_channel(self.values[0].id)

        await interaction.response.edit_message(
            content=None,
            view=self.setup_view.rafraichir()
        )
        await repondre_sans_echec(
            interaction,
            f"Salon de logs défini : {salon.mention if salon else '`?`'}.")


class TicketLogsSalonView(_VerrouSetup, _TicketSousVue):

    def __init__(self, setup_view):
        super().__init__(setup_view, timeout=180,
                         titre="Salon de logs",
                         corps=("Sélectionne le salon où seront envoyés les "
                                "logs des tickets (commun à tous les "
                                "systèmes)."))
        self.setup_view = setup_view
        self.add_item(_rang(TicketLogsSalonSelect(setup_view)))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir()
        )


def _date_lisible(ts) -> str:
    if not ts:
        return "?"
    try:
        return datetime.datetime.fromtimestamp(
            float(ts), tz=datetime.timezone.utc).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return "?"


class TicketCouleurView(_TicketSousVue):
    def __init__(self, setup_view):
        conf = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1))
        lignes = "\n".join(
            f"{pastille} **{lib}** · `#{coul.value:06X}`"
            for _code, lib, pastille, coul in COULEURS_PRESETS)
        super().__init__(
            setup_view, timeout=180,
            titre="Couleur des embeds",
            corps=(f"**Actuelle :** {_label_couleur_panneau(conf)}\n\n"
                   "Choisis la couleur des embeds du **panel** et des "
                   "**tickets** de ce système.\n\n" + lignes))
        self.add_item(_rang(_CouleurSelect(setup_view)))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir())


class _CouleurSelect(discord.ui.Select):
    def __init__(self, setup_view):
        self.setup_view = setup_view
        actuel = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1)).get("couleur")
        super().__init__(
            placeholder="Couleur des embeds…",
            options=[discord.SelectOption(label=lib, value=code, emoji=pastille,
                                          default=(code == actuel))
                     for code, lib, pastille, _k in COULEURS_PRESETS],
            min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        conf["couleur"] = self.values[0] or None
        sauvegarder_ticket_config()
        v = TicketCouleurView(self.setup_view)
        await interaction.response.edit_message(
            content=None, view=v)
        await repondre_sans_echec(
            interaction, f"Couleur : **{_label_couleur_panneau(conf)}**.")


class TicketPrioriteView(_TicketSousVue):
    def __init__(self, setup_view):
        mode = get_ticket_conf(setup_view.guild_id,
                               getattr(setup_view, "num", 1)).get("priorite_mode", "aucun")
        statut = (f"**Activée** — {PRIORITE_MODES.get(mode, '?')}"
                  if mode != "aucun"
                  else "**Désactivée** (priorité Normale par défaut)")
        pastilles = "\n".join(f"• {_priorite_riche(c)}" for c, _l in PRIORITES)
        super().__init__(
            setup_view, timeout=180,
            titre="Priorité des tickets",
            corps=(
                f"{statut}\n\n"
                "**Bouton ci-dessous :** active ou désactive le choix de "
                "priorité d'un tour de clic.\n"
                "**Menu (Moment) :** si la priorité est activée, "
                "choisis quand le membre la définit :\n"
                "• **Avant ouverture** — il choisit avant que le salon soit créé.\n"
                "• **Après ouverture** — le ticket s'ouvre, puis il choisit.\n\n"
                "Priorités disponibles :\n" + pastilles +
                "\n\n-# La priorité est purement visuelle (nom du salon + "
                "logs) : elle ne donne aucune permission supplémentaire."
            ))
        self.add_item(_rang(_PrioriteMomentSelect(setup_view)))
        self.add_item(_rang(_PBouton(
            self, "toggler", f"Activée : {'Oui' if mode != 'aucun' else 'Non'}",
            ico="check" if mode != "aucun" else "cross",
            style=discord.ButtonStyle.success if mode != "aucun" else ui.GRIS,
            custom_id="tickets_priorite_toggle")))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    def mode_actuel(self) -> str:
        return get_ticket_conf(self.guild_id, self.num).get("priorite_mode", "aucun")

    async def toggler(self, interaction, button):
        conf = get_ticket_conf(self.guild_id, self.num)
        conf["priorite_mode"] = "avant" if conf.get("priorite_mode", "aucun") == "aucun" else "aucun"
        sauvegarder_ticket_config()
        v = TicketPrioriteView(self.setup_view)
        mode = v.mode_actuel()
        contenu = (f"Priorité **activée** ({PRIORITE_MODES.get(mode, '?')})."
                   if mode != "aucun" else "Priorité **désactivée**.")
        await interaction.response.edit_message(content=None, view=v)
        await repondre_sans_echec(interaction, contenu)

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir())


class _PrioriteMomentSelect(discord.ui.Select):
    def __init__(self, setup_view):
        self.setup_view = setup_view
        mode = get_ticket_conf(setup_view.guild_id, getattr(setup_view, "num", 1)).get("priorite_mode", "aucun")
        super().__init__(
            placeholder="Quand le membre choisit sa priorité…",
            options=[
                discord.SelectOption(label="Avant l'ouverture", value="avant",
                                     description="Le choix s'affiche avant de créer le salon",
                                     default=(mode == "avant")),
                discord.SelectOption(label="Après l'ouverture", value="apres",
                                     description="Le ticket s'ouvre puis le membre choisit",
                                     default=(mode == "apres")),
            ],
            min_values=1, max_values=1, row=2)

    async def callback(self, interaction: discord.Interaction):
        conf = get_ticket_conf(self.setup_view.guild_id, getattr(self.setup_view, "num", 1))
        conf["priorite_mode"] = self.values[0]
        sauvegarder_ticket_config()
        v = TicketPrioriteView(self.setup_view)
        await interaction.response.edit_message(
            content=None, view=v)
        await repondre_sans_echec(
            interaction,
            f"Priorité : **{PRIORITE_MODES.get(conf['priorite_mode'], '?')}**.")


def build_badge_options(guild_id: int):
    conf = get_badges_conf(guild_id)
    options = []
    for b in _badges_tries(conf):
        options.append(discord.SelectOption(
            label=b["nom"][:100],
            value=b["id"],
            description=f"priorité {b['priorite']} — "
                        f"{'activé' if b['actif'] else 'désactivé'} — "
                        f"{len(b['role_ids'])} rôle(s)",
            emoji=emoji_pour_option(b.get("emoji"))))
    if not options:
        options = [discord.SelectOption(label="Aucun badge", value="none")]
    return options


class TicketEmojisListView(_TicketSousVue):
    def __init__(self, setup_view, guild=None):
        conf = get_badges_conf(setup_view.guild_id)
        badges = _badges_tries(conf)
        if not badges:
            corps = (
                "Aucun badge pour l'instant.\n\n"
                "Un badge associe un ou plusieurs rôles à un emoji et un nom. "
                "L’emoji apparaît dans la fiche et les logs du ticket ; un "
                "libellé court apparaît dans le nom du salon."
            )
        else:
            lignes = []
            for b in badges:
                emoji = f"{b['emoji']} " if b.get("emoji") else ""
                lignes.append(f"{emoji}{b['nom']} — priorité {b['priorite']} — "
                              f"{len(b['role_ids'])} rôle(s) — "
                              f"{'activé' if b['actif'] else '*désactivé*'}")
            corps = "\n".join(lignes)
        try:
            from cogs.premium import premium_editeur_autorise
            editeur = premium_editeur_autorise(setup_view.guild_id, setup_view.user_id)
        except Exception:
            editeur = False
        if not editeur:
            corps += ("\n\n**Badges de rôle : modification réservée au compte Premium lié.** "
                      "La configuration reste conservée. Le marqueur Premium "
                      "personnel MonBot est distinct de ces badges.")
        super().__init__(setup_view, timeout=300,
                         titre="Badges de rôle", corps=corps,
                         premium_feature=True)
        self.guild = guild
        if editeur:
            self.add_item(_rang(_BadgesListSelect(self, guild)))
            self.add_item(_rang(
                _PBouton(self, "ajouter", "Ajouter un badge", ico="heart",
                         style=discord.ButtonStyle.success)))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def ajouter(self, interaction, button):
        conf = get_badges_conf(self.guild_id)
        if len(conf["badges_roles"]) >= MAX_BADGES:
            await interaction.response.send_message(
                f"Limite de {MAX_BADGES} badges atteinte — supprime un badge "
                "avant d'en ajouter.", ephemeral=True)
            return
        await interaction.response.send_modal(TicketBadgeModal(self))

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir())


class _BadgesListSelect(discord.ui.Select):
    def __init__(self, list_view, guild=None):
        self.list_view = list_view
        self.guild = guild
        super().__init__(
            placeholder="Badge à gérer…",
            options=build_badge_options(list_view.guild_id),
            min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "none":
            await interaction.response.send_message("Aucun badge à gérer.", ephemeral=True)
            return
        view = TicketBadgeDetailView(self.list_view, self.values[0],
                                     guild=interaction.guild)
        await interaction.response.edit_message(content=None, view=view)


class _BadgeRoleSelect(discord.ui.RoleSelect):
    def __init__(self, roles_existants=None):
        kwargs = dict(
            placeholder="Rôle(s) qui déclenchent cet emoji",
            min_values=1,
            max_values=MAX_ROLES_BADGE,
            row=0
        )
        try:
            if roles_existants and all(r is not None for r in roles_existants):
                kwargs["default_values"] = list(roles_existants)
        except Exception:
            pass
        super().__init__(**kwargs)

    async def callback(self, interaction: discord.Interaction):
        self.view.badge_roles = list(self.values)
        await interaction.response.defer()


class TicketBadgeModal(discord.ui.Modal, title="Nouveau badge de rôle"):
    def __init__(self, list_view):
        super().__init__()
        self.list_view = list_view

        self.nom_input = discord.ui.TextInput(
            label="Nom du badge", placeholder="Premium · Partenaire · Fondateur…",
            max_length=50)
        self.emoji_input = discord.ui.TextInput(
            label="Emoji : colle-le directement",
            placeholder="💜  ·  <:nom:123456789012345678>  ·  <a:nom:...>  ·  :nom:",
            max_length=100, required=False)
        self.priorite_input = discord.ui.TextInput(
            label="Priorité (nombre, 0 à 999)",
            placeholder="100 (les ex æquo sont départagés par la création)",
            default="100", max_length=4, required=False)

        self.add_item(self.nom_input)
        self.add_item(self.emoji_input)
        self.add_item(self.priorite_input)

    async def on_submit(self, interaction: discord.Interaction):
        from cogs.premium import premium_editeur_autorise
        if not premium_editeur_autorise(self.list_view.guild_id, interaction.user.id):
            await interaction.response.send_message(
                "Seul le compte Premium lié à ce serveur peut modifier les badges.",
                ephemeral=True)
            return
        analyse = analyser_emoji(self.emoji_input.value, interaction.guild, interaction.client)
        if not analyse["ok"]:
            await interaction.response.send_message(analyse["erreur"], ephemeral=True)
            return
        try:
            priorite = max(0, min(999, int(self.priorite_input.value or "100")))
        except ValueError:
            priorite = 100

        conf = get_badges_conf(self.list_view.guild_id)
        badge = {
            "id": uuid.uuid4().hex[:8],
            "nom": self.nom_input.value.strip()[:50] or "Badge",
            "emoji": analyse["valeur"],
            "role_ids": [],
            "actif": True,
            "priorite": priorite,
        }
        conf["badges_roles"].append(badge)
        sauvegarder_ticket_config()

        view = TicketBadgeDetailView(self.list_view, badge["id"], guild=interaction.guild)
        await interaction.response.edit_message(
            content=None, view=view)
        await repondre_sans_echec(
            interaction,
            f"Badge **{badge['nom']}** créé — choisis maintenant le(s) "
            "rôle(s) déclencheur(s).")


class TicketBadgeDetailModal(discord.ui.Modal, title="Modifier le badge"):
    def __init__(self, detail_view):
        super().__init__()
        self.detail_view = detail_view
        badge = detail_view._badge() or {}

        self.nom_input = discord.ui.TextInput(
            label="Nom du badge", default=badge.get("nom") or "", max_length=50)
        self.emoji_input = discord.ui.TextInput(
            label="Emoji : colle-le directement",
            placeholder="(vide) → badge affiché sans emoji",
            default=badge.get("emoji") or "", max_length=100, required=False)
        self.priorite_input = discord.ui.TextInput(
            label="Priorité (nombre, 0 à 999)",
            default=str(badge.get("priorite", 100)), max_length=4, required=False)

        self.add_item(self.nom_input)
        self.add_item(self.emoji_input)
        self.add_item(self.priorite_input)

    async def on_submit(self, interaction: discord.Interaction):
        from cogs.premium import premium_editeur_autorise
        if not premium_editeur_autorise(self.detail_view.guild_id, interaction.user.id):
            await interaction.response.send_message(
                "Seul le compte Premium lié à ce serveur peut modifier les badges.",
                ephemeral=True)
            return
        analyse = analyser_emoji(self.emoji_input.value, interaction.guild, interaction.client)
        if not analyse["ok"]:
            await interaction.response.send_message(analyse["erreur"], ephemeral=True)
            return
        try:
            priorite = max(0, min(999, int(self.priorite_input.value or "100")))
        except ValueError:
            priorite = 100

        conf = get_badges_conf(self.detail_view.guild_id)
        for i, b in enumerate(conf["badges_roles"]):
            bn = _badge_norm(b)
            if bn and bn["id"] == self.detail_view.badge_id:
                conf["badges_roles"][i] = {
                    "id": bn["id"],
                    "nom": self.nom_input.value.strip()[:50] or bn["nom"],
                    "emoji": analyse["valeur"],
                    "role_ids": bn["role_ids"],
                    "actif": bn["actif"],
                    "priorite": priorite,
                }
                break
        sauvegarder_ticket_config()

        await self.detail_view.after_edit(interaction)


class TicketBadgeDetailView(_TicketSousVue):
    def __init__(self, list_view, badge_id, guild=None):
        self.list_view = list_view
        self.badge_id = badge_id
        self.guild = guild
        self.guild_id = list_view.guild_id
        self._confirm_suppr = False
        badge = self._badge()
        roles_ex = []
        if badge and guild is not None:
            roles_ex = [guild.get_role(int(r)) for r in badge["role_ids"]]
            roles_ex = [r for r in roles_ex if r is not None]
        self.badge_roles = list(roles_ex)
        corps = self._corps(badge)
        etat = bool(badge["actif"]) if badge else True
        super().__init__(
            list_view, timeout=300,
            titre=(f"Badge {badge['nom']}"[:256]
                   if badge else "Badge"),
            corps=corps, premium_feature=True)
        self.add_item(_rang(_BadgeRoleSelect(roles_ex)))
        self.add_item(_rang(
            _PBouton(self, "basculer_actif",
                     f"Activé : {'Oui' if etat else 'Non'}",
                     ico="check" if etat else "cross",
                     style=discord.ButtonStyle.success if etat else ui.GRIS),
            _PBouton(self, "enregistrer_roles", "Enregistrer les rôles",
                     ico="check", style=discord.ButtonStyle.success)))
        self.add_item(_rang(
            _PBouton(self, "supprimer", "Supprimer", ico="cross",
                     style=discord.ButtonStyle.danger),
            _PBouton(self, "modifier", "Modifier", ico="gear",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "retour", "Retour", ico="arrow_left")))

    def _corps(self, badge):
        if not badge:
            return ("Ce badge n'existe plus (supprimé entre-temps). "
                    "Utilise **Retour**.")
        emoji = badge.get("emoji") or "✦"
        roles_txt = ""
        if self.guild is not None:
            noms = []
            for rid in badge["role_ids"]:
                role = self.guild.get_role(int(rid))
                noms.append(f"@{role.name}" if role else f"`{rid}`")
            roles_txt = ", ".join(noms) or "*aucun rôle associé*"
        return (
            f"**Emoji :** {emoji}\n"
            f"**Rendu :** l’emoji apparaît dans l’embed et les logs ; "
            "un libellé sûr apparaît dans le nom du salon.\n"
            f"**Rôles :** {roles_txt}\n"
            f"**Priorité :** {badge['priorite']} (les ex æquo sont "
            "départagés par l'ordre de création)\n"
            f"**État :** {'activé' if badge['actif'] else '*désactivé*'}"
        )

    def _vue_neuve(self):
        return TicketBadgeDetailView(self.list_view, self.badge_id,
                                     guild=self.guild)

    async def after_edit(self, interaction):
        await interaction.response.edit_message(
            content=None, view=self._vue_neuve())
        await repondre_sans_echec(interaction, "Badge enregistré.")

    def _badge(self):
        conf = get_badges_conf(self.guild_id)
        for b in conf["badges_roles"]:
            bn = _badge_norm(b)
            if bn and bn["id"] == self.badge_id:
                return bn
        return None

    def _maj_dans_conf(self, **champs):
        conf = get_badges_conf(self.guild_id)
        for i, b in enumerate(conf["badges_roles"]):
            bn = _badge_norm(b)
            if bn and bn["id"] == self.badge_id:
                bn.update(champs)
                conf["badges_roles"][i] = bn
                sauvegarder_ticket_config()
                return
        sauvegarder_ticket_config()

    async def modifier(self, interaction, button):
        if not self._badge():
            await interaction.response.send_message("Ce badge n'existe plus.", ephemeral=True)
            return
        await interaction.response.send_modal(TicketBadgeDetailModal(self))

    async def basculer_actif(self, interaction, button):
        badge = self._badge()
        if not badge:
            await interaction.response.send_message("Ce badge n'existe plus.", ephemeral=True)
            return
        self._maj_dans_conf(actif=not badge["actif"])
        v = self._vue_neuve()
        b2 = v._badge()
        await interaction.response.edit_message(
            content=None, view=v)
        await repondre_sans_echec(
            interaction, f"Badge **{'activé' if b2['actif'] else 'désactivé'}**.")

    async def enregistrer_roles(self, interaction, button):
        badge = self._badge()
        if not badge:
            await interaction.response.send_message("Ce badge n'existe plus.", ephemeral=True)
            return
        ids = [r.id for r in self.badge_roles]
        for item in self.walk_children():
            if isinstance(item, _BadgeRoleSelect) and item.values:
                ids = [r.id for r in item.values]
        if not ids:
            await interaction.response.send_message(
                "Sélectionne au moins un rôle (ou supprime le badge).",
                ephemeral=True)
            return
        self.badge_roles = list(ids)
        self._maj_dans_conf(role_ids=ids)
        await interaction.response.send_message(
            content=f"**{len(ids)}** rôle(s) associé(s) au badge.",
            ephemeral=True)

    async def supprimer(self, interaction, button):
        if not self._confirm_suppr:
            self._confirm_suppr = True
            for item in self.walk_children():
                if isinstance(item, discord.ui.Button) and item.label == "Supprimer":
                    item.label = "Confirmer ?"
                    break
            await interaction.response.edit_message(view=self)
            return
        conf = get_badges_conf(self.guild_id)
        conf["badges_roles"] = [
            b for b in conf["badges_roles"]
            if not (isinstance(b, dict) and b.get("id") == self.badge_id)
        ]
        sauvegarder_ticket_config()
        await interaction.response.edit_message(
            content=None,
            view=self.list_view.setup_view.rafraichir())
        await repondre_sans_echec(interaction, "Badge supprimé.")

    async def retour(self, interaction, button):
        v = TicketEmojisListView(self.list_view.setup_view,
                                 guild=self.guild)
        await interaction.response.edit_message(content=None, view=v)


class TicketInactiviteView(_TicketSousVue):
    def __init__(self, setup_view):
        ia = inactivite_conf(setup_view.guild_id, getattr(setup_view, "num", 1))
        heures = ia["delai"] / 60
        heures_txt = f"{heures:g} h" if heures >= 1 else f"{ia['delai']} min"
        statut = (f"**Activé** — rappel après **{heures_txt}** sans message"
                  if ia["actif"] else "*Désactivé*")
        corps = (
            f"{statut}\n\n"
            "**Fonctionnement :**\n"
            f"• sans aucun message pendant **{heures_txt}**, le bot ping le "
            "créateur et le(s) rôle(s) du staff en charge du ticket.\n"
            "• si **toujours aucun message 24 h après** ce rappel, le "
            "ticket est fermé automatiquement (raison : *Inactivité*).\n"
            "• un nouveau message dans le ticket relance tout le cycle.\n\n"
            "**Réglage du délai :** bouton ci-dessous. Le délai de 24 h "
            "après le rappel est fixe."
        )
        super().__init__(
            setup_view, timeout=180,
            titre="Inactivité des tickets", corps=corps)
        self.add_item(_rang(
            _PBouton(self, "toggler",
                     f"Activé : {'Oui' if ia['actif'] else 'Non'}",
                     ico="check" if ia["actif"] else "cross",
                     style=discord.ButtonStyle.success if ia["actif"] else ui.GRIS),
            _PBouton(self, "regler_delai", "Délai de rappel", ico="clock",
                     style=discord.ButtonStyle.primary)))
        self.add_item(_rang(_PBouton(self, "retour", "Retour", ico="arrow_left")))

    async def toggler(self, interaction, button):
        conf_sys = get_ticket_conf(self.guild_id, self.num)
        ia = conf_sys.setdefault("inactivite", {"actif": False, "delai": DELAI_INACTIVITE_DEFAUT_MIN})
        ia["actif"] = not ia.get("actif", False)
        sauvegarder_ticket_config()
        v = TicketInactiviteView(self.setup_view)
        ia2 = inactivite_conf(self.guild_id, self.num)
        heures = ia2["delai"] / 60
        await interaction.response.edit_message(
            content=None, view=v)
        await repondre_sans_echec(
            interaction,
            (f"Système d'inactivité **{'activé' if ia2['actif'] else 'désactivé'}**"
             + (f" — rappel après {heures:g} h à suivre."
                if ia2["actif"] else ".")))

    async def regler_delai(self, interaction, button):
        await interaction.response.send_modal(TicketInactiviteModal(self))

    async def retour(self, interaction, button):
        await interaction.response.edit_message(
            content=None, view=self.setup_view.rafraichir())


class TicketInactiviteModal(discord.ui.Modal, title="Délai avant le rappel d'inactivité"):

    def __init__(self, vue):
        super().__init__()
        self.vue = vue
        ia = inactivite_conf(vue.guild_id, vue.num)
        heures = ia["delai"] / 60
        self.delai_input = discord.ui.TextInput(
            label="Délai d'inactivité (en heures, 1 à 720)",
            placeholder="24",
            default=f"{heures:g}" if heures >= 1 else "24",
            max_length=6,
            required=False
        )
        self.add_item(self.delai_input)

    async def on_submit(self, interaction: discord.Interaction):
        raw = self.delai_input.value.strip() or "24"
        try:
            heures = float(raw.replace(",", "."))
        except ValueError:
            await interaction.response.send_message(
                "Valeur invalide — entre un nombre d'heures (ex : 24).",
                ephemeral=True)
            return
        heures = min(720, max(1, heures))
        conf_sys = get_ticket_conf(self.vue.guild_id, self.vue.num)
        ia = conf_sys.setdefault("inactivite", {"actif": False, "delai": DELAI_INACTIVITE_DEFAUT_MIN})
        ia["delai"] = int(round(heures * 60))
        sauvegarder_ticket_config()
        v = TicketInactiviteView(self.vue.setup_view)
        await interaction.response.edit_message(
            content=None, view=v)
        await repondre_sans_echec(
            interaction, f"Délai de rappel : **{heures:g} h** sans message.")


class TicketSetupView(discord.ui.LayoutView):
    def __init__(self, guild_id: int, num: int = 1, user_id=None):
        super().__init__(timeout=600)
        self.guild_id = guild_id
        self.num = num if num in (1, 2, 3) else 1
        self.user_id = user_id
        self._construire()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        uid = getattr(self, "user_id", None)
        if (uid and interaction.user.id != uid) or interaction.guild_id != self.guild_id:
            try:
                await interaction.response.send_message(
                    "Ce panneau ne correspond pas à ton serveur ou à ton compte.",
                    ephemeral=True)
            except Exception:
                pass
            return False
        try:
            from cogs.permissions import acces_panneau
            ok, raison = acces_panneau(interaction, "tickets.gerer")
        except Exception:
            ok, raison = False, "Vérification des droits impossible. Accès refusé."
        if not ok:
            try:
                await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            except Exception:
                pass
            return False
        if self.num != 1:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier les options Premium.",
                    ephemeral=True)
                return False
        return True

    def rafraichir(self):
        return TicketSetupView(self.guild_id, self.num, user_id=self.user_id)

    def _section(self, emoji_nom: str, titre: str) -> discord.ui.TextDisplay:
        return discord.ui.TextDisplay(f"### {_e(emoji_nom)} {titre}")

    def _construire(self):
        conf = get_ticket_conf(self.guild_id, self.num)
        raisons_normalisees(conf)
        logs = get_ticket_conf(self.guild_id)
        conf_badges = get_badges_conf(self.guild_id)
        badges = _badges_tries(conf_badges)
        ia = inactivite_conf(self.guild_id, self.num)
        mode = conf.get("priorite_mode", "aucun")
        n_actives = sum(1 for r in conf["raisons"] if r.get("actif", True))
        heures = ia["delai"] / 60

        self.clear_items()
        logs_txt = (f"<#{logs['logs_salon_id']}>" if logs["logs_salon_id"]
                    else "non défini")
        panneau_tete = ui.panneau()
        panneau_tete.add_item(discord.ui.TextDisplay(_txt_titre(
            "Tickets — Configuration",
            f"Système **{self.num}**"
            + (" — principal" if self.num == 1 else " — Premium")
            + f"\n-# Salon de logs : {logs_txt} · "
              f"Raisons : {n_actives} active(s) / {len(conf['raisons'])}"
            + f"\n-# Priorité : {'oui' if mode != 'aucun' else 'non'} · "
              f"Badges : {len(badges)} · "
              f"Inactivité : {'oui (' + f'{heures:g} h' + ')' if ia['actif'] else 'non'}")))
        self.add_item(panneau_tete)

        self.add_item(discord.ui.Separator(
            visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(self._section("doc", "Apparence"))
        self.add_item(_rang(
            _PBouton(self, "titre_desc", "Titre & description", ico="doc",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "ajouter_image", "Image", ico="star",
                     style=discord.ButtonStyle.primary),
            _PBouton(
                self, "image_ticket",
                f"Image ticket : {'oui' if conf['image_dans_embed'] else 'non'}",
                ico="star",
                style=(discord.ButtonStyle.success if conf["image_dans_embed"]
                       else discord.ButtonStyle.secondary)),
            _PBouton(self, "couleur", "Couleur", ico="gear",
                     style=discord.ButtonStyle.primary)))

        self.add_item(discord.ui.Separator(
            visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(self._section("scroll_text", "Raisons"))
        self.add_item(_rang(
            _PBouton(self, "ajouter_raison", "Ajouter", ico="check",
                     style=discord.ButtonStyle.success),
            _PBouton(self, "modifier_raison", "Modifier", ico="gear",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "deplacer_raison", "Déplacer", ico="arrow_left"),
            _PBouton(self, "supprimer_raison", "Supprimer", ico="cross",
                     style=discord.ButtonStyle.danger)))

        self.add_item(discord.ui.Separator(
            visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(self._section("trophy", "Priorité et badges"))
        self.add_item(_rang(
            _PBouton(self, "priorite", "Priorité", ico="trophy",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "emojis_roles", "Badges de rôle", ico="heart",
                     style=discord.ButtonStyle.primary)))

        self.add_item(discord.ui.Separator(
            visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(self._section("ticket", "Gestion du panel"))
        self.add_item(_rang(
            _PBouton(self, "salon_logs", "Salon de logs", ico="file_text"),
            _PBouton(self, "inactivite", "Inactivité", ico="clock",
                     style=discord.ButtonStyle.primary),
            _PBouton(self, "deployer", "Déployer le panel", ico="check",
                     style=discord.ButtonStyle.success),
            _PBouton(self, "reinitialiser", "Réinitialiser", ico="cross",
                     style=discord.ButtonStyle.danger)))

    async def titre_desc(self, interaction, button):
        await interaction.response.send_modal(TicketTitreDescriptionModal(self))

    async def image_ticket(self, interaction, button):
        conf = get_ticket_conf(self.guild_id, self.num)
        if not conf.get("image_dans_embed") and not _ticket_image_embed_path(
                self.guild_id, self.num):
            await interaction.response.send_message(
                "Ajoute d’abord une image PNG, JPG, GIF ou WebP au panneau.",
                ephemeral=True)
            return
        conf["image_dans_embed"] = not conf.get("image_dans_embed", False)
        sauvegarder_ticket_config()
        etat = "activée" if conf["image_dans_embed"] else "désactivée"
        await interaction.response.edit_message(
            content=None, view=self.rafraichir())
        await repondre_sans_echec(
            interaction, f"L’image dans l’embed du ticket est {etat}.")

    async def ajouter_image(self, interaction, button):

        await interaction.response.send_message(
            "Envoie dans **ce salon** l'image à utiliser, dans les 60 "
            "secondes (pièce jointe, pas un lien).",
            ephemeral=True
        )

        def check(m):
            return (
                m.author.id == interaction.user.id
                and m.channel.id == interaction.channel.id
                and len(m.attachments) > 0
            )

        try:
            message = await interaction.client.wait_for("message", timeout=60, check=check)
        except asyncio.TimeoutError:
            await repondre_sans_echec(interaction, "Temps écoulé, aucune image ajoutée.")
            return

        conf = get_ticket_conf(self.guild_id, self.num)
        attachment = message.attachments[0]
        extension = os.path.splitext(attachment.filename)[1] or ".png"

        TICKET_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        chemin_fichier = TICKET_IMAGES_DIR / f"{self.guild_id}_s{self.num}{extension}"
        chemin = chemin_fichier.relative_to(ROOT).as_posix()

        ancien_chemin = conf.get("image_path")
        ancien_fichier = _ticket_image_path(ancien_chemin)
        if ancien_chemin and ancien_chemin != chemin and ancien_fichier and ancien_fichier.exists():
            try:
                ancien_fichier.unlink()
            except OSError:
                pass

        try:
            await attachment.save(chemin_fichier)
        except Exception as e:
            await repondre_sans_echec(interaction, f"Impossible d'enregistrer l'image : {message_erreur(e)}")
            return

        conf["image_path"] = chemin
        sauvegarder_ticket_config()

        try:
            await message.delete()
        except Exception:
            pass

        await repondre_sans_echec(interaction, "Image ajoutée.")

    async def couleur(self, interaction, button):
        await _edit_sans_echec(interaction, lambda: TicketCouleurView(self))

    async def ajouter_raison(self, interaction, button):
        await interaction.response.send_modal(TicketRaisonModal(self))

    async def modifier_raison(self, interaction, button):
        if not get_ticket_conf(self.guild_id, self.num)["raisons"]:
            await interaction.response.send_message("Aucune raison à modifier.", ephemeral=True)
            return
        await _edit_sans_echec(interaction, lambda: TicketModifierView(self))

    async def deplacer_raison(self, interaction, button):
        if not get_ticket_conf(self.guild_id, self.num)["raisons"]:
            await interaction.response.send_message("Aucune raison à déplacer.", ephemeral=True)
            return
        await _edit_sans_echec(interaction, lambda: TicketDeplacerFirstView(self))

    async def supprimer_raison(self, interaction, button):
        if not get_ticket_conf(self.guild_id, self.num)["raisons"]:
            await interaction.response.send_message("Aucune raison à supprimer.", ephemeral=True)
            return
        await _edit_sans_echec(interaction, lambda: TicketSuppressionView(self))

    async def priorite(self, interaction, button):
        await _edit_sans_echec(interaction, lambda: TicketPrioriteView(self))

    async def emojis_roles(self, interaction, button):
        await _edit_sans_echec(
            interaction, lambda: TicketEmojisListView(self, guild=interaction.guild))

    async def deployer(self, interaction, button):
        await _edit_sans_echec(interaction, lambda: TicketDeployView(self))

    async def salon_logs(self, interaction, button):
        await _edit_sans_echec(interaction, lambda: TicketLogsSalonView(self))

    async def inactivite(self, interaction, button):
        await _edit_sans_echec(interaction, lambda: TicketInactiviteView(self))

    async def reinitialiser(self, interaction, button):
        await _edit_sans_echec(
            interaction, lambda: TicketResetConfirmView(self))


def _duree_texte(secondes: float) -> str:
    minutes = max(0, int(secondes // 60))
    if minutes < 60:
        return f"{minutes} min"
    heures, minutes = divmod(minutes, 60)
    if heures < 48:
        return f"{heures} h {minutes:02d} min"
    return f"{heures // 24} j {heures % 24} h"


def _libelle_priorite(valeur: str) -> str:
    for code, libelle in PRIORITES:
        if code == valeur:
            return libelle
    return "Normale"


def _priorite_riche(valeur: str) -> str:
    code = valeur if valeur in PRIO_PASTILLES else "normale"
    return f"{_e(PRIO_ICONES.get(code), _pastille_priorite(code))} {_libelle_priorite(code)}".strip()


def _pastille_priorite(valeur: str) -> str:
    return PRIO_PASTILLES.get(valeur, PRIO_PASTILLES["normale"])


_COULEURS_PRIORITE = {
    "basse": ui.SUCCES,
    "normale": ui.VIOLET,
    "haute": ui.AVERTISSEMENT,
    "urgente": ui.ERREUR,
}


def confirmation_priorite(code: str) -> discord.Embed:
    code = code if code in PRIO_PASTILLES else "normale"
    return ui.embed(
        "Priorité enregistrée",
        f"{_priorite_riche(code)}\n\n"
        "La priorité du ticket a été mise à jour et le nom du salon a "
        "été ajusté automatiquement.",
        couleur=_COULEURS_PRIORITE.get(code, ui.VIOLET),
    )


def _nom_base_ticket(data: dict, salon=None) -> str:
    base = (data.get("nom_base") or "").strip()
    if base:
        return base
    nom = ""
    try:
        nom = (salon.name if salon else "") or ""
    except Exception:
        pass
    parties = re.split(r"\s*[·・]\s*", nom, maxsplit=1)
    base = parties[1].strip() if len(parties) == 2 else nom.strip()
    return base[:90] or "ticket"


def _nom_base_ticket_unique(guild_id: int) -> str:
    existants = {
        str(data.get("nom_base") or "")
        for data in tickets_data.values()
        if isinstance(data, dict) and data.get("guild_id") == guild_id
    }
    for _ in range(20):
        nom = f"support-{generer_code_ticket()}"
        if nom not in existants:
            return nom
    return f"support-{uuid.uuid4().hex[:6]}"


def _prefixe_nom_ticket(data: dict, priorite: str | None = None) -> str:
    prio = priorite if priorite in PRIO_PASTILLES else (data.get("priorite") or "normale")
    if prio == "normale":
        return EMOJI_TICKET_SALON
    return f"{PRIO_PASTILLES.get(prio, PRIO_PASTILLES['normale'])}{EMOJI_TICKET_SALON}"


async def renommer_salon_priorite(salon, data: dict) -> bool:
    try:
        if not isinstance(salon, discord.TextChannel):
            return False
        suffix_badges = emojis_badges_nom(data.get("badges"))
        nouveau = f"{_prefixe_nom_ticket(data)}{suffix_badges}・{_nom_base_ticket(data, salon)}"[:100]
        if salon.name == nouveau:
            return False
        await salon.edit(name=nouveau, reason="Priorité du ticket")
        return True
    except (discord.Forbidden, discord.NotFound, discord.HTTPException) as e:
        print(f"⚠️ Ticket : renommage impossible ({e})")
        return False
    except Exception as e:
        print(f"⚠️ Ticket : renommage impossible ({e})")
        return False


def _texte_attente(data: dict) -> str:
    maintenant = discord.utils.utcnow().timestamp()
    if data.get("repondu_le"):
        return f"Première réponse en {_duree_texte(data['repondu_le'] - data.get('created_at', maintenant))}"
    if data.get("created_at"):
        return f"En attente depuis {_duree_texte(maintenant - data['created_at'])}"
    return "?"


def build_ticket_embed(raison: dict, createur: discord.Member, assigne_id=None,
                       data: dict = None, guild=None):
    guild = guild or getattr(createur, "guild", None)
    if guild is None and _CLIENT is not None and data:
        try:
            guild = _CLIENT.get_guild(int(data.get("guild_id") or 0))
        except (TypeError, ValueError):
            guild = None
    num = (data or {}).get("systeme", 1)
    conf = get_ticket_conf(guild.id if guild else 0, num)

    if createur is not None:
        accueil = f"Bienvenue sur votre ticket {createur.mention} !"
        auteur = createur.name
    else:
        accueil = "Bienvenue sur ce ticket !"
        auteur = getattr(guild, "name", "Ticket")
    description = (
        f"{accueil}\n\n"
        "Cette embed permet au modérateur de gérer votre ticket. "
        "Ci-dessous, vous pouvez toutefois fermer votre ticket via le "
        "menu déroulant.\n\n"
        "Décrivez votre demande le plus précisément possible : un membre du "
        "staff vous répond dès que possible."
    )
    texte_ouverture = ui.habiller(conf.get("texte_ouverture"))
    if texte_ouverture:
        description = f"{description}\n\n{texte_ouverture}"

    embed = ui.embed(
        None,
        description,
        couleur=_couleur_panneau(conf),
        brut=True,
    )
    embed.set_author(name=f"[+] Ticket - {auteur} [+]")

    filename = data.get("image_embed_filename") if data else None
    if data and data.get("image_dans_embed") and filename:
        if Path(filename).name == filename:
            embed.set_image(url=f"attachment://{filename}")

    if data:
        raison_nom = (raison or {}).get("nom") or data.get("raison_nom")
        if raison_nom:
            embed.add_field(name=ui.champ("Raison"),
                            value=str(raison_nom)[:1024], inline=True)
        embed.add_field(name=ui.champ("Priorité"),
                        value=_priorite_riche(data.get("priorite", "normale")),
                        inline=True)
        if data.get("demande"):
            embed.add_field(name=ui.champ("Demande"),
                            value=str(data["demande"])[:1024], inline=False)
    badges_txt = texte_badges((data or {}).get("badges") or [])
    if badges_txt:
        embed.add_field(name=ui.champ("Badges"), value=badges_txt, inline=False)
    if assigne_id and guild is not None:
        membre = guild.get_member(int(assigne_id))
        embed.set_footer(text=f"Pris en charge par "
                              f"{membre.display_name if membre else assigne_id}")

    return embed


def _ticket_image_embed_path(guild_id: int, num: int = 1,
                             *, require_enabled: bool = False) -> Path | None:
    conf = get_ticket_conf(guild_id, num)
    if require_enabled and not conf.get("image_dans_embed"):
        return None
    image_path = _ticket_image_path(conf.get("image_path"))
    if (image_path is None or not image_path.is_file()
            or image_path.suffix.lower() not in {
                ".png", ".jpg", ".jpeg", ".gif", ".webp"}):
        return None
    return image_path


def build_ticket_embed_image_file(guild_id: int, num: int = 1):
    image_path = _ticket_image_embed_path(
        guild_id, num, require_enabled=True)
    return discord.File(image_path, filename=image_path.name) if image_path else None


class SelectActionsTicket(discord.ui.DynamicItem[discord.ui.Select],
                          template=r"ticket_actions_select"):
    def __init__(self):
        super().__init__(discord.ui.Select(
            placeholder="Gérer le ticket",
            custom_id="ticket_actions_select",
            options=[discord.SelectOption(label=label, value=value,
                                          emoji=_icone_sur(ico))
                     for value, label, ico in TICKET_MENU_ACTIONS]))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await ticket_action_callback(interaction)


class BoutonFermerTicket(discord.ui.DynamicItem[discord.ui.Button],
                         template=r"ticket_supprimer"):
    def __init__(self):
        super().__init__(discord.ui.Button(
            label="Supprimer le ticket",
            emoji=_icone_sur("lock"),
            style=discord.ButtonStyle.danger,
            custom_id="ticket_supprimer"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await ticket_supprimer_callback(interaction)


class SelectStaffTicket(discord.ui.DynamicItem[discord.ui.Select],
                        template=r"ticket_staff_select"):
    def __init__(self):
        super().__init__(discord.ui.Select(
            placeholder="Actions staff",
            custom_id="ticket_staff_select",
            options=[discord.SelectOption(label=label, value=value,
                                          emoji=_icone_sur(ico))
                     for value, label, ico in TICKET_STAFF_ACTIONS]))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await ticket_action_callback(interaction)


class BoutonCloseOuiTicket(discord.ui.DynamicItem[discord.ui.Button],
                           template=r"ticket_close_yes"):
    def __init__(self):
        super().__init__(discord.ui.Button(
            label="Oui, fermer",
            emoji=_icone_sur("check"),
            style=discord.ButtonStyle.danger,
            custom_id="ticket_close_yes"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await ticket_close_yes_callback(interaction)


class BoutonCloseNonTicket(discord.ui.DynamicItem[discord.ui.Button],
                           template=r"ticket_close_no"):
    def __init__(self):
        super().__init__(discord.ui.Button(
            label="Non",
            emoji=_icone_sur("cross"),
            style=discord.ButtonStyle.gray,
            custom_id="ticket_close_no"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await ticket_close_no_callback(interaction)


_PRIORITES_APRES = {
    "basse": discord.ButtonStyle.gray,
    "normale": discord.ButtonStyle.blurple,
    "haute": discord.ButtonStyle.green,
    "urgente": discord.ButtonStyle.red,
}


class BoutonPrioriteApres(discord.ui.DynamicItem[discord.ui.Button],
                          template=r"ticket_apres_prio:(?P<code>basse|normale|haute|urgente)"):
    def __init__(self, code: str):
        code = code if code in PRIO_PASTILLES else "normale"
        self.code = code
        super().__init__(discord.ui.Button(
            label=_label_prio(code),
            emoji=_icone_sur(PRIO_ICONES.get(code)),
            style=_PRIORITES_APRES.get(code, discord.ButtonStyle.gray),
            custom_id=f"ticket_apres_prio:{code}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["code"])

    async def callback(self, interaction: discord.Interaction):
        await traiter_priorite_apres(interaction, self.code)


def build_ticket_apres_priorite_view() -> discord.ui.View:
    vue = discord.ui.View(timeout=None)
    for code, _libelle in PRIORITES:
        vue.add_item(BoutonPrioriteApres(code))
    return vue


def build_ticket_action_view() -> discord.ui.View:
    vue = discord.ui.View(timeout=None)
    vue.add_item(SelectActionsTicket())
    vue.add_item(BoutonFermerTicket())
    return vue


def build_ticket_close_confirm_view() -> discord.ui.View:
    vue = discord.ui.View(timeout=None)
    vue.add_item(BoutonCloseOuiTicket())
    vue.add_item(BoutonCloseNonTicket())
    return vue


def build_ticket_staff_view() -> discord.ui.View:
    vue = discord.ui.View(timeout=None)
    vue.add_item(SelectStaffTicket())
    return vue


def _info_panel_de(message) -> tuple:
    try:
        for row in message.components:
            for item in getattr(row, "children", []) or []:
                cid = getattr(item, "custom_id", "")
                if cid and cid.startswith("ticket_panel_select"):
                    return True, numero_du_custom_id(cid)
    except Exception:
        pass
    try:
        texte = str(message.components)
        m = _RE_CID_BTN_PANEL.search(texte)
        if m:
            return True, int(m.group("num"))
        m = _RE_CID_OUVRIR_PANEL.search(texte)
        if m:
            return True, int(m.group("num"))
    except Exception:
        pass
    return False, None


def _message_est_v2(message) -> bool:
    try:
        composants = message.components
        if not composants:
            return False
        premier = composants[0]
        return premier.__class__.__name__ in ("Container", "V2Container")
    except Exception:
        return False


async def reset_panel_select(interaction: discord.Interaction, guild_id: int, num: int = 1):
    est_panel, num_reel = _info_panel_de(interaction.message)

    if not est_panel:
        return

    if num_reel is not None:
        num = num_reel

    conf = get_ticket_conf(guild_id, num)
    raisons_normalisees(conf)
    actives = [r for r in conf["raisons"] if r.get("actif", True)]

    if _message_est_v2(interaction.message):
        urls = {}
        for att in getattr(interaction.message, "attachments", []) or []:
            try:
                urls[att.filename] = att.url
            except Exception:
                pass
        try:
            await interaction.message.edit(
                view=build_ticket_panel_v2(guild_id, num, actives=actives,
                                           image_urls=urls))
        except discord.HTTPException as e:
            if "emoji" not in str(e).lower():
                print(f"⚠️ Impossible de réinitialiser le panel : {e}")
                return
            try:
                await interaction.message.edit(
                    view=build_ticket_panel_v2(guild_id, num, actives=actives,
                                               sans_emojis=True,
                                               image_urls=urls))
                print("⚠️ Tickets : panel réaffiché sans emojis (emoji de raison invalide)")
            except Exception as e2:
                print(f"⚠️ Impossible de réinitialiser le panel : {e2}")
        return

    options = [
        discord.SelectOption(
            label=r["nom"][:100],
            value=r["id"],
            description=(r["description"] or "")[:100] or None,
            emoji=emoji_pour_raison(r.get("emoji"))
        )
        for r in actives
    ]

    try:
        await interaction.message.edit(view=build_ticket_panel_view(
            options=options or None, num=num, guild_id=guild_id
        ))
    except discord.HTTPException as e:
        if "emoji" in str(e).lower():
            try:
                await interaction.message.edit(view=build_ticket_panel_view(
                    options=[discord.SelectOption(
                                 label=r["nom"][:100],
                                 value=r["id"],
                                 description=(r["description"] or "")[:100] or None,
                             )
                             for r in actives] or None,
                    num=num, guild_id=guild_id, sans_emojis=True))
                print("⚠️ Tickets : menu du panel réaffiché sans emojis (emoji de raison invalide)")
            except Exception as e2:
                print(f"⚠️ Impossible de réinitialiser le menu du panel : {e2}")
        else:
            print(f"⚠️ Impossible de réinitialiser le menu du panel : {e}")


async def ouvrir_ticket(interaction: discord.Interaction, raison_id: str,
                        priorite: str | None = None, num: int = 1,
                        requester=None, request_text=""):

    guild = interaction.guild
    demandeur = requester or interaction.user
    if guild is None:
        await interaction.response.send_message(
            "Cette action doit être effectuée dans un serveur.", ephemeral=True)
        return

    conf_systeme = get_ticket_conf(guild.id, num)
    if not ticket_config.get(str(guild.id), {}).get("actif", True) or not conf_systeme.get("actif", True):
        await interaction.response.send_message("Tickets momentanement desactives.", ephemeral=True)
        return
    if (conf_systeme.get("priorite_mode") == "avant"
            and priorite not in PRIO_PASTILLES):
        await interaction.response.send_message(
            embed=ui.embed("Priorité du ticket",
                           "Choisis une priorité avant la création du salon.",
                           sous_titre="Tickets"),
            view=TicketOuverturePrioriteView(raison_id, num=num),
            ephemeral=True)
        await reset_panel_select(interaction, guild.id, num)
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    raison = get_raison(guild.id, raison_id, num)

    if not raison:
        await interaction.followup.send("Cette raison n'existe plus.", ephemeral=True)
        await reset_panel_select(interaction, guild.id, num)
        return

    if priorite not in PRIO_PASTILLES:
        priorite = "normale"

    for chan_id, data in tickets_data.items():
        if not isinstance(data, dict):
            continue
        if (
            data.get("guild_id") == guild.id
            and data.get("createur_id") == demandeur.id
            and data.get("raison_id") == raison_id
        ):
            salon_existant = guild.get_channel(int(chan_id))
            if salon_existant:
                await interaction.followup.send(
                    f"Vous avez déjà un ticket ouvert pour cette raison : {salon_existant.mention}",
                    ephemeral=True
                )
                await reset_panel_select(interaction, guild.id, num)
                return

    categorie = guild.get_channel(raison["categorie_id"])
    roles_staff = roles_staff_de(guild, raison=raison)
    roles_generaux = [
        *roles_generaux_ticket_de(guild, "moderator_role_ids"),
        *roles_generaux_ticket_de(guild, "extra_role_ids"),
    ]
    roles_acces_raison = []
    for role_id in raison.get("access_role_ids") or []:
        try:
            role_obj = guild.get_role(int(role_id))
        except (TypeError, ValueError):
            continue
        if role_obj is not None:
            roles_acces_raison.append(role_obj)
    role = roles_staff[0] if roles_staff else None

    if not isinstance(categorie, discord.CategoryChannel):
        await interaction.followup.send(
            "La catégorie configurée pour cette raison est introuvable.",
            ephemeral=True
        )
        await reset_panel_select(interaction, guild.id, num)
        return

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        demandeur: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True
        ),
        guild.me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, manage_channels=True
        ),
    }

    for role_staff in roles_staff:
        overwrites[role_staff] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True
        )
    for role in [*roles_generaux, *roles_acces_raison]:
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
        )

    nom_base = _nom_base_ticket_unique(guild.id)

    badges = []
    try:
        badges = calculer_badges(guild, demandeur)
    except Exception:
        badges = []
    suffix_badges = emojis_badges_nom(badges)

    premium_support = _est_serveur_support(guild.id)
    try:
        from cogs.premium import est_premium_personne as _est_premium_personne
        premium_support = premium_support and bool(_est_premium_personne(demandeur.id))
    except Exception:
        premium_support = False

    prefixe = _prefixe_nom_ticket({"priorite": priorite})
    nom_salon = f"{prefixe}{suffix_badges}・{nom_base}"[:100]

    try:
        salon = await guild.create_text_channel(
            name=nom_salon,
            category=categorie,
            overwrites=overwrites,
            reason=f"Ticket ouvert par {demandeur}"
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "Permissions insuffisantes pour créer le salon du ticket "
            "(le bot a besoin de Gérer les salons).",
            ephemeral=True
        )
        await reset_panel_select(interaction, guild.id, num)
        return
    except discord.HTTPException as e:
        await interaction.followup.send(
            f"Impossible de créer le salon du ticket : `{message_erreur(e)}`",
            ephemeral=True
        )
        await reset_panel_select(interaction, guild.id, num)
        return

    image_file = build_ticket_embed_image_file(guild.id, num)
    ticket_data = {
        "systeme": num,
        "badges": badges,
        "priorite": priorite,
        "created_at": discord.utils.utcnow().timestamp(),
        "repondu_le": None,
        "image_dans_embed": image_file is not None,
        "image_embed_filename": image_file.filename if image_file else None,
        "demande": (request_text or "").strip()[:1000] or None,
    }
    embed = build_ticket_embed(raison, demandeur, data=ticket_data)

    try:
        options_envoi = {
            "embed": embed,
            "view": build_ticket_action_view(),
            "allowed_mentions": discord.AllowedMentions.none(),
        }
        if image_file:
            options_envoi["file"] = image_file
        message = await salon.send(**options_envoi)
        try:
            await message.pin(reason="Ticket ouvert")
        except (discord.Forbidden, discord.HTTPException):
            pass
    except (discord.Forbidden, discord.HTTPException) as e:
        try:
            await salon.delete(reason="Ticket : premier message impossible, nettoyage")
        except Exception:
            pass
        try:
            await interaction.followup.send(
                f"Impossible d'écrire dans le salon du ticket : `{message_erreur(e)}`",
                ephemeral=True
            )
        except Exception:
            pass
        await reset_panel_select(interaction, guild.id, num)
        return

    tickets_data[str(salon.id)] = {
        "guild_id": guild.id,
        "session_id": uuid.uuid4().hex,
        "raison_id": raison_id,
        "raison_nom": raison["nom"],
        "role_id": (raison.get("role_id") if raison.get("role_id")
                    else (raison["role_ids"][0] if raison.get("role_ids") else None)),
        "role_ids": (raison.get("role_ids") or
                     ([raison["role_id"]] if raison.get("role_id") else [])),
        "access_role_ids": list(raison.get("access_role_ids") or []),
        "createur_id": demandeur.id,
        "assigne_id": None,
        "message_id": message.id,
        "created_at": discord.utils.utcnow().timestamp(),
        "dernier_message": discord.utils.utcnow().timestamp(),
        "inactivite_ping_le": None,
        "priorite": priorite,
        "nom_base": nom_base,
        "repondu_le": None,
        "transferts": [],
        "badges": badges,
        "systeme": num,
        "image_dans_embed": ticket_data["image_dans_embed"],
        "image_embed_filename": ticket_data["image_embed_filename"],
        "premium": premium_support,
    }

    sauvegarder_tickets()

    log_embed = ui.embed("Nouveau ticket ouvert", couleur=ui.VIOLET_LUMINEUX if premium_support else ui.SUCCES)
    log_embed.add_field(name=ui.champ("Raison"), value=raison["nom"], inline=True)
    log_embed.add_field(name=ui.champ("Ouvert par"), value=demandeur.mention, inline=True)
    log_embed.add_field(name=ui.champ("Salon"), value=salon.mention, inline=True)
    log_embed.add_field(name=ui.champ("Priorité"), value=_priorite_riche(priorite), inline=True)
    badges_txt = texte_badges(badges)
    if badges_txt:
        log_embed.add_field(name=ui.champ("Badges"), value=badges_txt, inline=False)
    if premium_support:
        log_embed.add_field(
            name="💜 Premium",
            value="**Ticket prioritaire** — membre Premium MonBot, à traiter en premier",
            inline=False)

    await log_ticket_event(guild, log_embed)

    mode = get_ticket_conf(guild.id, num).get("priorite_mode", "aucun")
    if mode == "apres":
        try:
            await salon.send(
                content=demandeur.mention,
                embed=ui.embed("Priorité du ticket",
                               f"{demandeur.mention} Quelle est la priorité de ton ticket ?",
                               sous_titre="Tickets"),
                view=build_ticket_apres_priorite_view(),
                allowed_mentions=discord.AllowedMentions(users=True))
        except (discord.Forbidden, discord.HTTPException):
            pass
        await interaction.followup.send(f"Ticket créé : {salon.mention}", ephemeral=True)
    else:
        await interaction.followup.send(f"Ticket créé : {salon.mention}", ephemeral=True)

    await reset_panel_select(interaction, guild.id, num)


async def traiter_priorite_apres(interaction: discord.Interaction, code: str):
    data = tickets_data.get(str(interaction.channel.id))
    if not data:
        await interaction.response.send_message(
            "Ce salon n'est pas (ou plus) un ticket.", ephemeral=True)
        return
    if interaction.user.id != data.get("createur_id"):
        await interaction.response.send_message(
            "Seul le créateur du ticket choisit ici (staff : "
            "« Redéfinir la priorité »).", ephemeral=True)
        return
    num = data.get("systeme", 1)
    mode = get_ticket_conf(data.get("guild_id"), num).get("priorite_mode", "aucun")
    if mode != "apres":
        await interaction.response.send_message(
            "Le choix de priorité « après ouverture » n'est plus actif "
            "pour ce système (staff : /config → Tickets → Priorité).",
            ephemeral=True)
        return
    data["priorite"] = code
    sauvegarder_tickets()
    await interaction.response.edit_message(
        content=None, embed=confirmation_priorite(code), view=None)
    channel = interaction.channel
    await renommer_salon_priorite(channel, data)
    await _rafraichir_embed_ticket(channel, data)
    log_embed = ui.embed("Priorité définie", couleur=ui.VIOLET)
    log_embed.add_field(name=ui.champ("Salon"), value=channel.mention, inline=True)
    log_embed.add_field(name=ui.champ("Priorité"), value=_priorite_riche(code), inline=True)
    log_embed.add_field(name=ui.champ("Par"), value=interaction.user.mention, inline=True)
    await log_ticket_event(interaction.guild, log_embed)


def est_staff_du_ticket(interaction: discord.Interaction, data: dict) -> bool:

    if interaction.user.guild_permissions.administrator:
        return True

    ids = list(data.get("role_ids") or [])
    ids.extend(data.get("access_role_ids") or [])
    if data.get("role_id") and data["role_id"] not in ids:
        ids.append(data["role_id"])
    try:
        racine = ticket_config.get(str(interaction.guild.id), {})
        if isinstance(racine, dict):
            ids.extend(racine.get("moderator_role_ids") or [])
            ids.extend(racine.get("extra_role_ids") or [])
    except Exception:
        pass
    user_roles = getattr(interaction.user, "roles", [])
    for rid in ids:
        try:
            rid = int(rid)
        except (TypeError, ValueError):
            continue
        role = interaction.guild.get_role(rid)
        if role is not None and role in user_roles:
            return True

    return False


async def _rafraichir_embed_ticket(channel, data: dict):
    try:
        guild = getattr(channel, "guild", None)
        raison = (trouver_raison(data.get("guild_id"), data.get("raison_id"))[1]
                  or {"nom": data.get("raison_nom") or "Ticket"})
        createur = None
        if guild is not None and data.get("createur_id"):
            try:
                createur = guild.get_member(int(data["createur_id"]))
            except (TypeError, ValueError):
                createur = None
        vue = build_ticket_action_view()
        message = None
        if data.get("message_id"):
            try:
                message = await channel.fetch_message(int(data["message_id"]))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException,
                    TypeError, ValueError):
                message = None
        if message is not None:
            embed = build_ticket_embed(
                raison, createur, data.get("assigne_id"), data, guild=guild)
            await message.edit(embed=embed, view=vue)
            return
        guild_id = data.get("guild_id") or getattr(guild, "id", 0)
        image_file = build_ticket_embed_image_file(guild_id, data.get("systeme", 1))
        donnees = dict(data)
        if image_file is None:
            donnees["image_dans_embed"] = False
            donnees["image_embed_filename"] = None
        embed = build_ticket_embed(
            raison, createur, data.get("assigne_id"), donnees, guild=guild)
        options = {
            "embed": embed,
            "view": vue,
            "allowed_mentions": discord.AllowedMentions.none(),
        }
        if image_file is not None:
            options["file"] = image_file
        message = await channel.send(**options)
        data["message_id"] = message.id
        data["image_dans_embed"] = image_file is not None
        data["image_embed_filename"] = image_file.filename if image_file else None
        sauvegarder_tickets()
        try:
            await message.pin(reason="Ticket ouvert")
        except (discord.Forbidden, discord.HTTPException):
            pass
    except Exception as exc:
        print(f"⚠️ Ticket : actualisation de l'embed impossible : {exc}")


class TicketTransfertSelect(discord.ui.UserSelect):

    def __init__(self):
        super().__init__(
            placeholder="Transférer à...", min_values=1, max_values=1,
            custom_id="ticket_transfert_select")

    async def callback(self, interaction: discord.Interaction):

        data = tickets_data.get(str(interaction.channel.id))

        if not data:
            await interaction.response.send_message("Ce salon n'est plus un ticket.", ephemeral=True)
            return

        cible = self.values[0]

        if cible.bot:
            await interaction.response.send_message("On ne transfère pas à un bot.", ephemeral=True)
            return

        if not isinstance(cible, discord.Member):
            await interaction.response.send_message(
                "Cette personne n'est plus sur le serveur.", ephemeral=True)
            return

        if cible.id == data.get("assigne_id"):
            await interaction.response.send_message("Ce ticket lui est déjà assigné.", ephemeral=True)
            return

        if not cible.guild_permissions.administrator:
            droits = [r for r in roles_staff_de(interaction.guild, data=data)
                      if r in getattr(cible, "roles", [])]
            if not droits:
                await interaction.response.send_message(
                    "Cette personne ne fait pas partie du staff de ce ticket.", ephemeral=True)
                return

        precedent = data.get("assigne_id")
        data["assigne_id"] = cible.id
        data.setdefault("transferts", []).append({
            "de": precedent, "vers": cible.id,
            "par": interaction.user.id, "le": discord.utils.utcnow().timestamp(),
        })
        sauvegarder_tickets()
        await interaction.response.send_message(
            f"Ticket transféré à {cible.mention}.", ephemeral=True)
        await _rafraichir_embed_ticket(interaction.channel, data)
        try:
            await interaction.channel.send(
                f"🔁 Ticket transféré à {cible.mention} par {interaction.user.mention}.")
        except (discord.Forbidden, discord.HTTPException):
            pass

        log_embed = ui.embed("Ticket transféré", couleur=ui.VIOLET)
        log_embed.add_field(name=ui.champ("Salon"), value=interaction.channel.mention, inline=True)
        log_embed.add_field(name=ui.champ("Vers"), value=cible.mention, inline=True)
        log_embed.add_field(name=ui.champ("Par"), value=interaction.user.mention, inline=True)
        await log_ticket_event(interaction.guild, log_embed)


class SelectTransfertTicket(discord.ui.DynamicItem[discord.ui.UserSelect],
                            template=r"ticket_transfert_select"):
    def __init__(self):
        super().__init__(TicketTransfertSelect())

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()


class TicketPrioriteSelect(discord.ui.Select):

    def __init__(self):
        super().__init__(
            placeholder="Priorité...",
            options=_options_priorite(),
            min_values=1, max_values=1,
            custom_id="ticket_priorite_select",
        )

    async def callback(self, interaction: discord.Interaction):

        data = tickets_data.get(str(interaction.channel.id))

        if not data:
            await interaction.response.send_message("Ce salon n'est plus un ticket.", ephemeral=True)
            return

        data["priorite"] = self.values[0]
        sauvegarder_tickets()
        await interaction.response.send_message(
            embed=confirmation_priorite(data["priorite"]), ephemeral=True)
        await renommer_salon_priorite(interaction.channel, data)
        await _rafraichir_embed_ticket(interaction.channel, data)

        log_embed = ui.embed("Priorité modifiée", couleur=ui.VIOLET)
        log_embed.add_field(name=ui.champ("Salon"), value=interaction.channel.mention, inline=True)
        log_embed.add_field(name=ui.champ("Priorité"), value=_priorite_riche(data["priorite"]), inline=True)
        log_embed.add_field(name=ui.champ("Par"), value=interaction.user.mention, inline=True)
        await log_ticket_event(interaction.guild, log_embed)


def sauvegarder_archives():
    sauvegarder_json(TICKETS_ARCHIVES_FILE, tickets_archives)


def _archives_guild(guild_id: int) -> list:
    archives = tickets_archives.setdefault(str(guild_id), [])
    if not isinstance(archives, list):
        archives = []
        tickets_archives[str(guild_id)] = archives
    return archives


def _migrer_archives_legace():
    migrees = [k for k in list(tickets_data) if isinstance(k, str) and k.startswith("archives_")]
    for cle in migrees:
        try:
            gid = cle.split("archives_", 1)[1]
            anciennes = tickets_data.pop(cle)
            if isinstance(anciennes, list) and anciennes:
                dest = tickets_archives.setdefault(gid, [])
                if not isinstance(dest, list):
                    dest = []
                    tickets_archives[gid] = dest
                vus = {(a.get("ferme_le"), a.get("createur")) for a in dest if isinstance(a, dict)}
                for a in anciennes:
                    if isinstance(a, dict) and (a.get("ferme_le"), a.get("createur")) not in vus:
                        dest.append(a)
                        vus.add((a.get("ferme_le"), a.get("createur")))
                del dest[:-MAX_ARCHIVES]
        except Exception:
            pass
    if migrees:
        sauvegarder_tickets()
        sauvegarder_archives()


_migrer_archives_legace()


def archiver_ticket(data: dict, ferme_le: float, ferme_par=None, raison_fermeture=None):
    try:
        archives = _archives_guild(data.get("guild_id"))
        archives.append({
            "createur": data.get("createur_id"),
            "assigne": data.get("assigne_id"),
            "raison": data.get("raison_nom"),
            "priorite": data.get("priorite", "normale"),
            "ouvert_le": data.get("created_at"),
            "repondu_le": data.get("repondu_le"),
            "ferme_le": ferme_le,
            "transferts": len(data.get("transferts") or []),
            "ferme_par": ferme_par,
            "raison_fermeture": raison_fermeture,
            "badges": [b for b in (data.get("badges") or [])
                       if isinstance(b, dict)][:5],
        })
        del archives[:-MAX_ARCHIVES]
        sauvegarder_archives()
    except Exception:
        pass


def build_stats_embed(guild: discord.Guild, jours: int) -> discord.Embed:
    maintenant = discord.utils.utcnow().timestamp()
    archives = [a for a in _archives_guild(guild.id)
                if isinstance(a, dict)
                and (jours <= 0 or (a.get("ferme_le") or 0) >= maintenant - jours * 86400)]

    embed = ui.embed(
        f"Statistiques staff — {'7 derniers jours' if jours == 7 else '30 derniers jours' if jours == 30 else 'toute la période'}",
        couleur=ui.VIOLET,
    )
    if not archives:
        embed.description = "Aucun ticket fermé sur cette période."
        return embed

    durees = [(a["ferme_le"] - a["ouvert_le"]) for a in archives
              if a.get("ferme_le") and a.get("ouvert_le")]
    delais = [(a["repondu_le"] - a["ouvert_le"]) for a in archives
              if a.get("repondu_le") and a.get("ouvert_le")]

    embed.add_field(name=ui.champ("Tickets fermés"), value=str(len(archives)), inline=True)
    embed.add_field(name=ui.champ("Durée moyenne"),
                    value=_duree_texte(sum(durees) / len(durees)) if durees else "?",
                    inline=True)
    embed.add_field(name=ui.champ("Première réponse (moy.)"),
                    value=_duree_texte(sum(delais) / len(delais)) if delais else "?",
                    inline=True)

    par_staff = {}
    for a in archives:
        if a.get("assigne"):
            par_staff.setdefault(a["assigne"], {"n": 0, "delais": []})
            par_staff[a["assigne"]]["n"] += 1
            if a.get("repondu_le") and a.get("ouvert_le"):
                par_staff[a["assigne"]]["delais"].append(a["repondu_le"] - a["ouvert_le"])

    lignes = []
    for uid, infos in sorted(par_staff.items(), key=lambda kv: -kv[1]["n"])[:10]:
        membre = guild.get_member(uid)
        nom = membre.mention if membre else f"`{uid}`"
        delai = (_duree_texte(sum(infos["delais"]) / len(infos["delais"]))
                 if infos["delais"] else "?")
        lignes.append(f"• {nom} — {infos['n']} traité(s), réponse en {delai}")
    embed.add_field(name=ui.champ("Activité du staff"), value="\n".join(lignes) or "?", inline=False)
    return embed


class SelectPrioriteTicket(discord.ui.DynamicItem[discord.ui.Select],
                           template=r"ticket_priorite_select"):
    def __init__(self):
        super().__init__(TicketPrioriteSelect())

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()


class TicketStatsPeriodeSelect(discord.ui.Select):

    def __init__(self, jours=None):
        super().__init__(
            placeholder="Période...",
            custom_id="ticket_stats_periode",
            options=[
                discord.SelectOption(label=label, value=str(code),
                                     default=(str(code) == str(jours)))
                for code, label in PERIODES_STATS
            ],
            min_values=1, max_values=1, row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        jours = int(self.values[0])
        await interaction.response.edit_message(
            embed=build_stats_embed(interaction.guild, jours),
            view=TicketStatsView(interaction.guild_id, jours))


class SelectStatsPeriodeTicket(discord.ui.DynamicItem[discord.ui.Select],
                              template=r"ticket_stats_periode"):
    def __init__(self, jours=None):
        super().__init__(TicketStatsPeriodeSelect(jours))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()


class BoutonFermerStats(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Fermer", emoji=_icone_sur("cross"),
            style=discord.ButtonStyle.gray, row=1,
            custom_id="ticket_stats_fermer")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=None)


class BoutonStatsFermer(discord.ui.DynamicItem[discord.ui.Button],
                        template=r"ticket_stats_fermer"):
    def __init__(self):
        super().__init__(BoutonFermerStats())

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()


class TicketStatsView(discord.ui.View):

    def __init__(self, guild_id: int, jours=None):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.add_item(SelectStatsPeriodeTicket(jours))
        self.add_item(BoutonStatsFermer())


async def _envoyer_transcript_prive(channel, data: dict, donnees: bytes) -> None:
    destinataires = _membres_du_ticket(channel)
    vus = {membre.id for membre in destinataires}
    try:
        createur = channel.guild.get_member(int(data.get("createur_id")))
    except (TypeError, ValueError):
        createur = None
    if createur is not None and createur.id not in vus:
        destinataires.append(createur)

    embed = ui.embed(
        "Ticket fermé",
        f"Votre ticket **#{channel.name}** a été fermé.\n"
        "La conversation complète est en pièce jointe.",
        couleur=ui.VIOLET,
    )
    for membre in destinataires:
        try:
            await membre.send(embed=embed, file=_fichier_transcript(donnees, channel))
        except Exception:
            continue


async def fermer_ticket(channel: discord.TextChannel, closed_by: discord.Member = None,
                        raison: str = None, auto: bool = False):
    data = tickets_data.get(str(channel.id))
    ferme_le = discord.utils.utcnow().timestamp()

    donnees_transcript = None
    try:
        if await _ticket_a_discussion(channel, data):
            donnees_transcript = await build_transcript_bytes(channel)
    except Exception as e:
        donnees_transcript = None
        print(f"⚠️ Impossible de générer le transcript : {e}")

    if data:

        createur = channel.guild.get_member(data["createur_id"])

        duree_txt = "?"
        ouvert_le = data.get("created_at")
        if ouvert_le:
            duree_txt = _duree_texte(ferme_le - ouvert_le)

        fermé_par_txt = ("Automatique" if auto
                         else (closed_by.mention if closed_by else "Automatique"))
        log_embed = ui.embed("Ticket fermé", couleur=ui.ERREUR)
        log_embed.add_field(name=ui.champ("Raison"), value=data.get("raison_nom", "?"), inline=True)
        log_embed.add_field(name=ui.champ("Ouvert par"), value=createur.mention if createur else "?", inline=True)
        log_embed.add_field(name=ui.champ("Fermé par"), value=fermé_par_txt, inline=True)
        log_embed.add_field(name=ui.champ("Durée"), value=duree_txt, inline=True)
        log_embed.add_field(name=ui.champ("Priorité"), value=_priorite_riche(data.get("priorite", "normale")), inline=True)
        log_embed.add_field(name=ui.champ("Salon"), value=f"#{channel.name}", inline=True)
        if raison or auto:
            log_embed.add_field(
                name=ui.champ("Raison de fermeture"),
                value=(raison or "").strip()[:500] or "Inactivité",
                inline=False)
        badges_txt = texte_badges(data.get("badges") or [])
        if badges_txt:
            log_embed.add_field(name=ui.champ("Badges"), value=badges_txt, inline=False)

        fichier_log = (_fichier_transcript(donnees_transcript, channel)
                       if donnees_transcript else None)
        await log_ticket_event(channel.guild, log_embed, file=fichier_log)

        archiver_ticket(data, ferme_le,
                        ferme_par=(closed_by.id if closed_by else None),
                        raison_fermeture=(raison or "").strip()[:500] or ("Inactivité" if auto else None))

    if data:
        supprimer_instantane_ticket(data)
    tickets_data.pop(str(channel.id), None)
    sauvegarder_tickets()

    if donnees_transcript and data:
        await _envoyer_transcript_prive(channel, data, donnees_transcript)

    try:
        texte_fermeture = None
        try:
            conf_sys = get_ticket_conf(channel.guild.id, data.get("systeme", 1)) if data else None
            texte_fermeture = conf_sys.get("texte_fermeture") if conf_sys else None
        except Exception:
            texte_fermeture = None
        message_au_revoir = ui.habiller(texte_fermeture or
                                        "Ce ticket va être fermé dans 5 secondes...")
        await channel.send(message_au_revoir)
        await asyncio.sleep(5)
        await channel.delete(reason="Ticket fermé")
    except discord.NotFound:
        pass
    except Exception as e:
        print(f"❌ Erreur lors de la fermeture du ticket : {e}")


async def reset_action_select(interaction: discord.Interaction):

    try:
        composants = [
            getattr(item, "custom_id", "")
            for row in interaction.message.components
            for item in getattr(row, "children", []) or []
        ]
    except Exception:
        return
    if "ticket_actions_select" not in composants:
        return
    try:
        await interaction.message.edit(view=build_ticket_action_view())
    except (discord.Forbidden, discord.NotFound):
        pass
    except Exception as e:
        print(f"⚠️ Impossible de réinitialiser le menu d'actions : {e}")


class TicketMembreModal(discord.ui.Modal):

    def __init__(self, ajout: bool):
        super().__init__(title="Ajouter un membre" if ajout else "Retirer un membre")
        self.ajout = ajout
        self.identifiants = discord.ui.TextInput(
            label=("Identifiants de l'utilisateur à ajouter" if ajout
                   else "Identifiants de l'utilisateur à retirer"),
            placeholder="Identifiant, mention, ou plusieurs séparés par un espace",
            required=True,
            max_length=400,
        )
        self.add_item(self.identifiants)

    async def on_submit(self, interaction: discord.Interaction):
        canal = interaction.channel
        data = tickets_data.get(str(canal.id))
        if not data:
            await interaction.response.send_message(
                "Ce ticket n'existe plus.", ephemeral=True)
            return
        if not est_staff_du_ticket(interaction, data):
            await interaction.response.send_message(
                "Vous n'avez pas la permission d'utiliser ce formulaire.",
                ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        identifiants = re.findall(r"\d{15,25}", self.identifiants.value or "")
        if not identifiants:
            await interaction.followup.send(
                "Aucun identifiant valide dans le champ.", ephemeral=True)
            return

        modifies = []
        introuvables = []
        for identifiant in dict.fromkeys(identifiants):
            membre = canal.guild.get_member(int(identifiant))
            if membre is None:
                try:
                    membre = await canal.guild.fetch_member(int(identifiant))
                except Exception:
                    membre = None
            if membre is None:
                introuvables.append(identifiant)
                continue
            try:
                await canal.set_permissions(
                    membre,
                    view_channel=self.ajout,
                    send_messages=self.ajout,
                    read_message_history=self.ajout,
                )
            except (discord.Forbidden, discord.HTTPException):
                introuvables.append(identifiant)
                continue
            modifies.append(membre)

        if modifies:
            mentions = ", ".join(membre.mention for membre in modifies)
            verbe = "ajouté(s)" if self.ajout else "retiré(s)"
            try:
                await canal.send(
                    f"{mentions} {verbe} du ticket par {interaction.user.mention}.",
                    allowed_mentions=discord.AllowedMentions.none())
            except (discord.Forbidden, discord.HTTPException):
                pass
            log_embed = ui.embed(
                "Membre ajouté au ticket" if self.ajout else "Membre retiré du ticket",
                couleur=ui.SUCCES if self.ajout else ui.AVERTISSEMENT)
            log_embed.add_field(name=ui.champ("Salon"), value=canal.mention, inline=True)
            log_embed.add_field(name=ui.champ("Membres"), value=mentions, inline=True)
            log_embed.add_field(name=ui.champ("Par"), value=interaction.user.mention, inline=True)
            await log_ticket_event(canal.guild, log_embed)

        if modifies:
            texte = f"{len(modifies)} membre(s) mis à jour."
            if introuvables:
                texte += f" Identifiants introuvables : {', '.join(introuvables)}."
        else:
            texte = "Aucun membre trouvé avec ces identifiants."
        await interaction.followup.send(texte, ephemeral=True)


async def ticket_supprimer_callback(interaction: discord.Interaction):

    data = tickets_data.get(str(interaction.channel.id))

    if not data:
        await interaction.response.send_message(
            "Ce salon n'est pas (ou plus) un ticket.", ephemeral=True)
        return

    if (interaction.user.id != data.get("createur_id")
            and not est_staff_du_ticket(interaction, data)):
        await interaction.response.send_message(
            "Seul le staff ou le créateur du ticket peut le supprimer.",
            ephemeral=True)
        return

    await interaction.response.send_modal(TicketFermetureModal())


class TicketFermetureModal(discord.ui.Modal, title="Fermer le ticket"):
    def __init__(self):
        super().__init__()
        self.raison_input = discord.ui.TextInput(
            label="Raison de la fermeture (optionnelle)",
            placeholder="Problème résolu · abandon · doublon…",
            max_length=500,
            required=False,
        )
        self.add_item(self.raison_input)

    async def on_submit(self, interaction: discord.Interaction):
        canal = interaction.channel
        data = tickets_data.get(str(canal.id))
        if not data:
            await interaction.response.send_message("Ce ticket n'existe plus.", ephemeral=True)
            return
        try:
            await interaction.response.send_message("Fermeture du ticket en cours...", ephemeral=True)
        except Exception:
            pass
        await fermer_ticket(canal, closed_by=interaction.user,
                            raison=(self.raison_input.value or "").strip() or None)


async def ticket_action_callback(interaction: discord.Interaction):

    data = tickets_data.get(str(interaction.channel.id))

    if not data:
        await interaction.response.send_message("Ce salon n'est pas (ou plus) un ticket.", ephemeral=True)
        return

    action = interaction.data["values"][0]
    est_staff = est_staff_du_ticket(interaction, data)
    est_createur = interaction.user.id == data["createur_id"]

    if action == "fermer":
        if not (est_staff or est_createur):
            await interaction.response.send_message(
                "Seul le staff (ou le créateur du ticket) peut le fermer.", ephemeral=True)
            await reset_action_select(interaction)
            return
        await interaction.response.send_modal(TicketFermetureModal())
        await reset_action_select(interaction)
        return

    if not est_staff:
        await interaction.response.send_message("Vous n'avez pas la permission d'utiliser ce menu.", ephemeral=True)
        await reset_action_select(interaction)
        return

    if action == "gerer":
        await interaction.response.send_message(
            content="Choisissez une action pour ce ticket.",
            view=build_ticket_staff_view(), ephemeral=True)
        await reset_action_select(interaction)
        return

    if action == "prendre_en_charge":

        if data.get("assigne_id"):
            membre = interaction.guild.get_member(data["assigne_id"])
            await interaction.response.send_message(
                f"Ce ticket est déjà pris en charge par {membre.mention if membre else 'quelqu’un'}.",
                ephemeral=True
            )
            await reset_action_select(interaction)
            return

        data["assigne_id"] = interaction.user.id
        sauvegarder_tickets()
        try:
            await interaction.response.defer()
        except Exception:
            pass

        prise_embed = ui.embed(
            "Pris en charge",
            f"{interaction.user.mention} s'occupe désormais de ce ticket.",
            sous_titre="Statut : en cours de traitement",
            couleur=ui.VIOLET,
            miniature=interaction.user.display_avatar.url,
        )
        await _rafraichir_embed_ticket(interaction.channel, data)
        try:
            await interaction.channel.send(embed=prise_embed,
                                           allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            pass
        try:
            await interaction.followup.send("✅ Prise en charge enregistrée.", ephemeral=True)
        except Exception:
            pass

        log_embed = ui.embed("Ticket pris en charge", couleur=ui.VIOLET)
        log_embed.add_field(name=ui.champ("Salon"), value=interaction.channel.mention, inline=True)
        log_embed.add_field(name=ui.champ("Staff"), value=interaction.user.mention, inline=True)
        attente_txt = _texte_attente(data)
        if attente_txt and attente_txt != "?":
            log_embed.add_field(name=ui.champ("Attente"),
                                value=f"{_e('clock')} {attente_txt}".strip(), inline=False)
        await log_ticket_event(interaction.guild, log_embed)

    elif action == "liberer":

        assigne_actuel = data.get("assigne_id")
        if assigne_actuel and assigne_actuel != interaction.user.id:
            try:
                admin = bool(interaction.user.guild_permissions.administrator)
            except Exception:
                admin = False
            if not admin:
                await interaction.response.send_message(
                    "Seul le membre qui a pris ce ticket (ou un administrateur) peut retirer la prise en charge.",
                    ephemeral=True)
                await reset_action_select(interaction)
                return

        data["assigne_id"] = None
        sauvegarder_tickets()
        try:
            await interaction.response.defer()
        except Exception:
            pass

        libre_embed = ui.embed(
            "Prise en charge retirée",
            f"{interaction.user.mention} a libéré le ticket — un autre "
            "membre du staff peut le prendre.",
            sous_titre="Statut : en attente de prise en charge",
            couleur=ui.AVERTISSEMENT,
            miniature=interaction.user.display_avatar.url,
        )
        await _rafraichir_embed_ticket(interaction.channel, data)
        try:
            await interaction.channel.send(embed=libre_embed,
                                           allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            pass
        try:
            await interaction.followup.send("Prise en charge retirée.", ephemeral=True)
        except Exception:
            pass

        log_embed = ui.embed("Ticket libéré", couleur=ui.AVERTISSEMENT)
        log_embed.add_field(name=ui.champ("Salon"), value=interaction.channel.mention, inline=True)
        log_embed.add_field(name=ui.champ("Staff"), value=interaction.user.mention, inline=True)
        await log_ticket_event(interaction.guild, log_embed)

    elif action == "transferer":

        view = discord.ui.View(timeout=None)
        view.add_item(SelectTransfertTicket())
        await interaction.response.send_message(
            "Sélectionnez le membre du staff à qui transférer ce ticket.", view=view, ephemeral=True)

    elif action == "priorite":

        view = discord.ui.View(timeout=None)
        view.add_item(SelectPrioriteTicket())
        await interaction.response.send_message(
            "Sélectionnez la priorité de ce ticket.", view=view, ephemeral=True)

    elif action == "stats":

        await interaction.response.send_message(
            embed=build_stats_embed(interaction.guild, 30),
            view=TicketStatsView(interaction.guild.id), ephemeral=True)

    elif action in ("ajouter_personne", "retirer_personne"):

        await interaction.response.send_modal(
            TicketMembreModal(action == "ajouter_personne"))

    elif action == "demande_fermeture":

        createur = interaction.guild.get_member(data["createur_id"])

        await interaction.response.send_message(
            content=(
                f"{createur.mention if createur else ''} Le staff souhaite fermer "
                "ce ticket. Souhaitez-vous le fermer ?"
            ),
            view=build_ticket_close_confirm_view()
        )

        log_embed = ui.embed("Demande de fermeture", couleur=ui.VIOLET)
        log_embed.add_field(name=ui.champ("Salon"), value=interaction.channel.mention, inline=True)
        log_embed.add_field(name=ui.champ("Demandé par"), value=interaction.user.mention, inline=True)
        await log_ticket_event(interaction.guild, log_embed)

    await reset_action_select(interaction)


async def ticket_close_yes_callback(interaction: discord.Interaction):

    data = tickets_data.get(str(interaction.channel.id))

    if not data:
        await interaction.response.send_message("Ce ticket n'existe plus.", ephemeral=True)
        return

    if interaction.user.id != data["createur_id"] and not est_staff_du_ticket(interaction, data):
        await interaction.response.send_message("Cette confirmation ne t'est pas destinée.", ephemeral=True)
        return

    await interaction.response.send_modal(TicketFermetureModal())


async def ticket_close_no_callback(interaction: discord.Interaction):

    data = tickets_data.get(str(interaction.channel.id))

    if data and interaction.user.id != data["createur_id"] and not est_staff_du_ticket(interaction, data):
        await interaction.response.send_message("Cette confirmation ne t'est pas destinée.", ephemeral=True)
        return

    await interaction.response.edit_message(content="Fermeture annulée.", view=None)


async def ticket_setup(interaction: discord.Interaction):
    view = TicketSetupView(interaction.guild_id, 1, user_id=interaction.user.id)
    await interaction.response.send_message(view=view, ephemeral=True)


class TicketsCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        global _CLIENT
        _CLIENT = bot
        self._restauration_lancee = False
        self._tache_restauration = None

    async def cog_load(self):
        try:
            from core.base_serveur import purge_orphan_ticket_images
            purge_orphan_ticket_images(ticket_config)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"⚠️ Tickets : nettoyage des images inutilisées impossible : {exc}")

        try:
            emojis = await self.bot.fetch_application_emojis()
            global _APP_EMOJIS
            _APP_EMOJIS.clear()
            _APP_EMOJIS.update({e.id: e for e in emojis})
            ui.definir_emojis_application(emojis)
        except Exception as e:
            print(f"⚠️ Tickets : émojis d'application non chargés : {e}")

        self.bot.add_view(build_ticket_panel_view())
        self.bot.add_view(build_ticket_panel_view(num=2))
        self.bot.add_view(build_ticket_panel_view(num=3))
        try:
            self.bot.add_dynamic_items(
                BoutonPanelPersistant,
                BoutonOuverturePersistant,
                TicketApprovalButton,
                SelectActionsTicket,
                BoutonFermerTicket,
                SelectStaffTicket,
                SelectTransfertTicket,
                SelectPrioriteTicket,
                SelectStatsPeriodeTicket,
                BoutonStatsFermer,
                BoutonCloseOuiTicket,
                BoutonCloseNonTicket,
                BoutonPrioriteApres,
            )
        except Exception as e:
            print(f"⚠️ Tickets : contrôles persistants non enregistrés : {e}")
        self.inactivite_loop.start()

    async def cog_unload(self):
        self.inactivite_loop.cancel()
        tache = getattr(self, "_tache_restauration", None)
        if tache is not None and not tache.done():
            tache.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        if self._restauration_lancee:
            return
        self._restauration_lancee = True
        try:
            restaurer_tickets_ouverts(tickets_data, self.bot.get_channel)
            sauvegarder_tickets()
        except Exception as exc:
            print(f"⚠️ Tickets : restauration des tickets impossible : {exc}")
        self._tache_restauration = asyncio.create_task(
            self._rafraichir_tickets_restaures())

    async def _rafraichir_tickets_restaures(self):
        try:
            await self.bot.wait_until_ready()
        except Exception:
            return
        for chan_id, data in list(tickets_data.items()):
            if not isinstance(data, dict):
                continue
            try:
                guild_id = int(data.get("guild_id") or 0)
                channel_id = int(chan_id)
            except (TypeError, ValueError):
                continue
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                continue
            channel = self.bot.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel) or channel.guild.id != guild_id:
                tickets_data.pop(chan_id, None)
                try:
                    supprimer_instantane_ticket(data)
                except Exception:
                    pass
                archiver_ticket(data, discord.utils.utcnow().timestamp(),
                                raison_fermeture="Salon de ticket introuvable")
                continue
            await _rafraichir_embed_ticket(channel, data)
            await asyncio.sleep(0.2)
        try:
            sauvegarder_tickets()
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        channel_id = str(getattr(channel, "id", ""))
        data = tickets_data.get(channel_id)
        if not isinstance(data, dict) or str(data.get("guild_id")) != str(channel.guild.id):
            return
        tickets_data.pop(channel_id, None)
        try:
            supprimer_instantane_ticket(data)
        except Exception as exc:
            print(f"⚠️ Instantané du ticket {channel_id} non supprimé : {exc}")
        ferme_le = discord.utils.utcnow().timestamp()
        archiver_ticket(data, ferme_le, raison_fermeture="Salon de ticket supprimé")
        sauvegarder_tickets()
        log_embed = ui.embed("Ticket supprimé", couleur=ui.AVERTISSEMENT)
        log_embed.add_field(name=ui.champ("Salon"), value=f"#{channel.name} (`{channel.id}`)", inline=False)
        log_embed.add_field(
            name=ui.champ("Ouvert par"),
            value=f"<@{data.get('createur_id')}>" if data.get("createur_id") else "Inconnu",
            inline=True,
        )
        log_embed.add_field(name=ui.champ("État"), value="Salon supprimé manuellement", inline=True)
        await log_ticket_event(channel.guild, log_embed)


    @tasks.loop(minutes=5)
    async def inactivite_loop(self):
        maintenant = discord.utils.utcnow().timestamp()
        for chan_id, data in list(tickets_data.items()):
            if not isinstance(data, dict):
                continue
            try:
                guild = self.bot.get_guild(data.get("guild_id"))
                channel = self.bot.get_channel(int(chan_id))
                if guild is None or not isinstance(channel, discord.TextChannel):
                    continue
                ia = inactivite_conf(guild.id, data.get("systeme", 1))
                if not ia.get("actif"):
                    continue

                dernier = data.get("dernier_message") or data.get("created_at") or 0
                ping_le = data.get("inactivite_ping_le")

                if ping_le and maintenant - ping_le >= DELAI_FERMETURE_AUTO:
                    await fermer_ticket(channel, closed_by=None,
                                        raison="Inactivité", auto=True)
                    continue

                if not ping_le and maintenant - dernier >= ia["delai"] * 60:
                    createur = guild.get_member(data.get("createur_id"))
                    roles_staff = roles_staff_de(guild, data=data)
                    mentions = []
                    if createur:
                        mentions.append(createur.mention)
                    mentions.extend(r.mention for r in roles_staff)
                    if not mentions:
                        data["inactivite_ping_le"] = maintenant
                        sauvegarder_tickets()
                        continue

                    heures = ia["delai"] / 60
                    heures_txt = f"{heures:g} h" if heures >= 1 else f"{ia['delai']} min"
                    contenu = (
                        " ".join(mentions)
                        + f"\n-# Aucune activité depuis {heures_txt} — ce ticket sera "
                          "**fermé automatiquement** dans 24 h si vous ne répondez pas."
                    )
                    try:
                        await channel.send(
                            content=contenu,
                            allowed_mentions=discord.AllowedMentions(
                                users=[discord.Object(id=createur.id)] if createur else [],
                                roles=[discord.Object(id=r.id) for r in roles_staff]))
                    except (discord.Forbidden, discord.HTTPException, TypeError, ValueError):
                        continue

                    data["inactivite_ping_le"] = maintenant
                    sauvegarder_tickets()

                    log_embed = ui.embed("Rappel d'inactivité", couleur=ui.AVERTISSEMENT)
                    log_embed.add_field(name=ui.champ("Salon"), value=channel.mention, inline=True)
                    log_embed.add_field(
                        name=ui.champ("Sans message depuis"),
                        value=heures_txt, inline=True)
                    await log_ticket_event(guild, log_embed)
            except Exception as e:
                print(f"⚠️ Boucle d'inactivité ({chan_id}) : {e}")

    @inactivite_loop.before_loop
    async def _avant_boucle_inactivite(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        try:
            if message.author.bot or message.guild is None:
                return
            data = tickets_data.get(str(message.channel.id))
            if not data:
                return

            maintenant = message.created_at.timestamp()
            if (data.get("dernier_message") != maintenant
                    or data.get("inactivite_ping_le")):
                data["dernier_message"] = maintenant
                data["inactivite_ping_le"] = None
                sauvegarder_tickets()

            if data.get("repondu_le"):
                return
            if message.author.id == data.get("createur_id"):
                return
            membre = message.author
            if not isinstance(membre, discord.Member):
                return
            if membre.guild_permissions.administrator:
                oui = True
            else:
                oui = False
                ids = list(data.get("role_ids") or [])
                ids.extend(data.get("access_role_ids") or [])
                if data.get("role_id") and data["role_id"] not in ids:
                    ids.append(data["role_id"])
                for rid in ids:
                    try:
                        rid = int(rid)
                    except (TypeError, ValueError):
                        continue
                    role = message.guild.get_role(rid)
                    if role is not None and role in membre.roles:
                        oui = True
                        break
            if oui:
                data["repondu_le"] = message.created_at.timestamp()
                sauvegarder_tickets()
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(TicketsCog(bot))

