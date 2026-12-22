## By j6hf - premium.py
## Pas de betises avec mon bot

import os
import asyncio
import logging
import time
import traceback

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import ui
from core.configuration_globale import ACTIVITY_CONFIG
from core.stockage import premium_data, sauvegarder_premium
from core.erreurs import gerer_erreur_permission
from core.langue import langue_serveur

LOGGER = logging.getLogger("mybot.premium")

SUPPORT_GUILD_ID = int(ACTIVITY_CONFIG["support_guild_id"])
PREMIUM_ROLE_ID = int(os.environ.get("PREMIUM_ROLE_ID") or 0)

LIMITE_REGLEMENTS = 3
LIMITE_COMMANDES = 10
LIMITE_TICKETS = 3
LIMITE_NOTIFICATIONS = 3
LIMITE_BACKUPS = 3
LIMITE_BACKUPS_PREMIUM = 6
MAX_SERVEURS_PREMIUM = 3
DELAI_RETRAIT_S = 24 * 60 * 60
COMMANDES_GRATUITES = 3
MESSAGES_GRATUITS = 5
NOTIFICATIONS_GRATUITES = 1

MAX_JOURS_ACTIVITE = 7
MAX_IDS_PAR_JOUR = 5000
PERIODE_SAUVEGARDE_S = 90
PREMIUM_PERSONNE_DUREE = 30 * 24 * 60 * 60
PREMIUM_EXPIRATION_INTERVALLE = 5 * 60

_GENRES = ("actifs", "arr", "dep")


def est_premium_personne(user_id) -> bool:
    from cogs.proprietaire_bot import est_owner_bot

    return est_owner_bot(user_id) or infos_premium_personne(user_id) is not None


def _id_discord_valide(value) -> str | None:
    text = str(value or "")
    if not text.isascii() or not text.isdecimal():
        return None
    try:
        numeric = int(text)
    except ValueError:
        return None
    return str(numeric) if 0 < numeric < 2**64 else None


def _expiration_premium(entree) -> float:
    if not isinstance(entree, dict):
        return 0
    for key in ("RemoveTime", "expire_at"):
        expiration = entree.get(key)
        if isinstance(expiration, (int, float)) and not isinstance(expiration, bool):
            return float(expiration)
        if isinstance(expiration, str) and expiration.strip():
            try:
                return float(expiration)
            except ValueError:
                continue
    date_attribution = entree.get("date")
    if isinstance(date_attribution, (int, float)) and not isinstance(date_attribution, bool):
        return float(date_attribution) + PREMIUM_PERSONNE_DUREE
    return 0


def normaliser_entrees_premium() -> bool:
    personnes = premium_data.get("personnes")
    if not isinstance(personnes, dict):
        premium_data["personnes"] = {}
        return True

    normalisees = {}
    for key, entree in personnes.items():
        if not isinstance(entree, dict):
            normalisees[key] = entree
            continue
        user_id = _id_discord_valide(entree.get("Userid") or key)
        if user_id is None:
            normalisees[key] = entree
            continue
        added_by = entree.get("AddedBy", entree.get("par", ""))
        normalisees[user_id] = {
            "Userid": user_id,
            "RemoveTime": int(_expiration_premium(entree)),
            "AddedBy": str(added_by) if added_by is not None else "",
        }
        if isinstance(entree.get("serveurs"), dict):
            normalisees[user_id]["serveurs"] = entree["serveurs"]

    if normalisees == personnes:
        return False
    premium_data["personnes"] = normalisees
    return True


def infos_premium_personne(user_id):
    uid = _id_discord_valide(user_id)
    if uid is None:
        return None
    now = time.time()
    entree = (premium_data.get("personnes") or {}).get(uid)
    if entree and _expiration_premium(entree) > now:
        return entree
    try:
        from core import premium_store
        managed = premium_store.get_premium(uid)
        if managed:
            return {
                "Userid": uid,
                "RemoveTime": managed["expires_at"],
                "AddedBy": managed["added_by"],
            }
    except Exception as exc:
        LOGGER.error("Lecture Premium globale impossible pour %s : %s", uid, exc)
    return None


def premium_personne_expire_a(user_id):
    entree = infos_premium_personne(user_id)
    return int(_expiration_premium(entree)) if entree else None


def _serveurs_actifs(personne) -> dict:
    serveurs = personne.get("serveurs") if isinstance(personne, dict) else None
    if not isinstance(serveurs, dict):
        return {}
    return {
        str(gid): entree for gid, entree in serveurs.items()
        if isinstance(entree, dict) and entree.get("actif")
    }


def _date_activation(entree) -> int:
    date = entree.get("date")
    return int(date) if isinstance(date, (int, float)) and not isinstance(date, bool) else 0


def serveurs_premium(user_id) -> list:
    uid = _id_discord_valide(user_id)
    if uid is None or not est_premium_personne(uid):
        return []
    personne = (premium_data.get("personnes") or {}).get(uid)
    actifs = sorted(_serveurs_actifs(personne).items(), key=lambda item: _date_activation(item[1]))
    return actifs[:MAX_SERVEURS_PREMIUM]


def retrait_possible_a(entree) -> int:
    return _date_activation(entree) + DELAI_RETRAIT_S


def id_premium_serveur(guild_id):
    gid = _id_discord_valide(guild_id)
    if gid is None:
        return None
    for uid, personne in (premium_data.get("personnes") or {}).items():
        if gid in _serveurs_actifs(personne) and any(gid == lie for lie, _ in serveurs_premium(uid)):
            return str(uid)
    return None


def premium_actif(guild_id) -> bool:
    return id_premium_serveur(guild_id) is not None


def premium_editeur_autorise(guild_id, user_id) -> bool:
    from cogs.proprietaire_bot import est_owner_bot

    if est_owner_bot(user_id):
        return True
    uid = _id_discord_valide(user_id)
    return uid is not None and id_premium_serveur(guild_id) == uid


def verifier_activation(guild_id, user_id) -> str:
    if not est_premium_personne(user_id):
        return "sans_premium"
    titulaire = id_premium_serveur(guild_id)
    if titulaire is not None:
        return "deja" if titulaire == str(user_id) else "autre_compte"
    return "limite" if len(serveurs_premium(user_id)) >= MAX_SERVEURS_PREMIUM else "ok"


def activer_serveur_premium(guild_id, user_id, nom="") -> str:
    gid, uid = _id_discord_valide(guild_id), _id_discord_valide(user_id)
    if gid is None or uid is None:
        return "sans_premium"
    resultat = verifier_activation(gid, uid)
    if resultat != "ok":
        return resultat
    personnes = premium_data.setdefault("personnes", {})
    for autre in personnes.values():
        if isinstance(autre, dict) and isinstance(autre.get("serveurs"), dict):
            autre["serveurs"].pop(gid, None)
    personne = personnes.setdefault(uid, {"Userid": uid, "RemoveTime": 0, "AddedBy": uid})
    if not isinstance(personne.get("serveurs"), dict):
        personne["serveurs"] = {}
    personne["serveurs"][gid] = {"actif": True, "date": int(time.time()), "nom": str(nom)[:100]}
    sauvegarder_premium()
    return "ok"


def delier_serveur_premium(guild_id, user_id) -> bool:
    personne = (premium_data.get("personnes") or {}).get(str(user_id))
    serveurs = personne.get("serveurs") if isinstance(personne, dict) else None
    if not isinstance(serveurs, dict) or serveurs.pop(str(guild_id), None) is None:
        return False
    sauvegarder_premium()
    return True


def infos_premium_serveur(guild_id):
    uid = id_premium_serveur(guild_id)
    if uid is None:
        return None
    entree = _serveurs_actifs(premium_data["personnes"][uid])[str(int(guild_id))]
    return {**entree, "personne_id": uid}


def limite_reglements(guild_id) -> int:
    return LIMITE_REGLEMENTS if premium_actif(guild_id) else 1


def limite_commandes(guild_id) -> int:
    return LIMITE_COMMANDES if premium_actif(guild_id) else COMMANDES_GRATUITES


def limite_messages_enregistres(guild_id) -> int:
    return 10 if premium_actif(guild_id) else MESSAGES_GRATUITS


def limite_ticket_systemes(guild_id) -> int:
    return LIMITE_TICKETS if premium_actif(guild_id) else 1


def limite_notifications(guild_id) -> int:
    return LIMITE_NOTIFICATIONS if premium_actif(guild_id) else NOTIFICATIONS_GRATUITES


def limite_backups_utilisateur(user_id) -> int:
    return LIMITE_BACKUPS_PREMIUM if est_premium_personne(user_id) else LIMITE_BACKUPS


def marqueur_premium_personne(user_id) -> str:
    if not est_premium_personne(user_id):
        return ""
    e = ui.icone("heart") or ui.icone("star")
    return f" {e} **Premium**" if e else " • **Premium**"


def _jour_utc() -> str:
    return discord.utils.utcnow().strftime("%Y-%m-%d")


def _purger_anciens_jours(jours: dict) -> None:
    if not isinstance(jours, dict):
        return
    aujourdhui = discord.utils.utcnow()
    vieux = []
    for cle in jours:
        try:
            import datetime
            j = datetime.date.fromisoformat(str(cle))
            if (aujourdhui.date() - j).days >= MAX_JOURS_ACTIVITE:
                vieux.append(cle)
        except ValueError:
            vieux.append(cle)
    for cle in vieux:
        del jours[cle]


def noter_activite(guild_id, genre: str, user_id) -> None:
    try:
        gid = str(int(guild_id))
        uid = str(int(user_id))
    except (TypeError, ValueError):
        return
    if genre not in _GENRES:
        return

    try:
        jours = (premium_data.setdefault("activite", {}).setdefault(gid, {}))
        cle_jour = _jour_utc()
        jour = jours.get(cle_jour)
        if jour is None:
            jour = jours.setdefault(cle_jour, {})
            _purger_anciens_jours(jours)
        elif len(jours) > MAX_JOURS_ACTIVITE + 1:
            _purger_anciens_jours(jours)
        liste = jour.setdefault(genre, [])
        if uid not in liste and len(liste) < MAX_IDS_PAR_JOUR:
            liste.append(uid)
    except Exception:
        traceback.print_exc()

def stats_activite(guild_id) -> dict:
    try:
        gid = str(int(guild_id))
        import datetime
        jours = (premium_data.get("activite") or {}).get(gid) or {}
        hier = (discord.utils.utcnow().date() - datetime.timedelta(days=1)).isoformat()
        def dedup(genre):
            return len({
                str(u)
                for j in (_jour_utc(), hier)
                for u in ((jours.get(j) or {}).get(genre) or [])
            })
        return {
            "actifs_24h": dedup("actifs"),
            "arrivees_24h": dedup("arr"),
            "departs_24h": dedup("dep"),
        }
    except Exception:
        return {"actifs_24h": 0, "arrivees_24h": 0, "departs_24h": 0}


def _extraire_utilisateur_id(cible: str):
    if cible is None:
        return None
    texte = str(cible).strip()
    for forme in ("<@!", "<@"):
        if texte.startswith(forme) and texte.endswith(">"):
            texte = texte[len(forme):-1]
            break
    texte = texte.strip()
    if texte.isdigit() and len(texte) >= 5:
        return int(texte)
    return None


async def attribuer_role_support(bot, user_id) -> str:
    try:
        guild = bot.get_guild(SUPPORT_GUILD_ID)
        if guild is None:
            return "serveur support indisponible"
        membre = guild.get_member(int(user_id))
        if membre is None:
            return "membre absent du support"
        role = guild.get_role(PREMIUM_ROLE_ID)
        if role is None:
            return "rôle Premium introuvable"
        moi = guild.me
        if not moi.guild_permissions.manage_roles or role >= moi.top_role:
            return "permissions insuffisantes sur le support"
        if role in membre.roles:
            return ""
        await membre.add_roles(role, reason="MonBot : statut Premium Personne")
        return ""
    except discord.Forbidden:
        return "Discord refuse (hiérarchie/permissions)"
    except discord.HTTPException:
        return "erreur Discord (retry possible)"
    except Exception as e:
        return f"erreur interne : {e}"


async def retirer_role_support(bot, user_id) -> str:
    try:
        guild = bot.get_guild(SUPPORT_GUILD_ID)
        if guild is None:
            return "serveur support indisponible"
        membre = guild.get_member(int(user_id))
        if membre is None:
            return ""
        role = guild.get_role(PREMIUM_ROLE_ID)
        if role is None or role not in membre.roles:
            return ""
        moi = guild.me
        if not moi.guild_permissions.manage_roles or role >= moi.top_role:
            return "permissions insuffisantes sur le support"
        await membre.remove_roles(role, reason="MonBot : Premium Personne révoqué")
        return ""
    except discord.Forbidden:
        return "Discord refuse (hiérarchie/permissions)"
    except discord.HTTPException:
        return "erreur Discord (retry possible)"
    except Exception as e:
        return f"erreur interne : {e}"


class LienSupportView(discord.ui.View):
    def __init__(self, url: str):
        super().__init__()
        icone = ui.icone("heart")
        bouton = discord.ui.Button(
            label="Rejoindre le serveur support",
            url=url,
            emoji=icone,
            style=discord.ButtonStyle.link,
        )
        self.add_item(bouton)


def _date_fr(ts) -> str:
    try:
        import datetime
        return datetime.datetime.fromtimestamp(
            float(ts), tz=datetime.timezone.utc).strftime("%d/%m/%Y")
    except Exception:
        return "?"


def _compte_sources_notifications(guild_id) -> int:
    from core.stockage import notifications_data

    root = notifications_data.get(str(guild_id), {})
    sources = root.get("sources", []) if isinstance(root, dict) else []
    return len(sources) if isinstance(sources, list) else 0


def _fonctionnalites_premium() -> list:
    return [
        ("Règlements", f"**{LIMITE_REGLEMENTS} systèmes** de règlement (au lieu d'un)"),
        ("Commandes", f"**{LIMITE_COMMANDES} commandes personnalisées**"),
        ("Tickets", f"**{LIMITE_TICKETS} systèmes de tickets** indépendants — panel web"),
        ("Notifications", f"**{LIMITE_NOTIFICATIONS} sources** YouTube/Twitch — panel web"),
        ("Badges", "**Badges de rôle sur les tickets** (emoji dédié selon le rôle du créateur, plusieurs badges gérables)"),
        ("Statistiques", "**Statistiques d'activité avancées** (actifs / arrivées / départs des dernières 24 h)"),
        ("Images", "**Images personnalisées d’arrivée et de départ** — panel web"),
        ("Backups", f"**{LIMITE_BACKUPS_PREMIUM} sauvegardes par compte** (au lieu de {LIMITE_BACKUPS})"),
        ("Sécurité", "**Rapport de sécurité Premium** `/securite` (historique enrichi, consultation protégée)"),
    ]


async def envoyer_mp_premium_personne(bot, utilisateur) -> bool:
    try:
        if utilisateur is None:
            return False
        from cogs.proprietaire_bot import obtenir_lien_support
        try:
            lien = await obtenir_lien_support(bot)
        except Exception:
            lien = None

        desc = (
            "Un Owner de MonBot vient de t'accorder le statut **Premium Personne**.\n\n"
            "**Tes avantages :**\n"
            f"{ui.COCHE} Rôle **Premium** attribué automatiquement sur le serveur support "
            "(immédiat si tu y es déjà, sinon dès ton arrivée).\n"
            f"{ui.COCHE} Badge **Premium** dans les tickets MonBot : le staff t'identifie "
            "plus rapidement.\n"
            f"{ui.COCHE} Jusqu'à **{LIMITE_BACKUPS_PREMIUM} sauvegardes** de serveurs (au lieu de {LIMITE_BACKUPS}).\n\n"
            "**Comment en profiter ?** Rejoins le serveur support : ton rôle Premium t'attend."
        )

        embed = ui.embed(
            "💜 Statut Premium Personne reçu !",
            desc,
            couleur=ui.VIOLET_LUMINEUX,
        )
        embed.add_field(
            name=ui.champ("Une question ?"),
            value="Ouvre un ticket sur le serveur support : ton statut est déjà visible.",
            inline=False,
        )

        view = LienSupportView(lien) if lien else None
        await utilisateur.send(embed=embed, view=view)
        return True
    except discord.Forbidden:
        return False
    except discord.HTTPException:
        return False
    except Exception:
        traceback.print_exc()
        return False


async def envoyer_mp_premium_serveur(bot, guild, owner_id) -> bool:
    try:
        proprietaire = guild.owner
        if proprietaire is None:
            try:
                proprietaire = await bot.fetch_user(guild.owner_id)
            except Exception:
                proprietaire = None
        if proprietaire is None:
            return False

        fonctions = _fonctionnalites_premium()
        lignes = "\n".join(f"**{nom}** — {det}" for nom, det in fonctions)

        from cogs.proprietaire_bot import obtenir_lien_support
        try:
            lien = await obtenir_lien_support(bot)
        except Exception:
            lien = None

        desc = (
            f"Le serveur **{guild.name}** est lié au Premium Personne de "
            f"<@{owner_id}> (expiration : {_date_fr(premium_personne_expire_a(owner_id))}).\n"
            "Seul ce compte peut modifier les options Premium de ce serveur.\n\n"
            "**Fonctionnalités débloquées :**\n" + lignes + "\n\n"
            "**À savoir :**\n"
            "- Les limites sont contrôlées par le code : impossible de les dépasser.\n"
            "- L'expiration du Premium ne supprime PAS vos configurations (règlements, "
            "commandes, tickets, sauvegardes) : elles restent conservées, et une "
            "réactivation ne perd rien."
        )

        embed = ui.embed(
            "💜 Premium lié au serveur",
            desc,
            couleur=ui.VIOLET_LUMINEUX,
        )
        embed.add_field(name=ui.champ("Serveur"), value=guild.name, inline=True)
        embed.add_field(name=ui.champ("Compte Premium"), value=f"<@{owner_id}>", inline=True)

        view = LienSupportView(lien) if lien else None
        await proprietaire.send(embed=embed, view=view)
        return True
    except discord.Forbidden:
        return False
    except discord.HTTPException:
        return False
    except Exception:
        traceback.print_exc()
        return False


def compte_systemes_reglement(gid: int) -> int:
    try:
        from core.stockage import reglement_config
        conf = reglement_config.get(str(int(gid))) or {}
        n = 1 if (conf.get("titre") or conf.get("raisons") or conf.get("roles_ajout")
                  or conf.get("roles_retrait") or conf.get("salon")) else 0
        sous = conf.get("systemes") or {}
        for num in ("2", "3"):
            s = sous.get(num) or {}
            if s.get("titre") or s.get("raisons") or s.get("roles_ajout") \
                    or s.get("roles_retrait") or s.get("salon"):
                n += 1
        return n
    except Exception:
        return 0


def compte_commandes_perso(gid: int) -> int:
    try:
        from core.stockage import commandes_perso
        conf = commandes_perso.get(str(int(gid))) or {}
        n = 1 if conf.get("nom") else 0
        slots = conf.get("slots") or {}
        for num in ("2", "3"):
            if (slots.get(num) or {}).get("nom"):
                n += 1
        return n
    except Exception:
        return 0


def compte_systemes_tickets(gid: int) -> int:
    try:
        from core.stockage import ticket_config
        conf = ticket_config.get(str(int(gid))) or {}
        n = 1 if (conf.get("titre") or conf.get("raisons")) else 0
        sous = conf.get("systemes") or {}
        for num in ("2", "3"):
            s = sous.get(num) or {}
            if s.get("titre") or s.get("raisons"):
                n += 1
        return n
    except Exception:
        return 0


class PremiumCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._sale = False
        self._legacy_premium_users = set()


    async def cog_load(self):
        premium_data.setdefault("personnes", {})
        premium_data.setdefault("serveurs", {})
        premium_data.setdefault("activite", {})
        legacy = premium_data.pop("abonnements", {})
        if isinstance(legacy, dict):
            self._legacy_premium_users = {
                uid
                for entry in legacy.values()
                if isinstance(entry, dict)
                and (uid := _id_discord_valide(entry.get("user_id"))) is not None
            }
        for user_id in self._legacy_premium_users:
            if est_premium_personne(user_id):
                continue
            for guild_id, entry in list(premium_data["serveurs"].items()):
                if isinstance(entry, dict) and str(entry.get("personne_id")) == user_id:
                    premium_data["serveurs"].pop(guild_id, None)
            personne = (premium_data.get("personnes") or {}).get(str(user_id))
            if isinstance(personne, dict) and isinstance(personne.get("serveurs"), dict):
                personne["serveurs"] = {}
        normaliser_entrees_premium()
        try:
            from core.manager_store import migrate_legacy_premium
            from cogs.proprietaire_bot import est_owner_bot
            migrate_legacy_premium({
                uid: personne for uid, personne in premium_data["personnes"].items()
                if not est_owner_bot(uid)
            })
            for uid, personne in list(premium_data.get("personnes", {}).items()):
                if isinstance(personne, dict):
                    personne.setdefault("serveurs", {})
                    premium_data["personnes"][uid] = personne
        except Exception as exc:
            LOGGER.error("Migration Premium vers Manager impossible : %s", exc)
        sauvegarder_premium()
        self._sauvegarde_periode.start()
        self._expiration_premium.start()

    async def cog_unload(self):
        try:
            self._sauvegarde_periode.cancel()
            self._expiration_premium.cancel()
        except Exception:
            pass

    @tasks.loop(seconds=PREMIUM_EXPIRATION_INTERVALLE)
    async def _expiration_premium(self):
        maintenant = time.time()
        try:
            from cogs.permissions import bot_owners
            from core.manager_store import expire_premium
            managed_expires = expire_premium(conserver=bot_owners())
        except Exception as exc:
            LOGGER.error("Expiration Premium Manager impossible : %s", exc)
            managed_expires = []
        personnes = premium_data.setdefault("personnes", {})
        expires = {
            user_id for user_id, entree in personnes.items()
            if _expiration_premium(entree) <= maintenant
            and not est_premium_personne(user_id)
        }
        dirty = bool(expires)
        for user_id in expires:
            personnes.pop(user_id, None)

        expires.update(managed_expires)
        if not expires and not dirty:
            return
        serveurs = premium_data.setdefault("serveurs", {})
        personnes = premium_data.setdefault("personnes", {})
        for user_id in expires:
            if est_premium_personne(user_id):
                continue
            for guild_id, entree in list(serveurs.items()):
                if isinstance(entree, dict) and str(entree.get("personne_id")) == str(user_id):
                    serveurs.pop(guild_id, None)
            personne = personnes.get(str(user_id))
            if isinstance(personne, dict) and isinstance(personne.get("serveurs"), dict):
                personne["serveurs"] = {}
                personnes[str(user_id)] = personne
            try:
                await retirer_role_support(self.bot, int(user_id))
            except (TypeError, ValueError):
                pass
            try:
                utilisateur = self.bot.get_user(int(user_id))
                if utilisateur is None:
                    utilisateur = await self.bot.fetch_user(int(user_id))
                await utilisateur.send(
                    "Ton accès Premium MonBot a expiré ou a été résilié. "
                    "Les avantages Premium sont suspendus."
                )
            except (discord.Forbidden, discord.HTTPException, TypeError, ValueError):
                pass
        if dirty:
            sauvegarder_premium()

    @_expiration_premium.before_loop
    async def _avant_expiration_premium(self):
        await self.bot.wait_until_ready()


    async def cog_check(self, ctx: commands.Context) -> bool:
        try:
            from cogs.proprietaire_bot import est_owner_bot
            return est_owner_bot(ctx.author.id)
        except Exception:
            return False

    async def cog_before_invoke(self, ctx: commands.Context):
        try:
            from cogs.proprietaire_bot import est_owner_bot
            if est_owner_bot(ctx.author.id):
                await ctx.message.delete()
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass
        except Exception:
            pass

    async def _journaliser(self, ctx: commands.Context, action: str,
                           detail: str = "", ok: bool = True):
        try:
            from core import smartlog
            smartlog.noter(
                ctx.guild.id if ctx.guild is not None else None,
                "owner", ctx.author.id, action, "ok" if ok else "ko",
                (detail or "")[:200],
            )
        except Exception:
            pass
        try:
            from cogs.proprietaire_bot import log_owner, embed_action_owner
            await log_owner(self.bot, embed_action_owner(ctx.author, action, detail, ok))
        except Exception:
            pass

    async def _confirmer_mp(self, ctx: commands.Context, titre: str, texte: str):
        try:
            mp = ui.embed(titre, texte, signature=True)
            await ctx.author.send(embed=mp)
        except (discord.Forbidden, discord.HTTPException, ValueError):
            pass
        except Exception:
            pass


    @commands.group(name="add", invoke_without_command=True)
    async def add_group(self, ctx: commands.Context):
        await self._journaliser(ctx, "=add", "sous-commande manquante (utilise =add premium)", ok=False)

    @add_group.command(name="premium")
    async def add_premium(self, ctx: commands.Context, cible: str = None):
        action = "=add premium"

        if not cible:
            await self._journaliser(ctx, action, "cible manquante", ok=False)
            return

        uid = _extraire_utilisateur_id(cible)
        if uid is None:
            await self._journaliser(ctx, action, f"cible invalide : {cible!r}", ok=False)
            return

        personnes = premium_data.setdefault("personnes", {})
        if est_premium_personne(uid):
            await self._journaliser(ctx, action, f"{uid} est déjà Premium Personne (aucun doublon)", ok=False)
            return

        maintenant = int(time.time())
        personnes[str(uid)] = {
            "Userid": str(uid),
            "RemoveTime": maintenant + PREMIUM_PERSONNE_DUREE,
            "AddedBy": str(ctx.author.id),
        }
        sauvegarder_premium()

        utilisateur = None
        try:
            utilisateur = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
        except Exception:
            utilisateur = None
        mp_ok = await envoyer_mp_premium_personne(self.bot, utilisateur)

        role_note = await attribuer_role_support(self.bot, uid)

        try:
            from cogs.proprietaire_bot import ajouter_historique_utilisateur
            ajouter_historique_utilisateur(uid, "premium", "Statut Premium Personne accordé", ctx.author.id)
        except Exception:
            pass

        detail = f"Premium Personne accordé à {uid} — MP: {'✓' if mp_ok else '✗'}" \
                 + (f" — rôle support: {role_note}" if role_note else " — rôle support: ✓")
        await self._journaliser(ctx, action, detail)

        await self._confirmer_mp(
            ctx, "Premium accordé",
            f"Vous avez bien ajouté le statut **Premium Personne** à "
            f"{'<@' + str(uid) + '>'} pour 30 jours.")


    @commands.group(name="remove", invoke_without_command=True)
    async def remove_group(self, ctx: commands.Context):
        await self._journaliser(ctx, "=remove", "sous-commande manquante (utilise =remove premium)", ok=False)

    @remove_group.command(name="premium")
    async def remove_premium(self, ctx: commands.Context, cible: str = None):
        action = "=remove premium"

        if not cible:
            await self._journaliser(ctx, action, "cible manquante", ok=False)
            return

        uid = _extraire_utilisateur_id(cible)
        if uid is None:
            await self._journaliser(ctx, action, f"cible invalide : {cible!r}", ok=False)
            return

        personnes = premium_data.setdefault("personnes", {})
        if str(uid) not in personnes:
            await self._journaliser(ctx, action, f"{uid} n'est pas Premium Personne", ok=False)
            return

        del personnes[str(uid)]
        sauvegarder_premium()

        role_note = await retirer_role_support(self.bot, uid)

        try:
            from cogs.proprietaire_bot import ajouter_historique_utilisateur
            ajouter_historique_utilisateur(uid, "premium", "Statut Premium Personne retiré", ctx.author.id)
        except Exception:
            pass

        detail = f"Premium Personne retiré à {uid}" \
                 + (f" — rôle support: {role_note}" if role_note else " — rôle support: ✓")
        await self._journaliser(ctx, action, detail)

        await self._confirmer_mp(
            ctx, "Premium retiré",
            f"Vous avez bien retiré le statut **Premium Personne** à "
            f"{'<@' + str(uid) + '>'}.")


    @commands.group(name="premium", invoke_without_command=True)
    async def premium_group(self, ctx: commands.Context):
        personnes = premium_data.get("personnes") or {}
        personnes_actives = sum(est_premium_personne(uid) for uid in personnes)
        lies = sum(len(serveurs_premium(uid)) for uid in personnes)

        desc = (
            f"**Premium Personne :** {personnes_actives} compte(s) actif(s).\n"
            f"**Serveurs Premium :** {lies}."
        )

        if ctx.guild is not None:
            infos = infos_premium_serveur(ctx.guild.id)
            if infos and infos.get("actif"):
                expiration = premium_personne_expire_a(infos.get("personne_id"))
                statut = (
                    f"✅ **Actif** pour <@{infos.get('personne_id')}> "
                    f"jusqu'au {_date_fr(expiration)}."
                )
            else:
                statut = "❌ Aucun compte Premium n'a lié ce serveur."

            desc += (
                f"\n\n**Ce serveur :** {statut}"
                f"\n**Limites actuelles :** {compte_systemes_reglement(ctx.guild.id)}/{limite_reglements(ctx.guild.id)} "
                f"règlement(s) • {compte_commandes_perso(ctx.guild.id)}/{limite_commandes(ctx.guild.id)} "
                f"commande(s) • {compte_systemes_tickets(ctx.guild.id)}/{limite_ticket_systemes(ctx.guild.id)} "
                f"système(s) de tickets"
            )

        embed = ui.embed("Premium — MonBot", desc, sous_titre="Premium")
        await ctx.send(embed=embed)

    @premium_group.command(name="on")
    async def premium_on(self, ctx: commands.Context):
        action = "=premium on"

        if ctx.guild is None:
            await self._journaliser(ctx, action, "commande utilisée hors serveur (aucun serveur cible)", ok=False)
            return

        guild = ctx.guild
        if id_premium_serveur(guild.id):
            await self._journaliser(ctx, action, f"{guild.id} : déjà lié à un compte Premium", ok=False)
            return
        await self._journaliser(
            ctx, action,
            "Le titulaire du Premium active le serveur avec /activer-premium.",
            ok=False,
        )
        await self._confirmer_mp(
            ctx, "Activation Premium",
            "L'activation Premium se fait manuellement après accord avec l'équipe MonBot. "
            "Une fois le compte activé, son titulaire lance `/activer-premium` sur ce serveur.")

    @premium_group.command(name="off")
    async def premium_off(self, ctx: commands.Context):
        action = "=premium off"

        if ctx.guild is None:
            await self._journaliser(ctx, action, "commande utilisée hors serveur (aucun serveur cible)", ok=False)
            return

        guild = ctx.guild
        uid = id_premium_serveur(guild.id)
        if uid is None:
            await self._journaliser(ctx, action, f"{guild.id} : serveur non Premium (rien à désactiver)", ok=False)
            return
        delier_serveur_premium(guild.id, uid)
        await self._journaliser(
            ctx, action,
            f"{guild.id} ({guild.name}) : Premium désactivé — configurations et données conservées")

        await self._confirmer_mp(
            ctx, "Premium désactivé",
            f"Vous avez bien retiré le lien Premium de **{guild.name}** "
            "(configurations conservées).")


    @commands.Cog.listener()
    async def on_ready(self):
        guild = self.bot.get_guild(SUPPORT_GUILD_ID)
        if guild is None:
            return
        for user_id in self._legacy_premium_users:
            if est_premium_personne(user_id):
                continue
            note = await retirer_role_support(self.bot, int(user_id))
            if note:
                LOGGER.error("Ancien rôle Premium non retiré pour %s : %s", user_id, note)
        self._legacy_premium_users.clear()
        for member in guild.members:
            if member.bot or not est_premium_personne(member.id):
                continue
            async def _attribuer(mid=member.id):
                note = await attribuer_role_support(self.bot, mid)
                if note:
                    LOGGER.warning(
                        "Rôle Premium non attribué à %s sur le support : %s",
                        mid,
                        note,
                    )
            asyncio.create_task(_attribuer())

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.guild.id == SUPPORT_GUILD_ID and est_premium_personne(member.id):
            async def _attribuer():
                note = await attribuer_role_support(self.bot, member.id)
                if note:
                    print(f"⚠️ Premium : rôle non attribué à {member.id} sur le support : {note}")
            asyncio.create_task(_attribuer())

        if premium_actif(member.guild.id) and not member.bot:
            noter_activite(member.guild.id, "arr", member.id)
            self._sale = True

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if premium_actif(member.guild.id) and not member.bot:
            noter_activite(member.guild.id, "dep", member.id)
            self._sale = True

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        try:
            if message.guild is None or message.author.bot:
                return
            guild_id = message.guild.id
            if not premium_actif(guild_id):
                return
            noter_activite(guild_id, "actifs", message.author.id)
            self._sale = True
        except Exception:
            traceback.print_exc()


    @tasks.loop(seconds=PERIODE_SAUVEGARDE_S)
    async def _sauvegarde_periode(self):
        try:
            if self._sale:
                sauvegarder_premium()
                self._sale = False
        except Exception as e:
            print(f"⚠️ Premium : sauvegarde périodique impossible : {e}")

    @_sauvegarde_periode.before_loop
    async def _avant_sauvegarde(self):
        await self.bot.wait_until_ready()


_DISCLAIMER_SECURITE = (
    "Ce rapport reflète uniquement ce que le bot a détecté ou fait. "
    "Aucun système ne protège de tous les raids : garde une équipe humaine vigilante."
)

_TYPE_SECURITE = {
    "raid": "Raid",
    "nuke": "Nuke",
    "lockdown": "Verrouillage",
    "mass_ban": "Bannissements massifs",
    "mass_delete": "Suppressions massives",
    "masse_kick": "Expulsions massives",
    "alerte": "Alertes",
    "sanction": "Sanctions",
    "renfort": "Renfort",
    "webhook": "Webhook suspect",
    "bot": "Bots",
    "whitelist": "Whitelist",
}


def _rapport_securite_embed(guild: discord.Guild) -> discord.Embed:
    try:
        from securite.stockage import lire_historique
        events = lire_historique(guild.id, limite=300)
    except Exception:
        events = []

    if not events:
        return ui.embed(
            "Rapport de sécurité — Premium",
            "Aucun événement de sécurité enregistré.\n\n"
            + _DISCLAIMER_SECURITE,
            sous_titre="Sécurité",
        )

    compte = {}
    for ev in events:
        compte[ev.get("type", "?")] = compte.get(ev.get("type", "?"), 0) + 1

    lignes_types = " • ".join(
        f"{_TYPE_SECURITE.get(t, t)} **{n}**"
        for t, n in sorted(compte.items(), key=lambda i: -i[1])
    )

    dernieres = events[:20]
    lignes = []
    for ev in dernieres:
        stamp = _date_fr(ev.get("t"))
        type_lu = _TYPE_SECURITE.get(ev.get("type"), str(ev.get("type")))
        texte = str(ev.get("texte", ""))[:120]
        lignes.append(f"`{stamp}` **{type_lu}** — {texte}")

    embed = ui.embed(
        "Rapport de sécurité — Premium",
        f"**Types relevés** (historique complet) :\n{lignes_types}\n\n"
        f"**{len(dernieres)} derniers événements :**\n" + "\n".join(lignes),
        sous_titre=f"Sécurité — {guild.name}",
    )
    embed.add_field(name=ui.champ("Limite"), value=_DISCLAIMER_SECURITE, inline=False)
    return embed


@app_commands.command(
    name="securite",
    description="Rapport de sécurité (avantage Premium)")
@app_commands.guild_only()
async def securite_command(interaction: discord.Interaction):

    if not premium_editeur_autorise(interaction.guild_id, interaction.user.id):
        await interaction.response.send_message(
            f"{ui.CROIX} Le rapport de sécurité est un avantage "
            "Premium et seul le compte Premium lié à ce serveur peut le consulter.",
            ephemeral=True)
        return

    embed = _rapport_securite_embed(interaction.guild)
    await interaction.response.send_message(embed=embed, ephemeral=True)


securite_command.error(gerer_erreur_permission)


TEXTES_ACTIVATION = {
    "fr": {
        "titre": "Activer Premium",
        "question": "Êtes-vous sûr de vouloir mettre **{serveur}** dans la liste des serveurs Premium ?",
        "liste": "Vous pourrez :",
        "avantages": (
            "configurer {reglements} règlements au lieu d'un",
            "créer {commandes} commandes personnalisées au lieu de {commandes_gratuites}",
            "enregistrer 10 messages au lieu de {messages_gratuits}",
            "suivre {notifications} chaînes YouTube ou Twitch au lieu d'une",
            "mettre vos images sur les arrivées, les départs et les tickets",
            "afficher des badges de rôle dans les tickets",
            "voir les statistiques d'activité et le rapport `/securite`",
        ),
        "places": "Places utilisées : {utilisees}/{maximum}. Le retrait se fait dans les paramètres du panel, "
                  "24 heures après l'activation.",
        "confirmer": "Confirmer",
        "annuler": "Annuler",
        "ok": "**{serveur}** est maintenant Premium. Places utilisées : {utilisees}/{maximum}.",
        "annule": "Activation annulée. Rien n'a changé.",
        "expire": "La demande a expiré. Relancez `/activer-premium`.",
        "sans_premium": "Votre compte n'a pas de Premium actif.",
        "deja": "Ce serveur est déjà dans votre liste Premium.",
        "autre_compte": "Ce serveur est déjà Premium grâce à un autre compte.",
        "limite": "Vos {maximum} places sont prises. Retirez un serveur dans les paramètres du panel.",
        "permission": "Il faut la permission « Gérer le serveur » pour activer Premium ici.",
    },
    "en": {
        "titre": "Activate Premium",
        "question": "Are you sure you want to add **{serveur}** to your Premium servers?",
        "liste": "You will be able to:",
        "avantages": (
            "set up {reglements} rule sets instead of one",
            "create {commandes} custom commands instead of {commandes_gratuites}",
            "save 10 messages instead of {messages_gratuits}",
            "follow {notifications} YouTube or Twitch channels instead of one",
            "use your own images for arrivals, departures and tickets",
            "show role badges in tickets",
            "view activity statistics and the `/securite` report",
        ),
        "places": "Slots used: {utilisees}/{maximum}. You can remove a server in the panel settings, "
                  "24 hours after activation.",
        "confirmer": "Confirm",
        "annuler": "Cancel",
        "ok": "**{serveur}** is now Premium. Slots used: {utilisees}/{maximum}.",
        "annule": "Activation cancelled. Nothing has changed.",
        "expire": "The request has expired. Run `/activer-premium` again.",
        "sans_premium": "Your account has no active Premium.",
        "deja": "This server is already in your Premium list.",
        "autre_compte": "This server is already Premium through another account.",
        "limite": "Your {maximum} slots are taken. Remove a server in the panel settings.",
        "permission": "You need the “Manage Server” permission to activate Premium here.",
    },
}


def _texte_activation(guild, user_id, cle) -> str:
    return TEXTES_ACTIVATION[langue_serveur(guild.id)][cle].format(
        serveur=discord.utils.escape_markdown(guild.name),
        utilisees=len(serveurs_premium(user_id)),
        maximum=MAX_SERVEURS_PREMIUM,
    )


def _embed_activation(guild, user_id, cle) -> discord.Embed:
    titre = TEXTES_ACTIVATION[langue_serveur(guild.id)]["titre"]
    couleur = {"ok": ui.SUCCES, "annule": ui.VIOLET, "expire": ui.VIOLET}.get(cle, ui.ERREUR)
    return ui.embed(titre, _texte_activation(guild, user_id, cle), couleur=couleur)


def _embed_confirmation(guild, user_id) -> discord.Embed:
    textes = TEXTES_ACTIVATION[langue_serveur(guild.id)]
    avantages = "\n".join(
        "- " + avantage.format(
            reglements=LIMITE_REGLEMENTS,
            commandes=LIMITE_COMMANDES,
            commandes_gratuites=COMMANDES_GRATUITES,
            messages_gratuits=MESSAGES_GRATUITS,
            notifications=LIMITE_NOTIFICATIONS,
        )
        for avantage in textes["avantages"]
    )
    embed = ui.embed(
        textes["titre"],
        f"{_texte_activation(guild, user_id, 'question')}\n\n**{textes['liste']}**\n{avantages}\n\n"
        f"{_texte_activation(guild, user_id, 'places')}",
        couleur=ui.VIOLET_LUMINEUX,
    )
    if guild.icon is not None:
        embed.set_thumbnail(url=guild.icon.url)
    return embed


def _etat_activation(interaction: discord.Interaction) -> str:
    permissions = interaction.user.guild_permissions
    if not (permissions.manage_guild or permissions.administrator):
        return "permission"
    return verifier_activation(interaction.guild.id, interaction.user.id)


class ConfirmationPremiumView(discord.ui.View):
    def __init__(self, guild, user_id: int):
        super().__init__(timeout=120)
        self.guild = guild
        self.user_id = user_id
        self.origine = None
        textes = TEXTES_ACTIVATION[langue_serveur(guild.id)]
        self.confirmer.label = textes["confirmer"]
        self.annuler.label = textes["annuler"]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.user_id

    async def _terminer(self, interaction, cle):
        self.stop()
        await interaction.response.edit_message(
            embed=_embed_activation(self.guild, self.user_id, cle), view=None
        )

    @discord.ui.button(style=discord.ButtonStyle.success)
    async def confirmer(self, interaction: discord.Interaction, _button):
        cle = _etat_activation(interaction)
        if cle == "ok":
            cle = activer_serveur_premium(self.guild.id, self.user_id, self.guild.name)
        if cle == "ok":
            LOGGER.info("Premium activé sur le serveur %s par %s.", self.guild.id, self.user_id)
        await self._terminer(interaction, cle)

    @discord.ui.button(style=discord.ButtonStyle.secondary)
    async def annuler(self, interaction: discord.Interaction, _button):
        await self._terminer(interaction, "annule")

    async def on_timeout(self):
        if self.origine is None:
            return
        try:
            await self.origine.edit_original_response(
                embed=_embed_activation(self.guild, self.user_id, "expire"), view=None
            )
        except discord.HTTPException:
            pass


@app_commands.command(
    name="activer-premium",
    description="Ajoute ce serveur à tes serveurs Premium (3 maximum)")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def activer_premium_command(interaction: discord.Interaction):
    etat = _etat_activation(interaction)
    if etat != "ok":
        await interaction.response.send_message(
            embed=_embed_activation(interaction.guild, interaction.user.id, etat), ephemeral=True
        )
        return
    view = ConfirmationPremiumView(interaction.guild, interaction.user.id)
    await interaction.response.send_message(
        embed=_embed_confirmation(interaction.guild, interaction.user.id), view=view, ephemeral=True
    )
    view.origine = interaction


activer_premium_command.error(gerer_erreur_permission)


async def config_premium(interaction: discord.Interaction):
    gid = interaction.guild_id
    infos = infos_premium_serveur(gid)
    actif = bool(infos and infos.get("actif"))

    lignes_limites = (
        f"**Règlements :** {compte_systemes_reglement(gid)}/{limite_reglements(gid)}\n"
        f"**Commandes personnalisées :** {compte_commandes_perso(gid)}/{limite_commandes(gid)}\n"
        f"**Systèmes de tickets :** {compte_systemes_tickets(gid)}/{limite_ticket_systemes(gid)}"
        f"\n**Sources de notification :** "
        f"{_compte_sources_notifications(gid)}/{limite_notifications(gid)}"
    )

    if actif:
        fonctions = _fonctionnalites_premium()
        liste = "\n".join(f"**{nom}** — {det}" for nom, det in fonctions)
        personne_id = infos.get("personne_id")
        expiration = premium_personne_expire_a(personne_id)
        desc = (
            f"✅ Ce serveur est lié au Premium de <@{personne_id}> "
            f"(expiration : {_date_fr(expiration)}).\n"
            "Seul ce compte peut modifier les options Premium de ce serveur.\n\n"
            f"**Avantages débloqués :**\n{liste}\n\n"
            f"**Utilisation actuelle :**\n{lignes_limites}\n\n"
            "Les autres administrateurs peuvent continuer à gérer les options non Premium."
        )
        couleur = ui.VIOLET_LUMINEUX
    else:
        desc = (
            f"Ce serveur est **non Premium**.\n\n"
            f"Un compte Premium peut activer {MAX_SERVEURS_PREMIUM} serveurs. Lance `/activer-premium` ici "
            "pour débloquer, jusqu'à l'expiration du compte :\n"
            f"- **{LIMITE_REGLEMENTS}** systèmes de règlement (au lieu d'un)\n"
            f"- **{LIMITE_COMMANDES}** commandes personnalisées (au lieu de trois)\n"
            f"- **{LIMITE_TICKETS}** systèmes de tickets indépendants (au lieu d'un)\n"
            f"- **{LIMITE_NOTIFICATIONS}** sources de notification YouTube/Twitch\n"
            f"- **{LIMITE_BACKUPS_PREMIUM}** sauvegardes par compte (au lieu de {LIMITE_BACKUPS})\n"
            "- Statistiques d'activité avancées\n"
            "- Rapport de sécurité `/securite`"
        )
        couleur = ui.VIOLET

    embed = ui.embed("Premium — MonBot", desc, sous_titre="Premium", couleur=couleur)
    await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(PremiumCog(bot))

