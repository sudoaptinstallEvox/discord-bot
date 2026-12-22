## By j6hf - commandes_personnalisees.py
## Pas de betises avec mon bot

import re
import time
import traceback

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.stockage import commandes_perso, COMMANDES_PERSO_FILE
from core.erreurs import message_erreur

TYPES = {
    "annonce": "Annonce personnalisée",
    "info": "Message d'information",
    "boutons": "Message avec boutons",
    "mention": "Message avec mention",
    "embed": "Envoyer un message enregistré",
    "role_add": "Ajouter un rôle",
    "role_remove": "Retirer un rôle",
}
PREFIXES_DISPO = ("&", "+", "=", ":", "!", "?")

NOM_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
URL_RE = re.compile(r"^https?://[^\s<>]+$", re.IGNORECASE)
COULEUR_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")
PERMISSIONS_ROLE_SENSIBLES = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "manage_messages",
    "kick_members",
    "ban_members",
    "moderate_members",
)


NUMEROS_SLOTS = tuple(range(1, 11))


def get_slot_dict(guild_id: int, num: int = 1) -> dict:
    conf = commandes_perso.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        commandes_perso[str(guild_id)] = conf
    try:
        num = int(num)
    except (TypeError, ValueError):
        num = 1
    if num == 1:
        return conf
    slots = conf.get("slots")
    if not isinstance(slots, dict):
        slots = {}
        conf["slots"] = slots
    slot = slots.get(str(num))
    if not isinstance(slot, dict):
        slot = {}
        slots[str(num)] = slot
    return slot


def get_conf(guild_id: int, num: int = 1) -> dict | None:
    try:
        num = int(num)
    except (TypeError, ValueError):
        num = 1
    conf = commandes_perso.get(str(guild_id))
    if num == 1:
        return conf if isinstance(conf, dict) and conf.get("nom") else None
    slot = (conf.get("slots") or {}).get(str(num)) if isinstance(conf, dict) else None
    if isinstance(slot, dict) and slot.get("nom"):
        return slot
    return None


def slots_utilises(guild_id: int) -> list:
    utilises = []
    for num in NUMEROS_SLOTS:
        if get_conf(guild_id, num):
            utilises.append(num)
    return utilises


def nom_pris_ailleurs(guild_id: int, nom: str, num_courant: int = 0) -> bool:
    nom = (nom or "").strip().lower()
    if not nom:
        return False
    for num in NUMEROS_SLOTS:
        if num == num_courant:
            continue
        conf = get_conf(guild_id, num)
        if conf and (conf.get("nom") or "").strip().lower() == nom:
            return True
    return False


def limite_commandes(guild_id: int) -> int:
    try:
        from cogs.premium import limite_commandes as _limite
        return _limite(guild_id)
    except Exception:
        return 3


def supprimer_slot(guild_id: int, num: int = 1) -> None:
    try:
        num = int(num)
    except (TypeError, ValueError):
        num = 1
    entree = commandes_perso.get(str(guild_id))
    if num == 1:
        slots = (entree or {}).get("slots")
        if isinstance(slots, dict) and slots:
            for cle in list(entree.keys()):
                del entree[cle]
            entree["slots"] = slots
        else:
            commandes_perso.pop(str(guild_id), None)
    else:
        slots = (entree or {}).get("slots") if isinstance(entree, dict) else None
        if isinstance(slots, dict):
            slots.pop(str(num), None)
            if not slots and isinstance(entree, dict):
                entree.pop("slots", None)
                if not entree:
                    commandes_perso.pop(str(guild_id), None)


def sauvegarder():
    from core.fichiers_serveur import write_dataset

    write_dataset(COMMANDES_PERSO_FILE, commandes_perso)


def noms_natifs(bot) -> set:
    noms = set()
    try:
        for cmd in bot.tree.walk_commands():
            noms.add(cmd.name)
            qn = cmd.qualified_name
            if " " in qn:
                noms.add(qn.split(" ")[0])
    except Exception:
        pass
    return noms


def valider_nom(nom: str, bot=None) -> str | None:
    nom = (nom or "").strip().lower()
    if not NOM_RE.match(nom):
        return ("Nom invalide : minuscules, chiffres, `-` ou `_`, 1 à 32 caractères, "
                "sans espaces (ex : `infos`).")
    if bot is not None and nom in noms_natifs(bot):
        return f"Nom réservé : `/{nom}` existe déjà dans MonBot."
    return None


def valider_prefixe(prefixe: str) -> bool:
    return isinstance(prefixe, str) and prefixe in PREFIXES_DISPO


def acces_autorise(guild, member, conf: dict) -> bool:
    if member is None:
        return False
    if getattr(member, "id", None) == getattr(guild, "owner_id", None):
        return True
    roles = {int(r) for r in (conf.get("roles") or []) if str(r).isdigit()}
    users = {int(u) for u in (conf.get("users") or []) if str(u).isdigit()}
    if not roles and not users:
        return True
    if getattr(member, "id", None) in users:
        return True
    ids = {r.id for r in getattr(member, "roles", [])}
    return bool(ids & roles)


def salon_autorise(channel_id, conf: dict) -> bool:
    if channel_id is None:
        return True
    interdits = {int(c) for c in (conf.get("salons_interdits") or []) if str(c).isdigit()}
    autorises = {int(c) for c in (conf.get("salons_autorises") or []) if str(c).isdigit()}
    if channel_id in interdits:
        return False
    if autorises and channel_id not in autorises:
        return False
    return True


def _message_enregistre(guild_id: int, message_id: str) -> dict | None:
    from core.stockage import messages_panel_data

    identifiant = str(message_id or "").strip()
    if not identifiant:
        return None
    root = messages_panel_data.get(str(guild_id), {})
    items = root.get("items", []) if isinstance(root, dict) else []
    for item in items:
        if isinstance(item, dict) and str(item.get("id") or "") == identifiant:
            return item
    return None


def construire_payload_message_enregistre(guild, member, message_id, bot=None):
    item = _message_enregistre(guild.id, message_id)
    if item is None:
        return None
    from cogs.messages_panel import build_payload

    return build_payload(guild.id, item, guild=guild, member=member, bot=bot)


def role_autorisable_par_commande(role) -> bool:
    permissions = getattr(role, "permissions", None)
    if role is None or permissions is None or not role.is_assignable():
        return False
    return not any(
        getattr(permissions, permission, False)
        for permission in PERMISSIONS_ROLE_SENSIBLES
    )


def valider_url(url: str) -> bool:
    return bool(URL_RE.match((url or "").strip()))


def parse_couleur(texte: str, defaut: int = 0xB7BEC8) -> int:
    try:
        t = (texte or "").strip().lstrip("#")
        if COULEUR_RE.match("#" + t):
            return int(t, 16)
    except Exception:
        pass
    return defaut


def assainir_texte(texte: str) -> str:
    return (texte or "").replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")


def construire_message(guild, conf: dict):
    contenu = conf.get("contenu", {}) or {}
    typ = conf.get("type")
    if typ == "annonce":
        try:
            couleur = discord.Color(int(contenu.get("couleur", 0xB7BEC8)))
        except Exception:
            couleur = ui.VIOLET
        e = ui.embed(title=ui.habiller(contenu.get("titre") or "Annonce")[:256],
                          description=ui.habiller(
                              assainir_texte(contenu.get("description", "")))[:4000],
                          color=couleur)
        if contenu.get("footer"):
            e.set_footer(text=ui.habiller(str(contenu["footer"]))[:2048])
        if contenu.get("image") and valider_url(contenu["image"]):
            e.set_image(url=contenu["image"].strip())
        if contenu.get("miniature") and valider_url(contenu["miniature"]):
            e.set_thumbnail(url=contenu["miniature"].strip())
        return e, None, None, _mentions(guild, conf)
    if typ == "info":
        if contenu.get("embed", True):
            try:
                couleur = discord.Color(int(contenu.get("couleur", 0xB7BEC8)))
            except Exception:
                couleur = ui.VIOLET
            e = ui.embed(title=ui.habiller(contenu.get("titre") or None),
                              description=ui.habiller(
                                  assainir_texte(contenu.get("texte", "")))[:4000],
                              color=couleur,
                              signature=False)
            return e, None, None, discord.AllowedMentions.none()
        return (None, ui.habiller(assainir_texte(contenu.get("texte", "")))[:2000],
                None, discord.AllowedMentions.none())
    if typ == "boutons":
        e = ui.embed(title=ui.habiller(contenu.get("titre") or "Liens")[:256],
                          description=ui.habiller(
                              assainir_texte(contenu.get("description", "")))[:4000],
                          color=ui.VIOLET,
                          signature=False)
        view = discord.ui.View(timeout=None)
        for b in (contenu.get("boutons") or [])[:3]:
            if b.get("label") and valider_url(b.get("url", "")):
                view.add_item(discord.ui.Button(
                    label=ui.habiller(str(b["label"]))[:80],
                    url=b["url"].strip()))
        return e, None, view, discord.AllowedMentions.none()
    if typ == "mention":
        role = guild.get_role(int(contenu["mention_role_id"])) if contenu.get("mention_role_id") else None
        if role is not None:
            am = discord.AllowedMentions(roles=[role], users=False, everyone=False, replied_user=False)
        else:
            am = discord.AllowedMentions.none()
        return (None, ui.habiller(assainir_texte(contenu.get("texte", "")))[:2000],
                None, am)
    return None, "*Configuration invalide.*", None, discord.AllowedMentions.none()


def _mentions(guild, conf: dict):
    contenu = conf.get("contenu", {}) or {}
    try:
        role = guild.get_role(int(contenu["mention_role_id"])) if contenu.get("mention_role_id") else None
    except Exception:
        role = None
    if role is not None:
        return discord.AllowedMentions(roles=[role], users=False, everyone=False, replied_user=False)
    return discord.AllowedMentions.none()


def fabriquer_callback(guild_id: int, num: int = 1):
    async def _cb(interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None or guild.id != guild_id:
            await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
            return
        if num > 3:
            try:
                from cogs.premium import premium_actif
                if not premium_actif(guild.id):
                    await interaction.response.send_message(
                        "⛔ Les commandes 4 à 10 sont un avantage **Premium Serveur** "
                        "(voir /config → Premium).", ephemeral=True)
                    return
            except Exception:
                await interaction.response.send_message(
                    "⛔ Vérification Premium indisponible.", ephemeral=True)
                return
        conf = get_conf(guild.id, num)
        if conf is None or not conf.get("actif", False):
            await interaction.response.send_message("✕ Commande désactivée.", ephemeral=True)
            return
        if not salon_autorise(getattr(interaction.channel, "id", None), conf):
            await interaction.response.send_message(
                "⛔ Cette commande n'est pas autorisée dans ce salon.", ephemeral=True)
            return
        if not acces_autorise(guild, interaction.user, conf):
            await interaction.response.send_message(
                "⛔ Tu n'es pas autorisé à utiliser cette commande.", ephemeral=True)
            return
        if conf.get("supprimer_message"):
            try:
                if getattr(interaction, "message", None) is not None:
                    await interaction.message.delete()
            except Exception:
                pass
        if conf.get("type") in {"role_add", "role_remove"}:
            result = await executer_action_role(guild, interaction.user, conf)
            await interaction.response.send_message(result, ephemeral=True)
            return
        if conf.get("type") == "embed":
            payload = construire_payload_message_enregistre(
                guild, interaction.user,
                (conf.get("contenu") or {}).get("message_id"),
                interaction.client,
            )
            if payload is None:
                await interaction.response.send_message(
                    "✕ Message enregistré introuvable.", ephemeral=True)
                return
            salon = None
            if conf.get("salon_id"):
                salon = guild.get_channel(int(conf["salon_id"]))
                if not isinstance(salon, discord.TextChannel):
                    await interaction.response.send_message(
                        "⛔ Salon de destination inaccessible.", ephemeral=True)
                    return
            try:
                if salon is not None:
                    await salon.send(**payload)
                    await interaction.response.send_message(
                        f"Publié dans {salon.mention}.", ephemeral=True)
                else:
                    await interaction.response.send_message(**payload)
            except (discord.Forbidden, discord.HTTPException) as e:
                try:
                    await interaction.response.send_message(
                        f"✕ Envoi impossible : `{message_erreur(e)}`.", ephemeral=True)
                except Exception:
                    pass
            return
        embed, texte, view, am = construire_message(guild, conf)
        try:
            if conf.get("salon_id"):
                salon = guild.get_channel(int(conf["salon_id"]))
                if not isinstance(salon, discord.TextChannel):
                    await interaction.response.send_message(
                        "⛔ Salon de destination inaccessible.", ephemeral=True)
                    return
                kwargs = dict(embed=embed, content=texte, allowed_mentions=am)
                if view is not None:
                    kwargs["view"] = view
                await salon.send(**kwargs)
                await interaction.response.send_message(
                    f"Publié dans {salon.mention}.", ephemeral=True)
            else:
                kwargs = dict(embed=embed, content=texte, allowed_mentions=am)
                if view is not None:
                    kwargs["view"] = view
                await interaction.response.send_message(**kwargs, ephemeral=True)
        except (discord.Forbidden, discord.HTTPException) as e:
            try:
                await interaction.response.send_message(f"✕ Envoi impossible : `{message_erreur(e)}`.", ephemeral=True)
            except Exception:
                pass
    return _cb


async def executer_action_role(guild, member, conf: dict) -> str:
    try:
        role = guild.get_role(int((conf.get("contenu") or {}).get("role_id")))
    except (TypeError, ValueError):
        role = None
    if role is None:
        return "⛔ Le rôle configuré n'existe plus sur ce serveur."
    try:
        if conf.get("type") == "role_add":
            if not role_autorisable_par_commande(role):
                return "⛔ Les commandes ne peuvent pas attribuer un rôle avec des permissions de gestion."
            await member.add_roles(role, reason=f"Commande personnalisée : {conf.get('nom', '')}")
            return f"Le rôle **{role.name}** t'a été attribué."
        await member.remove_roles(role, reason=f"Commande personnalisée : {conf.get('nom', '')}")
        return f"Le rôle **{role.name}** t'a été retiré."
    except discord.Forbidden:
        return "⛔ Je ne peux pas gérer ce rôle. Vérifie mes permissions et la hiérarchie des rôles."
    except discord.HTTPException:
        return "⛔ Discord n'a pas pu modifier ce rôle. Réessaie plus tard."


def construire_commande(guild_id: int, conf: dict, num: int = 1):
    return app_commands.Command(name=conf["nom"], description=(conf.get("description") or "Commande du serveur")[:100],
                                callback=fabriquer_callback(guild_id, num))


async def resynchroniser_guild(bot, guild) -> str:
    gid = guild.id
    limit = limite_commandes(gid)

    for num in NUMEROS_SLOTS:
        conf = get_conf(gid, num) or {}
        for nom in {conf.get("_nom_enregistre"), conf.get("nom")}:
            if nom:
                try:
                    bot.tree.remove_command(nom, guild=guild)
                except Exception:
                    pass

    for num in NUMEROS_SLOTS:
        conf = get_conf(gid, num)
        if num > limit or not (conf and conf.get("actif", False)):
            continue
        try:
            bot.tree.add_command(construire_commande(gid, conf, num), guild=guild, override=True)
        except Exception as e:
            return f"Échec d'enregistrement (commande {num}) : `{message_erreur(e)}`"

    try:
        await bot.tree.sync(guild=guild)
    except Exception as e:
        print(f"[commandes-perso] sync impossible sur {guild.name} : {e}")
        return "Commande enregistrée, mais synchronisation Discord échouée (voir console)."

    touches = False
    for num in NUMEROS_SLOTS:
        conf = get_conf(gid, num)
        if num <= limit and conf and conf.get("actif", False):
            conf["_nom_enregistre"] = conf.get("nom")
            conf["last_sync"] = time.time()
            conf["sync_ok"] = True
            touches = True
    if touches:
        sauvegarder()
    return "Synchronisé avec Discord."


async def enregistrer_commandes_persos(bot):
    echecs = []
    for guild in list(getattr(bot, "guilds", []) or []):
        if any(get_conf(guild.id, num) for num in NUMEROS_SLOTS):
            try:
                resultat = await resynchroniser_guild(bot, guild)
                if resultat != "Synchronisé avec Discord.":
                    echecs.append(f"{guild.name} ({guild.id}) : {resultat}")
                    print(f"[ERREUR] Commandes slash personnalisées non synchronisées — {echecs[-1]}")
            except Exception as erreur:
                echecs.append(f"{guild.name} ({guild.id}) : {message_erreur(erreur)}")
                print(f"[ERREUR] Commandes slash personnalisées non synchronisées — {echecs[-1]}")
                traceback.print_exc()
    if echecs:
        raise RuntimeError(
            "Synchronisation personnalisée incomplète : "
            + " | ".join(echecs))


def autorisation_perso(interaction, cmd_id: str) -> tuple:
    try:
        guild = interaction.guild
        if guild is None:
            return False, False, ""
        num_trouve = None
        conf = None
        for num in NUMEROS_SLOTS:
            c = get_conf(guild.id, num)
            if c and (c.get("nom") or "").strip().lower() == (cmd_id or "").strip().lower():
                num_trouve, conf = num, c
                break
        if conf is None:
            return False, False, ""
        if not conf.get("actif", False):
            return True, False, "⛔ Cette commande est désactivée."
        if num_trouve > limite_commandes(guild.id):
            return True, False, (
                "⛔ Cette commande dépasse la limite actuelle de ce serveur "
                "(données conservées jusqu'au retour du Premium).")
        if not salon_autorise(getattr(interaction.channel, "id", None), conf):
            return True, False, "⛔ Cette commande n'est pas autorisée dans ce salon."
        try:
            user = getattr(interaction, "user", None)
            if not acces_autorise(guild, user, conf):
                return True, False, "⛔ Tu n'es pas autorisé à utiliser cette commande."
        except Exception:
            return True, False, "⛔ Vérification impossible."
        return True, True, ""
    except Exception:
        traceback.print_exc()
        return True, False, "⛔ Vérification impossible."


def _resume(conf: dict | None) -> str:
    if not conf:
        return "*Aucune commande. Clique **Créer**.*"
    etat = "activée" if conf.get("actif") else "désactivée"
    sync = "OK" if conf.get("sync_ok") else "non synchronisée"
    return (f"**{conf.get('prefix', '+')}{conf.get('nom')}** — "
            f"{TYPES.get(conf.get('type'), '?')} ({etat})\n"
            f"Sync Discord : {sync}")


class NomModal(discord.ui.Modal):
    def __init__(self, guild_id: int, num: int = 1, defaut_nom: str = "", defaut_desc: str = ""):
        super().__init__(title="Nouvelle commande")
        self.guild_id = guild_id
        self.num = num
        self.nom = discord.ui.TextInput(label="Nom (minuscules, sans espaces)", placeholder="infos",
                                        default=defaut_nom, required=True, max_length=32)
        self.desc = discord.ui.TextInput(label="Description courte", placeholder="Affiche les informations",
                                         default=defaut_desc, required=True, max_length=100)
        self.add_item(self.nom)
        self.add_item(self.desc)

    async def on_submit(self, interaction: discord.Interaction):
        if self.num > 3:
            try:
                from cogs.premium import premium_editeur_autorise
                if not premium_editeur_autorise(self.guild_id, interaction.user.id):
                    await interaction.response.send_message(
                        "Seul le compte Premium lié à ce serveur peut modifier ces commandes.",
                        ephemeral=True)
                    return
            except Exception:
                await interaction.response.send_message(
                    "⛔ Vérification Premium indisponible.", ephemeral=True)
                return
        err = valider_nom(self.nom.value, interaction.client)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        nom_norm = self.nom.value.strip().lower()
        if nom_pris_ailleurs(self.guild_id, nom_norm, self.num):
            await interaction.response.send_message(
                f"⛔ Le nom `/{nom_norm}` est déjà utilisé par une AUTRE commande du serveur.",
                ephemeral=True)
            return
        v = CreationView(self.guild_id, nom_norm,
                         self.desc.value.strip(), modification=False, num=self.num)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class TypeSelect(discord.ui.Select):
    def __init__(self, courant: str | None = None):
        super().__init__(placeholder="Type d'action...",
                         options=[discord.SelectOption(label=v, value=k, default=(k == courant))
                                  for k, v in TYPES.items()],
                         min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        view.type_action = self.values[0]
        view.sync_action_controls()
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ContenuModalAnnonce(discord.ui.Modal):
    def __init__(self, contenu: dict):
        super().__init__(title="Contenu de l'annonce")
        c = contenu or {}
        self.titre = discord.ui.TextInput(label="Titre", default=str(c.get("titre", "")),
                                          required=True, max_length=256)
        self.description = discord.ui.TextInput(label="Description", default=str(c.get("description", "")),
                                                required=True, style=discord.TextStyle.paragraph, max_length=2000)
        self.couleur = discord.ui.TextInput(label="Couleur (ex : #B7BEC8)", default=str(c.get("couleur_txt", "#B7BEC8")),
                                            required=False, max_length=7)
        self.footer = discord.ui.TextInput(label="Pied de page (facultatif)", default=str(c.get("footer", "")),
                                           required=False, max_length=200)
        visuels_defaut = "\n".join([v for v in (str(c.get("image", "")), str(c.get("miniature", ""))) if v])
        self.visuels = discord.ui.TextInput(label="Visuels (ligne1 image, ligne2 miniature)", default=visuels_defaut,
                                            required=False, style=discord.TextStyle.paragraph, max_length=1000)
        for f in (self.titre, self.description, self.couleur, self.footer, self.visuels):
            self.add_item(f)

    async def on_submit(self, interaction: discord.Interaction):
        lignes = [ligne.strip() for ligne in self.visuels.value.splitlines() if ligne.strip()]
        image = lignes[0] if len(lignes) > 0 else ""
        miniature = lignes[1] if len(lignes) > 1 else ""
        for champ, nom in ((image, "image"), (miniature, "miniature")):
            if champ.strip() and not valider_url(champ):
                await interaction.response.send_message(
                    f"URL invalide pour {nom} (https://... uniquement).", ephemeral=True)
                return
        view = self.source
        view.contenu = {"titre": self.titre.value.strip(), "description": self.description.value.strip(),
                        "couleur": parse_couleur(self.couleur.value), "couleur_txt": (self.couleur.value.strip() or "#B7BEC8"),
                        "footer": self.footer.value.strip(), "image": image.strip(),
                        "miniature": miniature.strip(),
                        "mention_role_id": view.contenu.get("mention_role_id")}
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ContenuModalInfo(discord.ui.Modal):
    def __init__(self, contenu: dict):
        super().__init__(title="Message d'information")
        c = contenu or {}
        self.texte = discord.ui.TextInput(label="Texte", default=str(c.get("texte", "")),
                                          required=True, style=discord.TextStyle.paragraph, max_length=1500)
        self.titre = discord.ui.TextInput(label="Titre (si embed)", default=str(c.get("titre", "")),
                                          required=False, max_length=256)
        self.couleur = discord.ui.TextInput(label="Couleur (si embed)", default=str(c.get("couleur_txt", "#B7BEC8")),
                                            required=False, max_length=7)
        for f in (self.texte, self.titre, self.couleur):
            self.add_item(f)

    async def on_submit(self, interaction: discord.Interaction):
        view = self.source
        view.contenu = {"texte": assainir_texte(self.texte.value.strip()), "titre": self.titre.value.strip(),
                        "couleur": parse_couleur(self.couleur.value),
                        "couleur_txt": (self.couleur.value.strip() or "#B7BEC8"),
                        "embed": view.contenu.get("embed", True)}
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ContenuModalBoutons(discord.ui.Modal):
    def __init__(self, contenu: dict):
        super().__init__(title="Message + boutons (max 3)")
        c = contenu or {}
        self.titre = discord.ui.TextInput(label="Titre", default=str(c.get("titre", "")),
                                          required=True, max_length=256)
        self.description = discord.ui.TextInput(label="Description", default=str(c.get("description", "")),
                                                required=False, style=discord.TextStyle.paragraph, max_length=1500)
        self.liens = discord.ui.TextInput(label="Boutons : 1 par ligne 'Texte | https://...'",
                                          default="\n".join(f"{b.get('label', '')} | {b.get('url', '')}"
                                                            for b in (c.get("boutons") or [])),
                                          required=True, style=discord.TextStyle.paragraph, max_length=900)
        for f in (self.titre, self.description, self.liens):
            self.add_item(f)

    async def on_submit(self, interaction: discord.Interaction):
        boutons = []
        for ligne in str(self.liens.value).splitlines():
            if "|" not in ligne:
                continue
            label, _, url = ligne.partition("|")
            label, url = label.strip(), url.strip()
            if not label or not url:
                continue
            if not valider_url(url):
                await interaction.response.send_message(
                    f"URL invalide : `{url[:80]}` (https://... uniquement).", ephemeral=True)
                return
            boutons.append({"label": label[:80], "url": url})
            if len(boutons) >= 3:
                break
        if not boutons:
            await interaction.response.send_message("Au moins un bouton valide requis.", ephemeral=True)
            return
        view = self.source
        view.contenu = {"titre": self.titre.value.strip(), "description": self.description.value.strip(),
                        "boutons": boutons}
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ContenuModalMention(discord.ui.Modal):
    def __init__(self, contenu: dict):
        super().__init__(title="Message avec mention")
        c = contenu or {}
        self.texte = discord.ui.TextInput(label="Message", default=str(c.get("texte", "")),
                                          required=True, style=discord.TextStyle.paragraph, max_length=1500)
        self.add_item(self.texte)

    async def on_submit(self, interaction: discord.Interaction):
        view = self.source
        view.contenu = {"texte": assainir_texte(self.texte.value.strip()),
                        "mention_role_id": view.contenu.get("mention_role_id")}
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ContenuModalEmbed(discord.ui.Modal):
    def __init__(self, contenu: dict):
        super().__init__(title="Message enregistré")
        c = contenu or {}
        self.message_id = discord.ui.TextInput(
            label="Identifiants de votre message",
            default=str(c.get("message_id", "")),
            required=True,
            max_length=32,
        )
        self.add_item(self.message_id)

    async def on_submit(self, interaction: discord.Interaction):
        view = self.source
        view.contenu = {"message_id": self.message_id.value.strip()}
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class SalonSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon de destination (vide = salon d'utilisation)",
                         channel_types=[discord.ChannelType.text], min_values=0, max_values=1, row=1)

    async def callback(self, interaction: discord.Interaction):
        self.view.salon_id = self.values[0].id if self.values else None
        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class RolesSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôles autorisés (vide = tout le monde)",
                         min_values=0, max_values=10, row=2)

    async def callback(self, interaction: discord.Interaction):
        self.view.roles = [r.id for r in self.values]
        txt = ", ".join(r.mention for r in self.values) or "tout le monde"
        await interaction.response.edit_message(content=f"Autorisés : {txt}.",
                                                embed=self.view.build_embed(), view=self.view)


class MentionRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle à mentionner (facultatif)", min_values=0, max_values=1, row=3)

    async def callback(self, interaction: discord.Interaction):
        self.view.contenu["mention_role_id"] = self.values[0].id if self.values else None
        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class ActionRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle à attribuer ou retirer",
                         min_values=1, max_values=1, row=3)

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0]
        if (self.view.type_action == "role_add"
                and not role_autorisable_par_commande(role)):
            await interaction.response.send_message(
                "Les commandes ne peuvent pas attribuer un rôle avec des permissions de gestion.",
                ephemeral=True,
            )
            return
        self.view.contenu["role_id"] = role.id
        await interaction.response.edit_message(embed=self.view.build_embed(), view=self.view)


class CreationView(discord.ui.View):
    def __init__(self, guild_id: int, nom: str, description: str, modification: bool,
                 contenu: dict | None = None, type_action: str | None = None,
                 salon_id=None, roles: list | None = None, actif: bool = True,
                 num: int = 1, users: list | None = None,
                 salons_autorises: list | None = None,
                 salons_interdits: list | None = None,
                 supprimer_message: bool = False):
        super().__init__(timeout=600)
        self.guild_id = guild_id
        self.num = num
        self.nom = nom
        self.description = description
        self.modification = modification
        self.contenu = contenu or {}
        self.type_action = type_action
        self.salon_id = salon_id
        self.roles = roles or []
        self.users = users or []
        self.salons_autorises = salons_autorises or []
        self.salons_interdits = salons_interdits or []
        self.supprimer_message = supprimer_message
        self.actif = actif
        self.action_role_select = None
        self.mention_role_select = None
        self.add_item(TypeSelect(type_action))
        self.add_item(SalonSelect())
        self.add_item(RolesSelect())
        self.sync_action_controls()

    def sync_action_controls(self):
        for item in (self.action_role_select, self.mention_role_select):
            if item is not None:
                self.remove_item(item)
        self.action_role_select = None
        self.mention_role_select = None
        if self.type_action in {"role_add", "role_remove"}:
            self.action_role_select = ActionRoleSelect()
            self.add_item(self.action_role_select)
        elif self.type_action in {"annonce", "mention"}:
            self.mention_role_select = MentionRoleSelect()
            self.add_item(self.mention_role_select)

    def build_embed(self):
        return ui.embed(f"{'Modifier' if self.modification else 'Créer'} /{self.nom}",
                        f"**Type :** {TYPES.get(self.type_action, '*à choisir*')}\n"
                        f"**Salon :** {'<#'+str(self.salon_id)+'>' if self.salon_id else 'salon d’utilisation'}\n"
                        f"**Accès :** {'tout le monde' if not self.roles else f'{len(self.roles)} rôle(s)'}\n"
                        f"**Activation immédiate :** {'oui' if self.actif else 'non'}\n"
                        f"**Contenu :** {'renseigné' if self._contenu_ok() else '*à remplir (bouton Contenu)*'}",
                        sous_titre="Commande personnalisée")

    def _contenu_ok(self) -> bool:
        c = self.contenu
        if self.type_action == "annonce":
            return bool(c.get("titre") and c.get("description"))
        if self.type_action == "info":
            return bool(c.get("texte"))
        if self.type_action == "boutons":
            return bool(c.get("titre") and c.get("boutons"))
        if self.type_action == "mention":
            return bool(c.get("texte"))
        if self.type_action == "embed":
            return bool(c.get("message_id"))
        if self.type_action in {"role_add", "role_remove"}:
            return bool(c.get("role_id"))
        return False

    @discord.ui.button(label="Contenu", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=4)
    async def contenu_btn(self, interaction, button):
        if not self.type_action:
            await interaction.response.send_message("Choisis d'abord le **type**.", ephemeral=True)
            return
        if self.type_action in {"role_add", "role_remove"}:
            await interaction.response.send_message(
                "Choisis le rôle dans la liste du formulaire.", ephemeral=True)
            return
        modal = {"annonce": ContenuModalAnnonce, "info": ContenuModalInfo,
                 "boutons": ContenuModalBoutons, "mention": ContenuModalMention,
                 "embed": ContenuModalEmbed}[self.type_action](self.contenu)
        modal.source = self
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="Embed : oui/non", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=4)
    async def embed_toggle(self, interaction, button):
        if self.type_action != "info":
            await interaction.response.send_message("Uniquement pour le type Information.", ephemeral=True)
            return
        self.contenu["embed"] = not self.contenu.get("embed", True)
        await interaction.response.edit_message(
            content=f"Embed : **{'oui' if self.contenu['embed'] else 'non'}**.",
            embed=self.build_embed(), view=self)

    @discord.ui.button(label="Activer de suite : oui/non", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=4)
    async def actif_toggle(self, interaction, button):
        self.actif = not self.actif
        await interaction.response.edit_message(
            content=f"Activation immédiate : **{'oui' if self.actif else 'non'}**.",
            embed=self.build_embed(), view=self)

    @discord.ui.button(label="Enregistrer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=4)
    async def enregistrer(self, interaction, button):
        guild = interaction.guild
        if not self.type_action or not self._contenu_ok():
            await interaction.response.send_message(
                "Choisis le **type** puis remplis le **contenu** avant d'enregistrer.", ephemeral=True)
            return
        if self.num > 3:
            try:
                from cogs.premium import premium_editeur_autorise
                if not premium_editeur_autorise(guild.id, interaction.user.id):
                    await interaction.response.send_message(
                        "Seul le compte Premium lié à ce serveur peut modifier ces commandes.",
                        ephemeral=True)
                    return
            except Exception:
                await interaction.response.send_message(
                    "⛔ Vérification Premium indisponible.", ephemeral=True)
                return
        existante = get_conf(guild.id, self.num)
        if existante and not self.modification:
            await interaction.response.send_message(
                "Ce slot a déjà une commande (`/%s`). Modifie-la ou supprime-la d'abord."
                % existante.get("nom"), ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        slot = get_slot_dict(guild.id, self.num)
        ancien_nom = (existante or {}).get("_nom_enregistre")
        slot.update({
            "nom": self.nom, "description": self.description, "type": self.type_action,
            "actif": self.actif, "salon_id": self.salon_id, "roles": self.roles,
            "users": self.users, "salons_autorises": self.salons_autorises,
            "salons_interdits": self.salons_interdits,
            "supprimer_message": self.supprimer_message,
            "contenu": self.contenu,
            "_nom_enregistre": ancien_nom,
            "last_sync": None, "sync_ok": False,
        })
        sauvegarder()
        msg = await resynchroniser_guild(interaction.client, guild)
        v = CommandesMainView(guild, self.num, user_id=interaction.user.id)
        await interaction.followup.send(content=msg, embed=v.build_embed(), view=v, ephemeral=True)


class _SlotSelect(discord.ui.Select):
    def __init__(self, main_view):
        self.main_view = main_view
        guild_id = main_view.guild.id
        limite = limite_commandes(guild_id)
        try:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(guild_id, main_view.user_id):
                limite = min(limite, 3)
        except Exception:
            limite = min(limite, 3)
        options = []
        for num in range(1, limite + 1):
            conf = get_conf(guild_id, num)
            options.append(discord.SelectOption(
                label=f"Commande {num}" + (" (principale)" if num == 1 else ""),
                value=str(num),
                description=(f"`{conf.get('prefix', '+')}{conf.get('nom')}`" if conf else "Non créée"),
                default=(num == main_view.num),
            ))
        super().__init__(placeholder="Commande à gérer...", options=options,
                         min_values=1, max_values=1, row=3)

    async def callback(self, interaction: discord.Interaction):
        try:
            num = int(self.values[0])
        except ValueError:
            num = 1
        v = CommandesMainView(self.main_view.guild, num, user_id=interaction.user.id)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class CommandesMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild, num: int = 1, user_id=None):
        super().__init__(timeout=300)
        self.guild = guild
        self.user_id = user_id
        try:
            self.num = int(num)
        except (TypeError, ValueError):
            self.num = 1
        if self.num not in NUMEROS_SLOTS:
            self.num = 1
        self.add_item(_SlotSelect(self))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if (interaction.guild_id != self.guild.id
                or (self.user_id and interaction.user.id != self.user_id)
                or not interaction.user.guild_permissions.administrator):
            await interaction.response.send_message(
                "Cette action est réservée à l'administrateur qui a ouvert le panneau.",
                ephemeral=True)
            return False
        if self.num > 3:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild.id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier ces commandes.",
                    ephemeral=True)
                return False
        return True

    def build_embed(self):
        conf = get_conf(self.guild.id, self.num)
        try:
            limite = limite_commandes(self.guild.id)
        except Exception:
            limite = 3
        utilise = len(slots_utilises(self.guild.id))
        entete = f"**Slot {self.num}**" + (" (principal)" if self.num == 1 else "")
        embed = ui.embed("Commandes personnalisées", entete + "\n" + _resume(conf),
                         sous_titre=f"{utilise}/{limite} commande(s) utilisée(s)")
        return embed

    @discord.ui.button(label="Créer ma commande", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=0)
    async def creer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        if self.num > limite_commandes(self.guild.id):
            await interaction.response.send_message(
                "⛔ Cette commande dépasse la limite actuelle de ce serveur.",
                ephemeral=True)
            return
        if get_conf(self.guild.id, self.num):
            await interaction.response.send_message(
                "Ce slot a déjà une commande : utilise **Modifier**.", ephemeral=True)
            return
        await interaction.response.send_modal(NomModal(self.guild.id, self.num))

    @discord.ui.button(label="Modifier ma commande", emoji=ui.icone("terminal"), style=discord.ButtonStyle.blurple, row=0)
    async def modifier(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(self.guild.id, self.num)
        if not conf:
            await interaction.response.send_message("Rien à modifier : crée d'abord.", ephemeral=True)
            return
        v = CreationView(self.guild.id, conf["nom"], conf.get("description", ""), True,
                         dict(conf.get("contenu", {})), conf.get("type"),
                         conf.get("salon_id"), list(conf.get("roles", [])),
                         conf.get("actif", True),
                         list(conf.get("users", [])),
                         list(conf.get("salons_autorises", [])),
                         list(conf.get("salons_interdits", [])),
                         bool(conf.get("supprimer_message", False)),
                         self.num)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

    @discord.ui.button(label="Activer / Désactiver", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=1)
    async def toggle(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(self.guild.id, self.num)
        if not conf:
            await interaction.response.send_message("Rien à activer.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        conf["actif"] = not conf.get("actif", False)
        sauvegarder()
        msg = await resynchroniser_guild(interaction.client, self.guild)
        v = CommandesMainView(self.guild, self.num, user_id=interaction.user.id)
        await interaction.followup.send(content=msg, embed=v.build_embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Prévisualiser", emoji=ui.icone("doc"), style=discord.ButtonStyle.gray, row=1)
    async def previsualiser(self, interaction, button):
        conf = get_conf(self.guild.id, self.num)
        if not conf:
            await interaction.response.send_message("Rien à prévisualiser.", ephemeral=True)
            return
        embed, texte, view, _am = construire_message(self.guild, conf)
        try:
            kwargs = dict(content="Aperçu (rien n'est publié) :", embed=embed, ephemeral=True)
            if view is not None:
                kwargs["view"] = view
            await interaction.response.send_message(**kwargs)
            if texte and not embed:
                await interaction.followup.send(texte, ephemeral=True)
        except discord.HTTPException as e:
            await interaction.response.send_message(
                f"Aperçu impossible ici : `{message_erreur(e)}`. Teste avec la vraie commande.", ephemeral=True)

    @discord.ui.button(label="Supprimer", emoji=ui.icone("cross"), style=discord.ButtonStyle.red, row=2)
    async def supprimer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        if not get_conf(self.guild.id, self.num):
            await interaction.response.send_message("Rien à supprimer.", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=ui.embed("Supprimer la commande",
                           f"La commande **slot {self.num}** sera retirée de Discord. Confirmer ?",
                           sous_titre="Confirmation"),
            view=SupprimerConfirmView(self.guild, self.num))

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=2)
    async def reset(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        if not get_conf(self.guild.id, self.num):
            await interaction.response.send_message("Rien à réinitialiser.", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=ui.embed("Réinitialiser",
                           "Désactive la commande et vide son contenu (nom et type conservés). Confirmer ?",
                           sous_titre="Confirmation"),
            view=ResetConfirmView(self.guild, self.num))


class SupprimerConfirmView(discord.ui.View):
    def __init__(self, guild: discord.Guild, num: int = 1):
        super().__init__(timeout=60)
        self.guild = guild
        self.num = num if num in NUMEROS_SLOTS else 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if (interaction.guild_id != self.guild.id
                or not interaction.user.guild_permissions.administrator):
            await interaction.response.send_message(
                "Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return False
        if self.num > 3:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild.id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier ces commandes.",
                    ephemeral=True)
                return False
        return True

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        conf = get_conf(self.guild.id, self.num) or {}
        for nom in {conf.get("_nom_enregistre"), conf.get("nom")}:
            if nom:
                try:
                    interaction.client.tree.remove_command(nom, guild=self.guild)
                except Exception:
                    pass
        supprimer_slot(self.guild.id, self.num)
        sauvegarder()
        try:
            await interaction.client.tree.sync(guild=self.guild)
        except Exception  as e:
            print(f"[commandes-perso] sync suppression impossible : {e}")
        v = CommandesMainView(self.guild, self.num, user_id=interaction.user.id)
        await interaction.followup.send(content="Commande supprimée.", embed=v.build_embed(), view=v,
                                        ephemeral=True)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = CommandesMainView(self.guild, self.num, user_id=interaction.user.id)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class ResetConfirmView(discord.ui.View):
    def __init__(self, guild: discord.Guild, num: int = 1):
        super().__init__(timeout=60)
        self.guild = guild
        self.num = num if num in NUMEROS_SLOTS else 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if (interaction.guild_id != self.guild.id
                or not interaction.user.guild_permissions.administrator):
            await interaction.response.send_message(
                "Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return False
        if self.num > 3:
            from cogs.premium import premium_editeur_autorise
            if not premium_editeur_autorise(self.guild.id, interaction.user.id):
                await interaction.response.send_message(
                    "Seul le compte Premium lié à ce serveur peut modifier ces commandes.",
                    ephemeral=True)
                return False
        return True

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return
        conf = get_conf(self.guild.id, self.num) or get_slot_dict(self.guild.id, self.num)
        conf["actif"] = False
        conf["contenu"] = {}
        conf["salon_id"] = None
        conf["roles"] = []
        sauvegarder()
        v = CommandesMainView(self.guild, self.num, user_id=interaction.user.id)
        await interaction.response.edit_message(
            content="Configuration réinitialisée (commande désactivée, contenu vidé).",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = CommandesMainView(self.guild, self.num, user_id=interaction.user.id)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


async def config_commandes_persos(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
        return
    v = CommandesMainView(interaction.guild, 1, user_id=interaction.user.id)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


class CommandesPersosCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._init_fait = False

    async def cog_load(self):
        pass

    @commands.Cog.listener()
    async def on_ready(self):
        if self._init_fait:
            return
        try:
            await enregistrer_commandes_persos(self.bot)
        except Exception:
            traceback.print_exc()
            return
        self._init_fait = True

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        try:
            if any(get_conf(guild.id, num) for num in NUMEROS_SLOTS):
                resultat = await resynchroniser_guild(self.bot, guild)
                if resultat != "Synchronisé avec Discord.":
                    print(
                        f"[ERREUR] Commandes slash personnalisées non synchronisées "
                        f"— {guild.name} ({guild.id}) : {resultat}")
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        guild = message.guild
        if guild is None or message.author.bot:
            return
        content = message.content.strip().casefold()
        if not content:
            return
        for num in range(1, limite_commandes(guild.id) + 1):
            conf = get_conf(guild.id, num)
            if not conf or not conf.get("actif", False):
                continue
            prefixe = conf.get("prefix", "+")
            nom = conf.get("nom", "")
            if not valider_prefixe(prefixe) or not nom:
                continue
            if content != f"{prefixe}{nom}".casefold():
                continue
            if not salon_autorise(getattr(message.channel, "id", None), conf):
                return
            if not acces_autorise(guild, message.author, conf):
                return
            if conf.get("supprimer_message"):
                try:
                    await message.delete()
                except (discord.Forbidden, discord.HTTPException, AttributeError):
                    pass
            if conf.get("type") in {"role_add", "role_remove"}:
                response = await executer_action_role(guild, message.author, conf)
                await message.channel.send(
                    response, allowed_mentions=discord.AllowedMentions.none()
                )
                return
            if conf.get("type") == "embed":
                payload = construire_payload_message_enregistre(
                    guild, message.author,
                    (conf.get("contenu") or {}).get("message_id"),
                    getattr(self, "bot", None),
                )
                if payload is None:
                    return
                try:
                    await message.channel.send(**payload)
                except (discord.Forbidden, discord.HTTPException):
                    pass
                return

            embed, texte, view, allowed_mentions = construire_message(guild, conf)
            channel = message.channel
            if conf.get("salon_id"):
                channel = guild.get_channel(int(conf["salon_id"]))
                if not isinstance(channel, discord.TextChannel):
                    await message.channel.send(
                        "⛔ Salon de destination inaccessible.",
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    return
            kwargs = {
                "embed": embed,
                "content": texte,
                "allowed_mentions": allowed_mentions,
            }
            if view is not None:
                kwargs["view"] = view
            try:
                await channel.send(**kwargs)
            except discord.Forbidden:
                await message.channel.send(
                    "⛔ Je ne peux pas envoyer de message dans le salon configuré.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                await message.channel.send(
                    "⛔ Discord n'a pas pu envoyer la réponse. Réessaie plus tard.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            return


async def setup(bot):
    await bot.add_cog(CommandesPersosCog(bot))
