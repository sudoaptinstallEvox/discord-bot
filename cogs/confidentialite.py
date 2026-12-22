## By j6hf - confidentialite.py
## Pas de betises avec mon bot

import io
import json

import discord
from discord import app_commands

from core import ui
from core.erreurs import gerer_erreur_permission

from core import stockage as storage


def collecter_donnees_utilisateur(guild_id: int, user_id: int) -> dict:

    gid = str(guild_id)
    uid = str(user_id)
    donnees = {}

    try:
        from cogs.niveaux import niveaux_xp
        xp = (niveaux_xp.get(gid) or {}).get(uid)
        if xp is not None:
            donnees["niveaux_xp"] = xp
    except Exception:
        pass

    economie = storage.economie_data.get(gid)
    membres_economie = economie.get("membres") if isinstance(economie, dict) else None
    compte = membres_economie.get(uid) if isinstance(membres_economie, dict) else None
    if isinstance(compte, dict):
        donnees["economie"] = compte

    conf = storage.prise_service_data.get(gid) or {}
    membre = (conf.get("membres") or {}).get(uid)
    if membre:
        donnees["prise_de_service"] = membre

    conf = storage.invitations_data.get(gid) or {}
    if isinstance(conf.get("invites"), dict):
        si_inviteur = conf["invites"].get(uid)
        if si_inviteur:
            donnees["invitations_par_moi"] = si_inviteur
        inviters = []
        for code, info in conf["invites"].items():
            membres = (info or {}).get("membres") or {}
            if isinstance(membres, dict) and uid in membres:
                inviters.append(code)
        if inviters:
            donnees["invites_par"] = inviters

    conf = storage.avis_config.get(gid) or {}
    avis_ecrites, avis_recues = [], []
    if isinstance(conf.get("avis"), dict):
        for cible, liste in conf["avis"].items():
            for avis in liste or []:
                if str(avis.get("auteur_id", "")) == uid:
                    avis_ecrites.append(avis)
                if str(cible) == uid:
                    avis_recues.append(avis)
    if avis_ecrites:
        donnees["avis_ecrites"] = avis_ecrites
    if avis_recues:
        donnees["avis_recues"] = avis_recues

    data = storage.absences_data.get(gid) or {}
    demandes = []
    for d in (data.get("demandes") or {}).values():
        if isinstance(d, dict) and str(d.get("membre_id", "")) == uid:
            demandes.append(d)
    if demandes:
        donnees["absences"] = demandes

    tickets = [
        t for t in storage.tickets_data.values()
        if isinstance(t, dict) and str(t.get("guild_id", "")) == gid
        and str(t.get("createur_id", "")) == uid
    ]
    if tickets:
        donnees["tickets_ouverts"] = tickets

    archives = [
        t for t in (storage.tickets_archives.get(gid) or [])
        if isinstance(t, dict) and str(t.get("createur", "")) == uid
    ]
    if archives:
        donnees["tickets_archives"] = archives

    participations = {}
    for nom, source in (("evenements", storage.evenements_data),
                        ("giveaways", storage.giveaways_data),
                        ("sondages", storage.sondages_data)):
        trouves = []
        for id_entree, entree in (source.get(gid) or {}).items():
            if isinstance(entree, dict) and uid in (entree.get("participants") or []):
                trouves.append(id_entree)
        if trouves:
            participations[nom] = trouves
    if participations:
        donnees["participations"] = participations

    conf = storage.reglement_config.get(gid) or {}
    accepte = False
    if uid in (str(x) for x in (conf.get("acceptations") or [])):
        accepte = True
    sous = conf.get("systemes") or {}
    if isinstance(sous, dict):
        for slot in sous.values():
            if isinstance(slot, dict) and uid in (str(x) for x in (slot.get("acceptations") or [])):
                accepte = True
    if accepte:
        donnees["reglement_accepte"] = True

    try:
        from cogs.premium import infos_premium_personne as _infos_premium
        if _infos_premium(user_id):
            donnees["premium_personne"] = dict(_infos_premium(user_id))
    except Exception:
        pass

    if uid in (storage.whitelist_data.get(gid) or {}):
        donnees["whitelist_securite"] = True

    return donnees


def purger_utilisateur(guild_id: int, user_id: int) -> dict:
    gid = str(guild_id)
    uid = str(user_id)
    resultat = {}

    try:
        from cogs.niveaux import purger_utilisateur as purge_niveaux
        resultat["niveaux"] = purge_niveaux(guild_id, user_id)
    except Exception as e:
        print(f"⚠️ Purge utilisateur {uid} : niveaux : {e}")

    try:
        from cogs.economie import purger_utilisateur as purge_economie
        resultat["economie"] = purge_economie(guild_id, user_id)
    except Exception as e:
        print(f"⚠️ Purge utilisateur {uid} : économie : {e}")

    n = 0
    conf = storage.prise_service_data.get(gid) or {}
    membres = conf.get("membres") or {}
    if isinstance(membres, dict) and uid in membres:
        del membres[uid]
        n += 1
    resultat["prise_de_service"] = n

    n = 0
    conf = storage.invitations_data.get(gid) or {}
    invites = conf.get("invites")
    if isinstance(invites, dict):
        if uid in invites:
            del invites[uid]
            n += 1
        for info in invites.values():
            membres_inv = (info or {}).get("membres")
            if isinstance(membres_inv, dict) and uid in membres_inv:
                del membres_inv[uid]
                n += 1
    resultat["invitations"] = n

    n = 0
    conf = storage.avis_config.get(gid) or {}
    avis = conf.get("avis")
    if isinstance(avis, dict):
        if uid in avis:
            n += len(avis[uid] or [])
            del avis[uid]
        for liste in avis.values():
            if isinstance(liste, list):
                restants = [a for a in liste if str(a.get("auteur_id", "")) != uid]
                if len(restants) != len(liste):
                    n += len(liste) - len(restants)
                    liste[:] = restants
    resultat["avis"] = n

    n = 0
    conf = storage.suggestions_data.get(gid) or {}
    suggs = conf.get("suggestions")
    if isinstance(suggs, dict):
        for sid, s in list(suggs.items()):
            if not isinstance(s, dict):
                continue
            if str(s.get("auteur_id", "")) == uid:
                del suggs[sid]
                n += 1
                continue
            votes = s.get("votes")
            if isinstance(votes, dict) and uid in votes:
                del votes[uid]
                n += 1
    resultat["suggestions"] = n

    n = 0
    conf = storage.reglement_config.get(gid) or {}
    acceptations = conf.get("acceptations")
    if isinstance(acceptations, list) and uid in (str(x) for x in acceptations):
        conf["acceptations"] = [x for x in acceptations if str(x) != uid]
        n += 1
    sous = conf.get("systemes")
    if isinstance(sous, dict):
        for slot in sous.values():
            if not isinstance(slot, dict):
                continue
            acc = slot.get("acceptations")
            if isinstance(acc, list) and uid in (str(x) for x in acc):
                slot["acceptations"] = [x for x in acc if str(x) != uid]
                n += 1
    resultat["reglement"] = n

    n = 0
    vait = (storage.premium_data.get("activite") or {}).get(gid) or {}
    if isinstance(vait, dict):
        for jour in vait.values():
            if not isinstance(jour, dict):
                continue
            for genre in ("actifs", "arr", "dep"):
                liste = jour.get(genre)
                if isinstance(liste, list) and uid in (str(x) for x in liste):
                    jour[genre] = [x for x in liste if str(x) != uid]
                    n += 1
    resultat["premium_activite"] = n
    n = 0
    data = storage.absences_data.get(gid) or {}
    demandes = data.get("demandes")
    if isinstance(demandes, dict):
        for did, d in list(demandes.items()):
            if not isinstance(d, dict):
                continue
            if str(d.get("membre_id", "")) == uid:
                del demandes[did]
                n += 1
                continue
            if str(d.get("decideur") or "") == uid:
                d["decideur"] = None
                n += 1
            hist = d.get("historique")
            if isinstance(hist, list):
                restants = [
                    h for h in hist
                    if not (isinstance(h, dict) and str(h.get("par") or "") == uid)
                ]
                if len(restants) != len(hist):
                    n += len(hist) - len(restants)
                    d["historique"] = restants
    resultat["absences"] = n

    n = 0
    for cle, t in list(storage.tickets_data.items()):
        if (isinstance(t, dict) and str(t.get("guild_id", "")) == gid
                and str(t.get("createur_id", "")) == uid):
            del storage.tickets_data[cle]
            n += 1
    ticket_archives = storage.tickets_archives.get(gid)
    if isinstance(ticket_archives, list):
        restants = [t for t in ticket_archives
                    if not (isinstance(t, dict) and str(t.get("createur", "")) == uid)]
        n += len(ticket_archives) - len(restants)
        for t in restants:
            if isinstance(t, dict) and str(t.get("assigne") or "") == uid:
                t["assigne"] = None
        storage.tickets_archives[gid] = restants
    resultat["tickets"] = n

    n = 0
    for source in (storage.evenements_data, storage.giveaways_data, storage.sondages_data):
        conf = source.get(gid)
        if not isinstance(conf, dict):
            continue
        for entree in conf.values():
            participants = (entree or {}).get("participants")
            if isinstance(participants, list) and uid in (str(x) for x in participants):
                entree["participants"] = [x for x in participants if str(x) != uid]
                n += 1
    resultat["participations"] = n

    n = 0
    conf = storage.whitelist_data.get(gid) or {}
    if uid in conf:
        del conf[uid]
        n += 1
    resultat["securite"] = n

    try:
        from securite.stockage import purger_utilisateur as purge_securite_user
        resultat["securite"] = purge_securite_user(guild_id, user_id)
    except Exception as e:
        print(f"⚠️ Purge utilisateur {uid} : securite : {e}")

    n = 0
    items = storage.smartlogs.get("items")
    if isinstance(items, list):
        restants = [
            it for it in items
            if not (isinstance(it, dict) and str(it.get("acteur") or "") == uid)
        ]
        if len(restants) != len(items):
            n += len(items) - len(restants)
            storage.smartlogs["items"] = restants
    resultat["journal"] = n

    try:
        from core.stockage_sauvegardes import purger_messages_utilisateur as purge_backups_msg
        resultat["backups_messages"] = purge_backups_msg(guild_id, user_id)
    except Exception as e:
        print(f"⚠️ Purge utilisateur {uid} : backups : {e}")

    storage.flush_maintenant()

    try:
        from core.fichiers_serveur import mongodb_enabled
        if not mongodb_enabled():
            from core.base_serveur import checkpoint_server_database
            checkpoint_server_database(guild_id)
    except Exception as e:
        print(f"⚠️ Base de reprise après purge utilisateur : {e}")

    return resultat


def purger_serveur(guild_id, conserver_database: bool = False) -> int:
    total = 0

    from core.fichiers_serveur import (
        marquer_serveur_actif,
        marquer_serveur_inactif,
        mongodb_enabled,
    )
    if conserver_database:
        marquer_serveur_inactif(guild_id)
        if mongodb_enabled():
            return total
    else:
        marquer_serveur_actif(guild_id)

    if not conserver_database:
        from core.tickets_persistants import supprimer_instantanes_serveur
        total += supprimer_instantanes_serveur(guild_id)

    try:
        total += storage.purger_serveur(guild_id)
    except Exception as e:
        print(f"⚠️ Purge serveur {guild_id} (storage) : {e}")

    try:
        from cogs.niveaux import purger_serveur as purge_niveaux
        total += purge_niveaux(guild_id)
    except Exception as e:
        print(f"⚠️ Purge serveur {guild_id} (niveaux) : {e}")

    try:
        from securite.stockage import purger_serveur as purge_securite
        total += purge_securite(guild_id)
    except Exception as e:
        print(f"⚠️ Purge serveur {guild_id} (securite) : {e}")

    try:
        from core.stockage_sauvegardes import purger_serveur as purge_backups
        total += purge_backups(guild_id)
    except Exception as e:
        print(f"⚠️ Purge serveur {guild_id} (backups) : {e}")

    try:
        from core.base_serveur import delete_server_database, purge_ticket_images
        total += purge_ticket_images(guild_id)
        if not conserver_database and delete_server_database(guild_id):
            total += 1
    except Exception as e:
        print(f"⚠️ Purge serveur {guild_id} (base isolée) : {e}")

    return total


CATEGORIES_STOCKEES = [
    ("Profil de staff", "Prise de service, absences, avis (sur toi ou écrites par toi)."),
    ("XP de niveaux", "Points d'XP accumulés dans les salons (si le système est activé)."),
    ("Économie", "Solde, récompenses quotidiennes, activité et badges achetés."),
    ("Invitations", "Qui t'a invité / les invitations que TU as créées (compteurs)."),
    ("Participations", "Événements, giveaways, sondages auxquels tu as participé."),
    ("Tickets", "Métadonnées (créateur, priorité) — le contenu reste sur Discord."),
    ("Sécurité", "Acceptation du règlement, éventuelle liste blanche d'administration."),
    ("Sauvegardes serveur (Premium)", "Les snapshots « Messages des salons » de /backup "
     "peuvent contenir des messages écrits ici. Ils restent dans le stockage serveur "
     "après le départ du bot, et « Supprimer » ci-dessous retire TES messages de ces snapshots."),
]


def _verifier_purge_globale(user_id: int) -> str | None:
    try:
        from cogs.proprietaire_bot import est_owner_bot
    except Exception:
        return "Action indisponible pour le moment (système owner hors ligne)."

    try:
        from core.stockage import owner_data
        try:
            from core.manager_store import get_blacklist
            est_blackliste = get_blacklist(user_id) is not None
        except Exception:
            est_blackliste = str(user_id) in (owner_data.get("blacklist_users") or {})
        if est_blackliste:
            return "Tu es blacklisté par l'équipe du bot : cette action est refusée."
    except Exception:
        pass

    if not est_owner_bot(user_id):
        return ("La suppression sur **tous les serveurs** est réservée à l'équipe "
                "du bot.\nUtilise « Supprimer dans ce serveur » ici, et `/confidentialite` "
                "sur chaque serveur où tu veux effacer tes données.")

    return None


class ConfidentialiteView(discord.ui.View):

    def __init__(self, user_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id

    def mes_donnees(self, interaction) -> dict:
        return collecter_donnees_utilisateur(interaction.guild.id, interaction.user.id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Ce menu ne t'appartient pas. Exécute `/confidentialite` pour le tien.",
                ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Exporter mes données", style=discord.ButtonStyle.secondary)
    async def exporter(self, interaction: discord.Interaction, bouton: discord.ui.Button):
        donnees = self.mes_donnees(interaction)
        if not donnees:
            await interaction.response.send_message(
                "Je n'ai aucune donnée te concernant sur ce serveur.", ephemeral=True)
            return
        contenu = json.dumps(donnees, ensure_ascii=False, indent=2)
        fichier = discord.File(
            fp=io.BytesIO(contenu.encode("utf-8")),
            filename=f"mes-donnees-{interaction.user.id}.json",
        )
        await interaction.response.send_message(
            content="📄 Voici les données que je stocke te concernant sur ce serveur "
                    "(fichier JSON) :",
            file=fichier, ephemeral=True)

    @discord.ui.button(label="Supprimer dans ce serveur", style=discord.ButtonStyle.danger)
    async def supprimer_ici(self, interaction: discord.Interaction, bouton: discord.ui.Button):
        await interaction.response.send_message(
            view=ConfirmationView(confirmation="serveur", auteur_id=interaction.user.id),
            content="Tu veux supprimer tes données de **ce serveur** ? "
                    "Cette action est irréversible.", ephemeral=True)

    @discord.ui.button(label="Supprimer partout", style=discord.ButtonStyle.danger)
    async def supprimer_partout(self, interaction: discord.Interaction, bouton: discord.ui.Button):
        refus = _verifier_purge_globale(interaction.user.id)
        if refus:
            await interaction.response.send_message(
                f"⛔ {refus}", ephemeral=True)
            return
        await interaction.response.send_message(
            view=ConfirmationView(confirmation="partout", auteur_id=interaction.user.id),
            content="Tu veux supprimer tes données de **TOUS les serveurs** où j'en ai "
                    "stockées ? Cette action est irréversible.", ephemeral=True)

class ConfirmationView(discord.ui.View):

    def __init__(self, confirmation: str, auteur_id: int):
        super().__init__(timeout=120)
        self.confirmation = confirmation
        self.auteur_id = auteur_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.auteur_id:
            await interaction.response.send_message(
                "Ce menu ne t'appartient pas.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmer la suppression", style=discord.ButtonStyle.danger)
    async def confirmer(self, interaction: discord.Interaction, bouton: discord.ui.Button):
        if self.confirmation == "partout":
            refus = _verifier_purge_globale(interaction.user.id)
            if refus:
                await interaction.response.edit_message(
                    content=f"⛔ {refus}", view=self)
                return
        for enfant in self.children:
            if isinstance(enfant, discord.ui.Button):
                enfant.disabled = True

        if self.confirmation == "serveur":
            cibles = [interaction.guild]
            message = "Suppression dans ce serveur"
        else:
            cibles = list(interaction.client.guilds)
            message = "Suppression sur tous les serveurs"

        total = 0
        for guild in cibles:
            if guild is None:
                continue
            try:
                resultat = purger_utilisateur(guild.id, interaction.user.id)
                total += sum(v for v in resultat.values() if isinstance(v, int))
            except Exception as e:
                print(f"⚠️ Purge utilisateur {interaction.user.id} sur {guild.name} : {e}")

        if self.confirmation == "partout":
            try:
                from core import smartlog
                smartlog.noter(
                    None, "confidentialite", interaction.user.id,
                    "Purge globale des données", "ok",
                    f"{total} élément(s) sur {len(cibles)} serveur(s)")
            except Exception:
                pass

        await interaction.response.edit_message(
            content=f"✅ Terminé — **{message}** : {total} élément(s) supprimé(s).",
            view=self)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def annuler(self, interaction: discord.Interaction, bouton: discord.ui.Button):
        await interaction.response.edit_message(
            content="Suppression annulée, tes données ont été conservées.", view=self)


@app_commands.command(
    name="confidentialite",
    description="Voir, exporter ou supprimer les données que le bot stocke sur toi")
@app_commands.guild_only()
async def confidentialite_command(interaction: discord.Interaction):

    lignes = "\n".join(f"**{nom}** — {detail}" for nom, detail in CATEGORIES_STOCKEES)

    embed = ui.embed(
        "Confidentialité — tes données sur ce serveur",
        "Ce que je stocke **à ton sujet** (voir ci-dessous — sauf les "
        "sauvegardes Premium, qui peuvent contenir des messages) :\n\n"
        f"{lignes}\n\n"
        "Tu peux exporter ces données, ou les supprimer à tout moment "
        "via les boutons ci-dessous (la suppression retire aussi tes "
        "messages des sauvegardes serveur et des snapshots associés). "
        "Après mon départ, ces données peuvent être effacées par le propriétaire "
        "avec `/resetsave` lors de ma réinvitation.\n\n"
        "Les documents légaux complets sont disponibles dans le panel MonBot.",
        sous_titre="Tes données et tes choix")
    embed.set_thumbnail(url=ui.avatar_bot(interaction) or "")

    view = ConfidentialiteView(interaction.user.id)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


confidentialite_command.error(gerer_erreur_permission)

