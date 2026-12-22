## By j6hf - premium.py
## Pas de betises avec mon bot

import time

from aiohttp import web

from dashboard.authentification import url_image_discord
from dashboard.constantes import LOGGER
from dashboard.droits import journaliser
from dashboard.images import _arrival_image_path, _image_ticket_locale, _supprimer_fichier


def _purger_reglements(gid):
    from core.stockage import REGLEMENT_FILE, reglement_config, sauvegarder_json

    conf = reglement_config.get(gid)
    if isinstance(conf, dict) and conf.pop("systemes", None):
        sauvegarder_json(REGLEMENT_FILE, reglement_config)


def _purger_tickets(gid):
    from cogs.tickets import sauvegarder_ticket_config
    from core.stockage import ticket_config

    conf = ticket_config.get(gid)
    if not isinstance(conf, dict):
        return
    systemes = conf.pop("systemes", None)
    configurations = [conf, *(systemes.values() if isinstance(systemes, dict) else ())]
    images = [
        _image_ticket_locale(gid, item.get("image_path"))
        for item in configurations
        if isinstance(item, dict) and item.get("image_path")
    ]
    conf.update({"image_path": None, "image_url": None, "badges_roles": [], "badge_mode": "tous"})
    sauvegarder_ticket_config()
    for image in images:
        _supprimer_fichier(image, gid)


def _purger_commandes(gid):
    from cogs.commandes_personnalisees import sauvegarder, slots_utilises, supprimer_slot
    from cogs.premium import COMMANDES_GRATUITES

    surplus = [numero for numero in slots_utilises(gid) if numero > COMMANDES_GRATUITES]
    for numero in surplus:
        supprimer_slot(gid, numero)
    if surplus:
        sauvegarder()


def _tronquer(donnees, gid, cle, limite, fichier):
    from core.stockage import sauvegarder_json

    racine = donnees.get(gid)
    elements = racine.get(cle) if isinstance(racine, dict) else None
    if isinstance(elements, list) and len(elements) > limite:
        racine[cle] = elements[:limite]
        sauvegarder_json(fichier, donnees)


def _purger_listes(gid):
    from cogs.premium import MESSAGES_GRATUITS, NOTIFICATIONS_GRATUITES
    from core import stockage

    _tronquer(
        stockage.notifications_data, gid, "sources", NOTIFICATIONS_GRATUITES, stockage.NOTIFICATIONS_FILE
    )
    _tronquer(
        stockage.messages_panel_data, gid, "items", MESSAGES_GRATUITS, stockage.MESSAGES_PANEL_FILE
    )


def _purger_images_arrivee(gid):
    from cogs.bienvenue_depart import sauvegarder_ad_config
    from core.stockage import arrivee_depart_config

    conf = arrivee_depart_config.get(gid)
    evenements = conf.values() if isinstance(conf, dict) else ()
    images = []
    for evenement in evenements:
        if isinstance(evenement, dict) and evenement.get("image_file"):
            images.append(_arrival_image_path(gid, evenement["image_file"]))
            evenement["image_file"] = None
    if images:
        sauvegarder_ad_config()
    for image in images:
        _supprimer_fichier(image, gid)


def _purger_statistiques(gid):
    from cogs.statistiques import ACTIVITE_PREMIUM_KEYS, sauvegarder
    from core.stockage import premium_data, stats_config

    conf = stats_config.get(gid)
    if isinstance(conf, dict):
        for cle in ("stats_vocal", "stats_message"):
            if isinstance(conf.get(cle), list):
                conf[cle] = [stat for stat in conf[cle] if stat not in ACTIVITE_PREMIUM_KEYS]
        sauvegarder()
    activite = premium_data.get("activite")
    if isinstance(activite, dict):
        activite.pop(gid, None)


def _purger_support_vocal(gid):
    from cogs.vocal_support import VOIX_DEFAUT
    from core.stockage import VOCAL_SUPPORT_FILE, sauvegarder_json, vocal_support_data

    conf = vocal_support_data.get(gid)
    if isinstance(conf, dict) and (conf.get("phrase_auteur_id") or conf.get("voix_auteur_id")):
        conf.update({"phrase": None, "phrase_auteur_id": None, "voix": VOIX_DEFAUT, "voix_auteur_id": None})
        sauvegarder_json(VOCAL_SUPPORT_FILE, vocal_support_data)


ETAPES_PURGE = (
    _purger_reglements,
    _purger_tickets,
    _purger_commandes,
    _purger_listes,
    _purger_images_arrivee,
    _purger_statistiques,
    _purger_support_vocal,
)


def purger_options_premium(guild_id):
    gid = str(int(guild_id))
    for etape in ETAPES_PURGE:
        etape(gid)


class PremiumCompte:
    def _serveur_premium(self, gid, entree, session):
        from cogs.premium import retrait_possible_a

        guild = self.bot.get_guild(int(gid))
        connu = next((item for item in session["guilds"] if item["id"] == gid), {})
        if guild is not None:
            icone = guild.icon.with_size(128).url if guild.icon is not None else None
        else:
            icone = url_image_discord("icons", gid, connu.get("icon"), 128)
        return {
            "id": gid,
            "name": guild.name if guild is not None else str(connu.get("name") or entree.get("nom") or gid),
            "icon_url": icone,
            "activated_at": retrait_possible_a(entree) - self._delai_retrait(),
            "removable_at": retrait_possible_a(entree),
        }

    @staticmethod
    def _delai_retrait():
        from cogs.premium import DELAI_RETRAIT_S

        return DELAI_RETRAIT_S

    async def _premium_account(self, request):
        session = self._session(request)
        user_id = session["user"]["id"]
        from cogs.premium import (
            MAX_SERVEURS_PREMIUM,
            est_premium_personne,
            premium_personne_expire_a,
            serveurs_premium,
        )

        return web.json_response({
            "active": est_premium_personne(user_id),
            "expires_at": premium_personne_expire_a(user_id),
            "max": MAX_SERVEURS_PREMIUM,
            "now": int(time.time()),
            "servers": [
                self._serveur_premium(gid, entree, session) for gid, entree in serveurs_premium(user_id)
            ],
            "csrf": session["csrf"],
        })

    async def _premium_server_delete(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        user_id = session["user"]["id"]
        gid = request.match_info["guild_id"]
        from cogs.premium import delier_serveur_premium, retrait_possible_a, serveurs_premium

        entree = dict(serveurs_premium(user_id)).get(gid)
        if entree is None:
            raise web.HTTPNotFound(text="Ce serveur n’est pas dans ta liste Premium.")
        if retrait_possible_a(entree) > time.time():
            raise web.HTTPConflict(text="Ce serveur pourra être retiré 24 heures après son activation.")
        try:
            purger_options_premium(gid)
        except (OSError, ValueError, RuntimeError) as exc:
            LOGGER.exception("Retrait des options Premium impossible pour le serveur %s.", gid)
            raise web.HTTPInternalServerError(
                text="Les options Premium n’ont pas pu être retirées. Réessaie."
            ) from exc
        delier_serveur_premium(gid, user_id)
        journaliser(gid, user_id, "premium", "serveur retiré de la liste Premium")
        return web.json_response({"ok": True, "csrf": session["csrf"]})
