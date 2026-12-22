## By j6hf - suggestions.py
## Pas de betises avec mon bot

import asyncio
import io
import random
import time
import traceback
from urllib.parse import urlsplit

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.stockage import suggestions_data, sauvegarder_json, SUGGESTIONS_FILE
from core.erreurs import gerer_erreur_permission, message_erreur


COULEURS = {
    "Argent": 0xB7BEC8,
    "Violet": 0x963CFF,
    "Lumineux": 0xB65CFF,
    "Lavande": 0xD0B3FF,
    "Vert": 0x3DD68C,
    "Orange": 0xF5A524,
    "Rouge": 0xE5484D,
}
COULEUR_DEFAUT = "Argent"

STATUTS = {"attente": "En attente", "acceptee": "Acceptée", "refusee": "Refusée"}

NOM_MAX = 100
DESCRIPTION_MAX = 1500
IMAGES_MAX_TOTAL = 8
IMAGE_OCTETS_MAX = 8_000_000
HOTES_IMAGES = {"cdn.discordapp.com", "media.discordapp.net"}
IMAGES_ATTENTE_S = 120

_VERROUS = {}


def _verrou(sid: str) -> asyncio.Lock:
    verrou = _VERROUS.get(sid)
    if verrou is None:
        verrou = asyncio.Lock()
        _VERROUS[sid] = verrou
    return verrou


def _purger_verrous(suggestions: dict) -> None:
    ids_valides = set(suggestions.keys())
    for sid in list(_VERROUS.keys()):
        if sid not in ids_valides:
            _VERROUS.pop(sid, None)


def _defaut_conf() -> dict:
    return {
        "actif": False,
        "salon_id": None,
        "role_vote_id": None,
        "role_staff_id": None,
        "salon_ok_id": None,
        "salon_ko_id": None,
        "couleur": COULEUR_DEFAUT,
    }


def get_guild_data(guild_id: int) -> dict:
    data = suggestions_data.setdefault(str(guild_id), {})
    if not isinstance(data, dict):
        data = {}
        suggestions_data[str(guild_id)] = data
    conf = data.setdefault("config", {})
    if not isinstance(conf, dict):
        conf = {}
        data["config"] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    if not isinstance(data.get("suggestions"), dict):
        data["suggestions"] = {}
    return data


def get_conf(guild_id: int) -> dict:
    return get_guild_data(guild_id)["config"]


def get_suggestions(guild_id: int) -> dict:
    return get_guild_data(guild_id)["suggestions"]


def sauvegarder():
    sauvegarder_json(SUGGESTIONS_FILE, suggestions_data)


def nouvel_id(guild_id: int) -> str:
    existants = get_suggestions(guild_id)
    for _ in range(50):
        sid = f"SUG-{random.randint(10000, 99999)}"
        if sid not in existants:
            return sid
    return f"SUG-{int(time.time()) % 1000000:06d}"


def peut_voter(membre: discord.Member, conf: dict) -> tuple:
    try:
        if getattr(membre, "bot", False):
            return False, "Les robots ne peuvent pas voter."
        rid = conf.get("role_vote_id")
        if not rid:
            return True, ""
        try:
            role = membre.guild.get_role(int(rid))
        except Exception:
            role = None
        if role is None:
            return True, ""
        if role in getattr(membre, "roles", []):
            return True, ""
        return False, f"Vote réservé aux membres ayant le rôle {role.mention}."
    except Exception:
        return False, "Vérification impossible."


def peut_decider(membre: discord.Member, conf: dict) -> tuple:
    try:
        if membre.id == membre.guild.owner_id:
            return True, ""
        if bool(getattr(membre.guild_permissions, "administrator", False)):
            return True, ""
        rid = conf.get("role_staff_id")
        if rid:
            try:
                role = membre.guild.get_role(int(rid))
            except Exception:
                role = None
            if role is not None and role in getattr(membre, "roles", []):
                return True, ""
        return False, "Décision réservée aux responsables des suggestions."
    except Exception:
        return False, "Vérification impossible."


def _salon_ok(guild, salon_id, avec_fichiers: bool = False) -> tuple:
    if not salon_id:
        return None, None
    try:
        salon = guild.get_channel(int(salon_id))
    except Exception:
        salon = None
    if not isinstance(salon, discord.TextChannel):
        return None, "salon supprimé ou inaccessible"
    try:
        moi = guild.me
        perms = salon.permissions_for(moi) if moi else None
    except Exception:
        perms = None
    if perms is not None:
        manquantes = []
        if not perms.send_messages:
            manquantes.append("envoyer")
        if not perms.embed_links:
            manquantes.append("embeds")
        if avec_fichiers and not perms.attach_files:
            manquantes.append("fichiers")
        if manquantes:
            return salon, f"permissions manquantes ({', '.join(manquantes)})"
    return salon, None


def avertissements(guild) -> list:
    conf = get_conf(guild.id)
    soucis = []
    salon, pro = _salon_ok(guild, conf.get("salon_id"), avec_fichiers=True)
    if salon is None and conf.get("salon_id"):
        soucis.append("Salon des suggestions introuvable : choisis-en un nouveau.")
    elif pro:
        soucis.append(f"Salon des suggestions : {pro}.")
    for cle, nom in (("role_vote_id", "rôle de vote"), ("role_staff_id", "rôle responsable")):
        rid = conf.get(cle)
        if rid:
            try:
                role = guild.get_role(int(rid))
            except Exception:
                role = None
            if role is None:
                soucis.append(f"{nom.capitalize()} supprimé : choisis-en un nouveau.")
    for cle, nom in (("salon_ok_id", "acceptées"), ("salon_ko_id", "refusées")):
        rid = conf.get(cle)
        if rid:
            salon, pro = _salon_ok(guild, rid)
            if salon is None:
                soucis.append(f"Salon des {nom} introuvable : choisis-en un nouveau.")
            elif pro:
                soucis.append(f"Salon des {nom} : {pro}.")
    return soucis


def _couleur(conf: dict) -> discord.Color:
    try:
        return discord.Color(int(COULEURS.get(conf.get("couleur"), COULEUR_DEFAUT)))
    except Exception:
        return ui.VIOLET


def _compteurs(sugg: dict) -> tuple:
    votes = sugg.get("votes") or {}
    pour = sum(1 for v in votes.values() if v == "pour")
    contre = sum(1 for v in votes.values() if v == "contre")
    return pour, contre


def embed_suggestion(guild, sugg: dict, conf: dict | None = None) -> discord.Embed:
    conf = conf or get_conf(guild.id)
    pour, contre = _compteurs(sugg)
    statut = STATUTS.get(sugg.get("statut"), sugg.get("statut", "?"))
    try:
        auteur = guild.get_member(int(sugg.get("auteur_id", 0)))
        auteur_txt = auteur.mention if auteur else "Ancien membre"
    except Exception:
        auteur_txt = "Ancien membre"
    try:
        date_txt = f"<t:{int(float(sugg.get('cree_le', 0)))}:R>"
    except Exception:
        date_txt = ""
    e = ui.embed(
        sugg.get("nom", "Suggestion")[:256],
        (sugg.get("description", "") or "")[:4000],
        couleur=_couleur(conf),
    )
    e.add_field(name=ui.champ("Statut"), value=f"**{statut}**", inline=True)
    e.add_field(name=ui.champ("Votes"), value=f"✓ **{pour}** · ✕ **{contre}**", inline=True)
    e.add_field(name=ui.champ("Proposée par"), value=f"{auteur_txt} {date_txt}".strip(), inline=False)
    images = sugg.get("images") or []
    if images:
        try:
            e.set_image(url=images[0].get("url"))
        except Exception:
            pass
    return e


def embed_recap(guild, sugg: dict, conf: dict | None = None) -> discord.Embed:
    conf = conf or get_conf(guild.id)
    pour, contre = _compteurs(sugg)
    decide = "Acceptée" if sugg.get("statut") == "acceptee" else "Refusée"
    couleur = ui.SUCCES if sugg.get("statut") == "acceptee" else ui.ERREUR
    try:
        decideur = guild.get_member(int(sugg.get("decideur") or 0))
        decideur_txt = decideur.mention if decideur else "Le staff"
    except Exception:
        decideur_txt = "Le staff"
    e = ui.embed(
        f"{decide} — {sugg.get('nom', '')}"[:256],
        (sugg.get("description", "") or "")[:4000],
        couleur=couleur,
    )
    e.add_field(name=ui.champ("Proposée par"), value=f"<@{sugg.get('auteur_id')}>", inline=True)
    e.add_field(name=ui.champ("Votes"), value=f"✓ **{pour}** · ✕ **{contre}**", inline=True)
    e.add_field(name=ui.champ("Décision"), value=f"**{decide}** par {decideur_txt}", inline=False)
    images = sugg.get("images") or []
    if images:
        try:
            e.set_image(url=images[0].get("url"))
        except Exception:
            pass
    return e


def _url_image_discord(url):
    try:
        adresse = urlsplit(url)
        return (
            adresse.scheme == "https"
            and adresse.hostname in HOTES_IMAGES
            and adresse.port in (None, 443)
            and not adresse.username
            and not adresse.password
        )
    except ValueError:
        return False


async def _telecharger(url: str) -> tuple | None:
    if not isinstance(url, str) or not _url_image_discord(url):
        return None
    try:
        delai = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=delai) as session:
            async with session.get(url, allow_redirects=False) as reponse:
                if reponse.status != 200 or (reponse.content_length or 0) > IMAGE_OCTETS_MAX:
                    return None
                donnees = bytearray()
                async for bloc in reponse.content.iter_chunked(65536):
                    donnees.extend(bloc)
                    if len(donnees) > IMAGE_OCTETS_MAX:
                        return None
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None
    if not donnees:
        return None
    nom = (urlsplit(url).path.rstrip("/").split("/")[-1] or "image")[:80]
    if "." not in nom:
        nom += ".png"
    return bytes(donnees), nom


async def publier_suggestion(guild, sugg: dict, fichiers: list) -> tuple:
    conf = get_conf(guild.id)
    salon, probleme = _salon_ok(guild, conf.get("salon_id"), avec_fichiers=True)
    if salon is None:
        raise RuntimeError("Salon des suggestions invalide : reconfigure-le dans /config → Suggestions.")
    pieces = []
    for f in fichiers[:IMAGES_MAX_TOTAL]:
        contenu = await _telecharger(f["url"])
        if contenu is None:
            continue
        donnees, nom = contenu
        pieces.append(discord.File(io.BytesIO(donnees), filename=nom))
    try:
        msg = await salon.send(
            embed=embed_suggestion(guild, sugg, conf),
            files=pieces or None,
            view=SuggestionView(guild.id, sugg["id"]),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    finally:
        for p in pieces:
            try:
                p.close()
            except Exception:
                pass
    images = []
    try:
        for att in (msg.attachments or [])[:IMAGES_MAX_TOTAL]:
            images.append({"url": att.url, "nom": att.filename})
    except Exception:
        pass
    if not images:
        for f in fichiers[:IMAGES_MAX_TOTAL]:
            images.append({"url": f["url"], "nom": f.get("nom", "image")})
    sugg["images"] = images
    sugg["salon_id"] = salon.id
    sugg["message_id"] = msg.id
    sauvegarder()
    if images:
        try:
            await msg.edit(embed=embed_suggestion(guild, sugg, conf))
        except Exception:
            pass
    return salon, msg


async def reactualiser_message(guild, sugg: dict):
    try:
        salon = guild.get_channel(int(sugg.get("salon_id") or 0))
        if not isinstance(salon, discord.TextChannel):
            return False
        msg = await salon.fetch_message(int(sugg.get("message_id") or 0))
    except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError, TypeError):
        return None
    try:
        conf = get_conf(guild.id)
        if sugg.get("statut") == "attente":
            await msg.edit(embed=embed_suggestion(guild, sugg, conf),
                           view=SuggestionView(guild.id, sugg["id"]))
        else:
            await msg.edit(embed=embed_suggestion(guild, sugg, conf),
                           view=SuggestionView.verrouillee(guild.id, sugg["id"]))
        return True
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return None


class SuggestionView(discord.ui.View):
    def __init__(self, guild_id: int, sid: str, verrouillee: bool = False):
        super().__init__(timeout=None)
        self.guild_id = guild_id
        self.sid = sid
        self.add_item(_BoutonSuggestion("pour", "Voter pour", ui.icone("check"),
                                        discord.ButtonStyle.green, 0, verrouillee))
        self.add_item(_BoutonSuggestion("contre", "Voter contre", ui.icone("cross"),
                                        discord.ButtonStyle.gray, 0, verrouillee))
        sugg = get_suggestions(guild_id).get(sid) or {}
        if sugg.get("images"):
            self.add_item(_BoutonSuggestion("images", "Voir les images", ui.icone("doc"),
                                            discord.ButtonStyle.gray, 0, verrouillee))
        self.add_item(_BoutonSuggestion("accepter", "Accepter", ui.icone("check"),
                                        discord.ButtonStyle.blurple, 1, verrouillee))
        self.add_item(_BoutonSuggestion("refuser", "Refuser", ui.icone("cross"),
                                        discord.ButtonStyle.red, 1, verrouillee))

    @classmethod
    def verrouillee(cls, guild_id: int, sid: str) -> "SuggestionView":
        return cls(guild_id, sid, verrouillee=True)


class _BoutonSuggestion(discord.ui.Button):
    def __init__(self, action: str, label: str, emoji, style, row: int, verrouillee: bool):
        super().__init__(label=label, emoji=emoji, style=style, row=row,
                         custom_id=f"sugg:{action}",
                         disabled=verrouillee)
        self.action = action

    async def callback(self, interaction: discord.Interaction):
        view: SuggestionView = self.view
        await router_action(interaction, view.guild_id, view.sid, self.action)


async def router_action(interaction: discord.Interaction, guild_id: int, sid: str, action: str):
    guild = interaction.guild
    if guild is None or guild.id != guild_id:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    sugg = get_suggestions(guild.id).get(sid)
    if sugg is None:
        await interaction.response.send_message("Suggestion introuvable.", ephemeral=True)
        return
    if action in ("pour", "contre"):
        await _voter(interaction, sugg)
    elif action == "images":
        await _voir_images(interaction, sugg)
    elif action in ("accepter", "refuser"):
        await _demander_decision(interaction, sugg, action)
    else:
        await interaction.response.send_message("Action inconnue.", ephemeral=True)


async def _voter(interaction: discord.Interaction, sugg: dict):
    guild = interaction.guild
    conf = get_conf(guild.id)
    if not conf.get("actif"):
        await interaction.response.send_message("Système de suggestions désactivé.", ephemeral=True)
        return
    if sugg.get("statut") != "attente":
        await interaction.response.send_message("Votes fermés : suggestion déjà traitée.", ephemeral=True)
        return
    membre = interaction.user
    ok, raison = peut_voter(membre, conf)
    if not ok:
        await interaction.response.send_message(raison, ephemeral=True)
        return
    async with _verrou(sugg["id"]):
        votes = sugg.setdefault("votes", {})
        choix = "pour" if interaction.data.get("custom_id", "").endswith(":pour") else "contre"
        precedent = votes.get(str(membre.id))
        if precedent == choix:
            votes.pop(str(membre.id), None)
            texte = "Vote retiré."
        else:
            votes[str(membre.id)] = choix
            texte = "Vote enregistré."
        sauvegarder()
        resultat = await reactualiser_message(guild, sugg)
    if resultat is None:
        await interaction.response.send_message(
            f"{texte} (message d'origine supprimé, données conservées).", ephemeral=True)
        return
    await interaction.response.send_message(texte, ephemeral=True)


async def _voir_images(interaction: discord.Interaction, sugg: dict):
    images = sugg.get("images") or []
    if not images:
        await interaction.response.send_message("Aucune image sur cette suggestion.", ephemeral=True)
        return
    embeds = []
    for img in images[:IMAGES_MAX_TOTAL]:
        try:
            e = ui.embed(sugg.get("nom", "Suggestion")[:256], img.get("nom", "image"))
            e.set_image(url=img.get("url"))
            embeds.append(e)
        except Exception:
            continue
    if not embeds:
        await interaction.response.send_message("Images indisponibles pour le moment.", ephemeral=True)
        return
    try:
        await interaction.response.send_message(embeds=embeds[:10], ephemeral=True)
    except discord.HTTPException:
        lignes = "\n".join(f"• [{i.get('nom', 'image')}]({i.get('url', '')})" for i in images)
        await interaction.response.send_message(f"**Images :**\n{lignes}"[:2000], ephemeral=True)


async def _demander_decision(interaction: discord.Interaction, sugg: dict, action: str):
    guild = interaction.guild
    conf = get_conf(guild.id)
    ok, raison = peut_decider(interaction.user, conf)
    if not ok:
        await interaction.response.send_message(raison, ephemeral=True)
        return
    if sugg.get("statut") != "attente":
        await interaction.response.send_message("Déjà traitée : pas de seconde décision.", ephemeral=True)
        return
    mot = "accepter" if action == "accepter" else "refuser"
    v = _ConfirmDecisionView(guild.id, sugg["id"], action)
    await interaction.response.send_message(
        embed=ui.embed(f"Confirmer : {mot} « {sugg.get('nom', '')} »"[:256],
                       "Cette décision est définitive et sera journalisée.",
                       sous_titre=sugg.get("id", ""),
                       couleur=ui.SUCCES if action == "accepter" else ui.ERREUR),
        view=v, ephemeral=True)


class _ConfirmDecisionView(discord.ui.View):
    def __init__(self, guild_id: int, sid: str, action: str):
        super().__init__(timeout=120)
        self.guild_id = guild_id
        self.sid = sid
        self.action = action

    @discord.ui.button(label="Confirmer", style=discord.ButtonStyle.green)
    async def confirmer(self, interaction, button):
        guild = interaction.guild
        if guild is None or guild.id != self.guild_id:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        conf = get_conf(guild.id)
        ok, raison = peut_decider(interaction.user, conf)
        if not ok:
            await interaction.response.send_message(raison, ephemeral=True)
            return
        async with _verrou(self.sid):
            sugg = get_suggestions(guild.id).get(self.sid)
            if sugg is None:
                await interaction.response.send_message("Suggestion introuvable.", ephemeral=True)
                return
            if sugg.get("statut") != "attente":
                await interaction.response.edit_message(content="Déjà traitée.", embed=None, view=None)
                return
            sugg["statut"] = "acceptee" if self.action == "accepter" else "refusee"
            sugg["decideur"] = interaction.user.id
            sugg["decide_le"] = time.time()
            (sugg.setdefault("historique", [])).append({
                "par": interaction.user.id, "action": sugg["statut"], "le": sugg["decide_le"]})
            sauvegarder()
            resultat = await reactualiser_message(guild, sugg)
        if resultat is None:
            await interaction.response.edit_message(
                content="Décision enregistrée, mais message d'origine supprimé.", embed=None, view=None)
            return
        cle_salon = "salon_ok_id" if sugg["statut"] == "acceptee" else "salon_ko_id"
        rid = conf.get(cle_salon)
        if rid and not sugg.get("resultat_message_id"):
            try:
                salon = guild.get_channel(int(rid))
                if isinstance(salon, discord.TextChannel):
                    msg = await salon.send(embed=embed_recap(guild, sugg, conf),
                                           allowed_mentions=discord.AllowedMentions.none())
                    sugg["resultat_message_id"] = msg.id
                    sauvegarder()
            except Exception as e:
                print(f"⚠️ Suggestions : récapitulatif impossible ({e})")
                await interaction.followup.send(
                    "Décision enregistrée, mais publication du récapitulatif impossible "
                    "(permissions ou salon).", ephemeral=True)
                await interaction.response.edit_message(
                    content=f"Suggestion **{sugg['statut']}**.", embed=None, view=None)
                return
        await interaction.response.edit_message(
            content=f"Suggestion **{sugg['statut']}**.", embed=None, view=None)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        await interaction.response.edit_message(content="Décision annulée.", embed=None, view=None)


IMAGES_ATTENTE_S = 120


class SuggestionModal(discord.ui.Modal, title="Nouvelle suggestion"):
    def __init__(self):
        super().__init__()
        self.nom_input = discord.ui.TextInput(label="Nom de la suggestion", max_length=NOM_MAX)
        self.desc_input = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph,
                                               max_length=DESCRIPTION_MAX)
        self.add_item(self.nom_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        conf = get_conf(guild.id)
        if not conf.get("actif"):
            await interaction.response.send_message(
                "Système de suggestions désactivé sur ce serveur.", ephemeral=True)
            return
        salon, probleme = _salon_ok(guild, conf.get("salon_id"), avec_fichiers=True)
        if salon is None:
            await interaction.response.send_message(
                "Configuration incomplète : aucun salon de suggestions valide. "
                "Préviens un administrateur.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        sugg = {
            "id": nouvel_id(guild.id),
            "auteur_id": interaction.user.id,
            "nom": self.nom_input.value.strip()[:NOM_MAX],
            "description": self.desc_input.value.strip()[:DESCRIPTION_MAX],
            "images": [],
            "votes": {},
            "statut": "attente",
            "salon_id": None,
            "message_id": None,
            "resultat_message_id": None,
            "decideur": None,
            "decide_le": None,
            "historique": [],
            "cree_le": time.time(),
        }
        get_suggestions(guild.id)[sugg["id"]] = sugg
        sauvegarder()
        try:
            _enregistrer_vue(interaction.client, guild.id, sugg["id"])
            _, msg = await publier_suggestion(guild, sugg, [])
        except Exception as e:
            get_suggestions(guild.id).pop(sugg["id"], None)
            sauvegarder()
            await interaction.followup.send(f"Publication impossible : `{message_erreur(e)}`", ephemeral=True)
            return
        await interaction.followup.send(
            f"Suggestion publiée dans {salon.mention} !\n"
            "Veux-tu ajouter des images ?",
            view=AjouterImagesView(guild.id, sugg["id"], interaction.channel_id),
            ephemeral=True)


class AjouterImagesView(discord.ui.View):
    def __init__(self, guild_id: int, sid: str, salon_origine_id: int | None):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.sid = sid
        self.salon_origine_id = salon_origine_id

    @discord.ui.button(label="Ajouter des images", emoji=ui.icone("doc"), style=discord.ButtonStyle.green)
    async def oui(self, interaction, button):
        guild = interaction.guild
        sugg = get_suggestions(self.guild_id).get(self.sid) if guild else None
        if sugg is None:
            await interaction.response.send_message("Suggestion introuvable.", ephemeral=True)
            return
        await interaction.response.send_message(
            "Envoie tes images **ici, dans cette discussion**, dans les 2 prochaines minutes "
            "(seules tes images seront prises, pas celles des autres).",
            ephemeral=True)

        def _check(msg):
            try:
                return (msg.author.id == interaction.user.id
                        and msg.channel.id == interaction.channel_id
                        and len(msg.attachments or []) > 0)
            except Exception:
                return False

        try:
            msg = await interaction.client.wait_for("message", check=_check, timeout=IMAGES_ATTENTE_S)
        except asyncio.TimeoutError:
            try:
                await interaction.followup.send(
                    "Temps écoulé : suggestion gardée sans images.", ephemeral=True)
            except Exception:
                pass
            return
        fichiers = []
        for att in (msg.attachments or [])[:IMAGES_MAX_TOTAL]:
            ok, raison = _fichier_valide(att)
            if not ok:
                try:
                    await interaction.followup.send(f"{raison} Les autres sont gardées.", ephemeral=True)
                except Exception:
                    pass
                continue
            fichiers.append({"url": att.url, "nom": att.filename})
        if not fichiers:
            try:
                await interaction.followup.send("Aucune image valide reçue.", ephemeral=True)
            except Exception:
                pass
            return
        try:
            await interaction.followup.send("Images reçues, publication en cours...", ephemeral=True)
        except Exception:
            pass
        await _ajouter_images(guild, sugg, fichiers)
        try:
            await interaction.followup.send("Images ajoutées à ta suggestion !", ephemeral=True)
        except Exception:
            pass

    @discord.ui.button(label="Non, terminer", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def non(self, interaction, button):
        await interaction.response.edit_message(content="Suggestion publiée !", view=None)


async def _ajouter_images(guild, sugg: dict, fichiers: list):
    try:
        salon = guild.get_channel(int(sugg.get("salon_id") or 0))
        if not isinstance(salon, discord.TextChannel):
            return
        msg = await salon.fetch_message(int(sugg.get("message_id") or 0))
    except Exception:
        return
    pieces = []
    for f in fichiers[:IMAGES_MAX_TOTAL]:
        contenu = await _telecharger(f["url"])
        if contenu is None:
            continue
        donnees, nom = contenu
        pieces.append(discord.File(io.BytesIO(donnees), filename=nom))
    try:
        if not pieces:
            return
        await msg.edit(attachments=pieces)
        images = []
        try:
            for att in (msg.attachments or [])[:IMAGES_MAX_TOTAL]:
                images.append({"url": att.url, "nom": att.filename})
        except Exception:
            pass
        if images:
            sugg["images"] = images
            sauvegarder()
            await reactualiser_message(guild, sugg)
    except Exception:
        pass
    finally:
        for p in pieces:
            try:
                p.close()
            except Exception:
                pass


def _fichier_valide(att: discord.Attachment) -> tuple:
    try:
        if not (att.content_type or "").startswith("image/"):
            return False, f"« {att.filename} » n'est pas une image."
        if (att.size or 0) > IMAGE_OCTETS_MAX:
            return False, f"« {att.filename} » dépasse 8 Mo."
        return True, ""
    except Exception:
        return False, "Fichier illisible."


@app_commands.command(name="suggestion", description="Proposer une suggestion")
@app_commands.guild_only()
async def suggestion_command(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    conf = get_conf(interaction.guild.id)
    if not conf.get("actif"):
        await interaction.response.send_message(
            "Système de suggestions désactivé sur ce serveur.", ephemeral=True)
        return
    salon, _ = _salon_ok(interaction.guild, conf.get("salon_id"), avec_fichiers=True)
    if salon is None:
        await interaction.response.send_message(
            "Configuration incomplète : aucun salon de suggestions valide. "
            "Préviens un administrateur.", ephemeral=True)
        return
    try:
        await interaction.response.send_modal(SuggestionModal())
    except Exception:
        pass


suggestion_command.error(gerer_erreur_permission)


class _SalonAttenteSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon des suggestions en attente",
                         channel_types=[discord.ChannelType.text], row=1,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        salon = self.values[0]
        try:
            perms = salon.permissions_for(interaction.guild.me)
            if not perms.send_messages or not perms.embed_links:
                await interaction.response.send_message(
                    "Permissions insuffisantes dans ce salon (envoyer + embeds requis).",
                    ephemeral=True)
                return
        except Exception:
            pass
        get_conf(interaction.guild.id)["salon_id"] = salon.id
        sauvegarder()
        v = SuggestionsMainView(interaction.guild)
        await interaction.response.edit_message(
            content=f"Salon des suggestions : {salon.mention}.", embed=v.build_embed(), view=v)


class _RoleVoteSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle autorisé à voter (vide = tout le monde)",
                         min_values=0, max_values=1, row=2)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        get_conf(interaction.guild.id)["role_vote_id"] = self.values[0].id if self.values else None
        sauvegarder()
        v = SuggestionsMainView(interaction.guild)
        txt = f"Vote : {self.values[0].mention}." if self.values else "Vote : tout le monde."
        await interaction.response.edit_message(content=txt, embed=v.build_embed(), view=v)


class _RoleStaffSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle responsable (vide = owner + admins)",
                         min_values=0, max_values=1, row=3)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        get_conf(interaction.guild.id)["role_staff_id"] = self.values[0].id if self.values else None
        sauvegarder()
        v = SuggestionsMainView(interaction.guild)
        txt = f"Responsables : {self.values[0].mention}." if self.values else "Responsables : owner + admins."
        await interaction.response.edit_message(content=txt, embed=v.build_embed(), view=v)


class _SalonResultatSelect(discord.ui.ChannelSelect):
    def __init__(self, cle: str, placeholder: str, row: int):
        super().__init__(placeholder=placeholder,
                         channel_types=[discord.ChannelType.text], row=row,
                         min_values=0, max_values=1)
        self.cle = cle

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        get_conf(interaction.guild.id)[self.cle] = self.values[0].id if self.values else None
        sauvegarder()
        v = SuggestionsSuiteView(interaction.guild)
        txt = f"Salon : {self.values[0].mention}." if self.values else "Salon retiré."
        await interaction.response.edit_message(content=txt, embed=v.build_embed(), view=v)


class _CouleurSelect(discord.ui.Select):
    PASTILLES = {
        "Argent": "⚪",
        "Violet": "🟣",
        "Lumineux": "🟪",
        "Lavande": "💜",
        "Vert": "🟢",
        "Orange": "🟠",
        "Rouge": "🔴",
    }

    def __init__(self):
        super().__init__(placeholder="Couleur des embeds",
                         options=[discord.SelectOption(
                             label=f"{self.PASTILLES.get(nom, '')} {nom}".strip(),
                             value=nom)
                                  for nom in COULEURS],
                         min_values=1, max_values=1, row=2)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        if self.values[0] not in COULEURS:
            await interaction.response.send_message("Couleur inconnue.", ephemeral=True)
            return
        get_conf(interaction.guild.id)["couleur"] = self.values[0]
        sauvegarder()
        v = SuggestionsSuiteView(interaction.guild)
        await interaction.response.edit_message(
            content=f"Couleur : **{self.values[0]}**.", embed=v.build_embed(), view=v)
        try:
            conf = get_conf(interaction.guild.id)
            faux = {"id": "apercu", "nom": "Exemple de suggestion",
                    "description": "Rendu avec cette couleur.",
                    "auteur_id": interaction.user.id, "cree_le": time.time(),
                    "votes": {"1": "pour"}, "statut": "attente", "images": []}
            await interaction.followup.send(embed=embed_suggestion(interaction.guild, faux, conf),
                                            ephemeral=True)
        except Exception:
            pass


def build_config_embed(guild: discord.Guild, page: int = 1) -> discord.Embed:
    conf = get_conf(guild.id)
    nb = len(get_suggestions(guild.id))
    attente = sum(1 for s in get_suggestions(guild.id).values()
                  if isinstance(s, dict) and s.get("statut") == "attente")
    salon_txt = "<#%s>" % conf["salon_id"] if conf.get("salon_id") else "*non défini (obligatoire)*"
    vote_txt = "<@&%s>" % conf["role_vote_id"] if conf.get("role_vote_id") else "tout le monde"
    staff_txt = "<@&%s>" % conf["role_staff_id"] if conf.get("role_staff_id") else "owner + admins"
    ok_txt = "<#%s>" % conf["salon_ok_id"] if conf.get("salon_ok_id") else "*message d'origine*"
    ko_txt = "<#%s>" % conf["salon_ko_id"] if conf.get("salon_ko_id") else "*message d'origine*"
    lignes = [
        "**État :** %s" % ("Activé" if conf.get("actif") else "Désactivé"),
        "**Salon :** %s" % salon_txt,
        "**Vote :** %s" % vote_txt,
        "**Responsables :** %s" % staff_txt,
        "**Acceptées :** %s" % ok_txt,
        "**Refusées :** %s" % ko_txt,
        "**Couleur :** %s" % conf.get("couleur", COULEUR_DEFAUT),
        "**Suggestions :** %d (%d en attente)" % (nb, attente),
    ]
    for souci in avertissements(guild):
        lignes.append("⚠️ %s" % souci)
    return ui.embed("Configuration — Suggestions (page %d/2)" % page, "\n".join(lignes),
                    sous_titre="Panneau d'administration")


class SuggestionsMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        conf = get_conf(guild.id)
        self._maj(conf)
        self.add_item(_SalonAttenteSelect())
        self.add_item(_RoleVoteSelect())
        self.add_item(_RoleStaffSelect())

    def _maj(self, conf: dict):
        actif = conf.get("actif", False)
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green

    def build_embed(self):
        return build_config_embed(self.guild, 1)

    @discord.ui.button(label="Activer", row=0)
    async def toggle(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(self.guild.id)
        if not conf.get("actif"):
            salon, _ = _salon_ok(self.guild, conf.get("salon_id"), avec_fichiers=True)
            if salon is None:
                await interaction.response.send_message(
                    "Choisis d'abord un **salon des suggestions** valide ci-dessous.",
                    ephemeral=True)
                return
            conf["actif"] = True
            texte = "Système activé (anciennes suggestions conservées)."
        else:
            conf["actif"] = False
            texte = "Système désactivé (suggestions et votes conservés)."
        sauvegarder()
        self._maj(conf)
        await interaction.response.edit_message(content=texte, embed=self.build_embed(), view=self)

    @discord.ui.button(label="Aperçu", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=0)
    async def apercu(self, interaction, button):
        conf = get_conf(self.guild.id)
        faux = {"id": "SUG-00000", "nom": "Exemple de suggestion", "description": "À quoi ressemblera une suggestion publiée ici.",
                "auteur_id": interaction.user.id, "cree_le": time.time(), "votes": {}, "statut": "attente", "images": []}
        try:
            await interaction.response.send_message(embed=embed_suggestion(self.guild, faux, conf), ephemeral=True)
        except Exception:
            pass

    @discord.ui.button(label="Enregistrer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def enregistrer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        sauvegarder()
        nb = len(get_suggestions(self.guild.id))
        soucis = avertissements(self.guild)
        await interaction.response.edit_message(
            content=f"Configuration enregistrée ({nb} suggestion(s) conservée(s))."
                    + (f" ⚠️ {len(soucis)} alerte(s) ci-dessous." if soucis else ""),
            embed=self.build_embed(), view=self)

    @discord.ui.button(label="Suite →", emoji=ui.icone("doc"), style=discord.ButtonStyle.blurple, row=4)
    async def suite(self, interaction, button):
        v = SuggestionsSuiteView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

    @discord.ui.button(label="Fermer", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray, row=4)
    async def fermer(self, interaction, button):
        try:
            await interaction.message.delete()
        except (discord.HTTPException, AttributeError):
            await interaction.response.defer()


class SuggestionsSuiteView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self.add_item(_SalonResultatSelect("salon_ok_id", "Salon des acceptées (facultatif)", 0))
        self.add_item(_SalonResultatSelect("salon_ko_id", "Salon des refusées (facultatif)", 1))
        self.add_item(_CouleurSelect())

    def build_embed(self):
        return build_config_embed(self.guild, 2)

    @discord.ui.button(label="Réinit. affichage", emoji=ui.icone("gear"), style=discord.ButtonStyle.gray, row=3)
    async def reset_affichage(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        get_conf(self.guild.id)["couleur"] = COULEUR_DEFAUT
        sauvegarder()
        await interaction.response.edit_message(content="Affichage réinitialisé (Argent).",
                                                embed=self.build_embed(), view=self)

    @discord.ui.button(label="← Page 1", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=3)
    async def retour(self, interaction, button):
        v = SuggestionsMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


async def config_suggestions(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
        return
    v = SuggestionsMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


def _enregistrer_vue(bot, guild_id: int, sid: str):
    try:
        sugg = get_suggestions(guild_id).get(sid) or {}
        mid = sugg.get("message_id")
        if mid:
            bot.add_view(SuggestionView(guild_id, sid), message_id=int(mid))
        else:
            bot.add_view(SuggestionView(guild_id, sid))
    except Exception:
        traceback.print_exc()


class SuggestionsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        for gid, data in list(suggestions_data.items()):
            if not isinstance(data, dict):
                continue
            _purger_verrous(data.get("suggestions") or {})
            for sid, sugg in list((data.get("suggestions") or {}).items()):
                if not isinstance(sugg, dict):
                    continue
                if sugg.get("statut") != "attente" or not sugg.get("message_id"):
                    continue
                try:
                    _enregistrer_vue(self.bot, int(gid), sid)
                except Exception:
                    continue


async def setup(bot):
    await bot.add_cog(SuggestionsCog(bot))

