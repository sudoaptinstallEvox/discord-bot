## By j6hf - enregistrement.py
## Pas de betises avec mon bot

import re
import secrets
from urllib.parse import urlsplit

import discord
from aiohttp import web

from dashboard import persistance
from dashboard.schemas import REGLEMENT_COULEURS
from dashboard.validation import Validation

COULEURS_ARRIVEE = {"gris", "vert", "rouge", "argent", "violet", "orange", "bleu"}
ACTIONS_ROLE = {"add_role", "remove_role", "toggle_role"}
CHAMPS_TICKET = {
    "titre", "description", "actif", "mode_affichage", "mode_choix",
    "auteur", "auteur_image", "miniature", "pied_de_page", "couleur", "image_url",
    "priorite_mode", "texte_ouverture", "texte_fermeture", "raisons",
}
CHAMPS_RAISON = {
    "id", "nom", "description", "emoji", "actif", "motif_requis",
    "role_ids", "access_role_ids", "category_id",
}


def _refuser(message):
    raise web.HTTPBadRequest(text=message)


def _exiger_champs(valeur, attendus, message):
    if not isinstance(valeur, dict) or set(valeur) != set(attendus):
        _refuser(message)
    return valeur


def _racine(donnees, cle):
    racine = donnees.get(cle)
    if not isinstance(racine, dict):
        racine = {}
        donnees[cle] = racine
    return racine


def _url_https(url):
    try:
        analyse = urlsplit(url)
        return (
            analyse.scheme == "https"
            and bool(analyse.hostname)
            and not analyse.username
            and not analyse.password
        )
    except ValueError:
        return False


class Enregistrement(Validation):
    CATEGORIES_MODIFIABLES = {
        "anti_raid": "_save_anti_raid",
        "arrival": "_save_arrival",
        "automod": "_save_automod",
        "autoroles": "_save_autoroles",
        "captcha": "_save_captcha",
        "custom_commands": "_save_custom_commands",
        "economy": "_save_economy",
        "embeds": "_save_embeds",
        "levels": "_save_levels",
        "logs": "_save_logs",
        "management": "_save_management",
        "notifications": "_save_notifications",
        "rules": "_save_rules",
        "shop": "_save_shop",
        "systems": "_save_systems",
        "tickets": "_save_tickets",
        "vocal": "_save_vocal",
        "voice_ping": "_save_voice_ping",
    }
    CATEGORIES_AVEC_AUTEUR = {"tickets", "vocal"}

    def _save_category(self, guild, category, data, actor_id=None):
        if not isinstance(data, dict):
            _refuser("Configuration invalide.")
        methode = self.CATEGORIES_MODIFIABLES.get(category)
        if methode is None:
            _refuser("Catégorie de réglages inconnue.")
        enregistrer = getattr(self, methode)
        if category in self.CATEGORIES_AVEC_AUTEUR:
            enregistrer(guild, data, actor_id)
        else:
            enregistrer(guild, data)

    def _save_arrival(self, guild, data):
        from cogs.bienvenue_depart import get_ad_conf
        from core.stockage import ARRIVEE_DEPART_FILE, arrivee_depart_config

        _exiger_champs(data, {"arrivee", "depart"}, "Configuration arrivée/départ invalide.")
        actuel = get_ad_conf(guild.id)
        valeurs = {}
        for nom in ("arrivee", "depart"):
            item = data[nom]
            if not isinstance(item, dict):
                _refuser("Réglages arrivée/départ invalides.")
            conf = actuel[nom]
            message = self._text(item.get("message"), "message", 2000)
            personnalise = bool(conf.get("message_personnalise")) or message != conf.get("message")
            if "message_personnalise" in item:
                personnalise = self._boolean(item["message_personnalise"], "message personnalisé")
            couleur = item.get("couleur")
            if not isinstance(couleur, str) or couleur not in COULEURS_ARRIVEE:
                _refuser("Couleur d’arrivée/départ invalide.")
            image = self._boolean(item.get("image"), "image")
            valeurs[nom] = {
                "actif": self._boolean(item.get("actif"), "actif"),
                "salon_id": self._channel_id(guild, item.get("salon_id")),
                "message": message,
                "message_personnalise": personnalise,
                "image": image,
                "couleur": couleur,
            }
            if not image:
                valeurs[nom]["image_file"] = None
        for nom, valeur in valeurs.items():
            actuel[nom].update(valeur)
        persistance.sauvegarder_json(ARRIVEE_DEPART_FILE, arrivee_depart_config)

    def _save_captcha(self, guild, data):
        from cogs.verification import get_verif_conf, sauvegarder_verif

        _exiger_champs(
            data,
            {"active", "category_id", "anti_double", "role_ids", "unverified_role_ids"},
            "La configuration du captcha est invalide.",
        )
        active = self._boolean(data["active"], "captcha")
        anti_double = self._boolean(data["anti_double"], "anti-double compte")
        category_id = (
            self._channel_id(guild, data["category_id"], discord.CategoryChannel)
            if active else None
        )
        role_ids = self._role_ids(guild, data["role_ids"], assignable=True)
        unverified_role_ids = self._role_ids(guild, data["unverified_role_ids"], assignable=True)
        if active and category_id is None:
            _refuser("Choisis une catégorie pour les salons captcha.")
        if active and not role_ids:
            _refuser("Choisis au moins un rôle à attribuer après la vérification.")

        if not active or not anti_double:
            self._remove_captcha_fingerprints(guild.id)
        get_verif_conf(guild.id).update({
            "captcha_salon_actif": active,
            "captcha_categorie_id": category_id,
            "captcha_anti_double_compte": anti_double,
            "roles_ajout": role_ids,
            "roles_non_verifies": unverified_role_ids,
            "verification_arrivee": bool(active and unverified_role_ids),
        })
        sauvegarder_verif()

    def _parse_embed(self, value):
        requis = {"title", "description", "color", "footer"}
        if (
            not isinstance(value, dict)
            or not requis <= set(value) <= requis | {"image", "thumbnail"}
        ):
            _refuser("Réglages d’embed invalides.")
        embed = {
            "title": self._text(value["title"], "titre", 256),
            "description": self._text(value["description"], "description", 4000),
            "footer": self._text(value["footer"], "pied de page", 2048),
            "color": self._hex_color(value["color"], "Couleur d’embed invalide."),
            "image": self._text(value.get("image", ""), "URL de l’image", 2048).strip(),
            "thumbnail": self._text(value.get("thumbnail", ""), "URL de la miniature", 2048).strip(),
        }
        for cle, libelle in (("image", "URL de l’image"), ("thumbnail", "URL de la miniature")):
            if embed[cle] and not _url_https(embed[cle]):
                _refuser(f"{libelle} doit être une adresse HTTPS valide.")
        return embed

    def _parse_action_bouton(self, guild, action):
        if not isinstance(action, dict):
            _refuser("Action de bouton invalide.")
        genre = action.get("type") or action.get("action")
        if not isinstance(genre, str):
            _refuser("Action de bouton invalide.")
        if genre in ACTIONS_ROLE:
            role = guild.get_role(self._integer(action.get("role_id"), "rôle du bouton", 1, 10**20))
            if role is None or role.is_default() or not role.is_assignable():
                _refuser("Le rôle du bouton est invalide ou non attribuable.")
            return {"type": genre, "role_id": str(role.id)}
        if genre == "reply":
            texte = self._text(action.get("text"), "message du bouton", 2000).strip()
            if not texte:
                _refuser("Renseigne le message privé du bouton.")
            return {"type": "reply", "text": texte}
        if genre == "link":
            url = self._text(action.get("url"), "lien de bouton", 500).strip()
            if not _url_https(url):
                _refuser("Les boutons de lien doivent utiliser une adresse HTTPS valide.")
            return {"type": "link", "url": url}
        _refuser("Action de bouton invalide.")

    def _parse_bouton_message(self, guild, bouton):
        if not isinstance(bouton, dict):
            _refuser("Bouton invalide.")
        label = self._text(bouton.get("label"), "libellé de bouton", 80).strip()
        if not label:
            _refuser("Chaque bouton doit avoir un texte.")
        emoji = self._panel_emoji(guild, self._text(bouton.get("emoji", ""), "emoji de bouton", 80))
        brut = bouton.get("actions")
        if brut is None:
            brut = [bouton] if bouton.get("action") else []
        if not isinstance(brut, list) or not 1 <= len(brut) <= 10:
            _refuser("Chaque bouton doit avoir entre une et dix actions.")
        actions = [self._parse_action_bouton(guild, action) for action in brut]
        if any(action["type"] == "link" for action in actions):
            if len(actions) > 1:
                _refuser("Un bouton de lien ne peut pas exécuter d’autres actions.")
            style = "link"
        else:
            style = bouton.get("style", "primary")
            if not isinstance(style, str) or style not in REGLEMENT_COULEURS:
                _refuser("Style de bouton invalide.")
        return {"label": label, "emoji": emoji, "style": style, "actions": actions}

    def _parse_message_enregistre(self, guild, item, precedents, vus):
        if not isinstance(item, dict):
            _refuser("Panneau de message invalide.")
        panel_id = item.get("id")
        if (
            not isinstance(panel_id, str)
            or not re.fullmatch(r"[a-f0-9]{8,20}", panel_id)
            or panel_id in vus
        ):
            _refuser("Identifiant de panneau invalide.")
        vus.add(panel_id)
        channel_id = self._channel_id(guild, item.get("channel_id"), discord.TextChannel)
        if channel_id is None:
            _refuser("Choisis un salon textuel de destination.")
        mode = item.get("mode")
        if mode not in ("plain", "embed"):
            _refuser("Format de message invalide.")
        content = self._text(item.get("content", ""), "contenu", 2000)
        embed = self._parse_embed(item.get("embed"))
        if mode == "plain" and not content.strip():
            _refuser("Un message brut doit contenir du texte.")
        visibles = [content, *(embed[cle] for cle in ("title", "description", "footer", "image", "thumbnail"))]
        if mode == "embed" and not any(texte.strip() for texte in visibles):
            _refuser("Ajoute du texte ou un contenu à l’embed.")
        boutons = item.get("buttons")
        if not isinstance(boutons, list) or len(boutons) > 5:
            _refuser("Un panneau peut contenir au maximum cinq boutons.")
        publies = precedents.get(panel_id, {}).get("published_message_ids")
        return {
            "id": panel_id,
            "channel_id": str(channel_id),
            "mode": mode,
            "content": content,
            "embed": embed,
            "buttons": [self._parse_bouton_message(guild, bouton) for bouton in boutons],
            "published_message_ids": publies[-30:] if isinstance(publies, list) else [],
        }

    def _save_embeds(self, guild, data):
        from core.stockage import MESSAGES_PANEL_FILE, messages_panel_data

        if not {"items"} <= set(data) <= {"items", "limit"}:
            _refuser("Configuration des messages enregistrés invalide.")
        items = data["items"]
        limite = self._limite_messages_enregistres(guild.id)
        if not isinstance(items, list) or len(items) > limite:
            _refuser(f"Configure au maximum {limite} messages enregistrés.")
        cle = str(guild.id)
        racine = messages_panel_data.get(cle)
        anciens = racine.get("items") if isinstance(racine, dict) else None
        precedents = {
            item["id"]: item
            for item in (anciens if isinstance(anciens, list) else [])
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        vus = set()
        messages_panel_data[cle] = {
            "items": [self._parse_message_enregistre(guild, item, precedents, vus) for item in items]
        }
        persistance.sauvegarder_json(MESSAGES_PANEL_FILE, messages_panel_data)

    def _parse_source_notification(self, guild, item, precedentes, vus):
        from cogs.notifications import normaliser_chaine_youtube, normaliser_login_twitch

        _exiger_champs(
            item,
            {"id", "platform", "source", "channel_id", "message", "active", "use_embed"},
            "Source de notification invalide.",
        )
        source_id = item["id"]
        if (
            not isinstance(source_id, str)
            or not re.fullmatch(r"[a-f0-9]{8,20}", source_id)
            or source_id in vus
        ):
            _refuser("Identifiant de source invalide.")
        vus.add(source_id)
        platform = item["platform"]
        brut = self._text(item["source"], "source de notification", 300)
        if platform == "youtube":
            source = normaliser_chaine_youtube(brut)
            erreur = "Utilise l’URL d’une chaîne YouTube /channel/UC… valide."
        elif platform == "twitch":
            source = normaliser_login_twitch(brut)
            erreur = "Utilise le pseudo ou l’URL d’une chaîne Twitch valide."
        else:
            _refuser("Plateforme de notification invalide.")
        if source is None:
            _refuser(erreur)
        channel_id = self._channel_id(guild, item["channel_id"], discord.TextChannel)
        if channel_id is None:
            _refuser("Choisis un salon de destination.")
        ancienne = precedentes.get(source_id, {})
        identique = ancienne.get("platform") == platform and ancienne.get("source") == source
        return {
            "id": source_id,
            "platform": platform,
            "source": source,
            "channel_id": str(channel_id),
            "message": self._text(item["message"], "message de notification", 2000),
            "active": self._boolean(item["active"], "source active"),
            "use_embed": self._boolean(item["use_embed"], "embed de notification"),
            "last_item_id": ancienne.get("last_item_id") if identique else None,
        }

    def _save_notifications(self, guild, data):
        from cogs.premium import limite_notifications
        from core.stockage import NOTIFICATIONS_FILE, notifications_data

        _exiger_champs(data, {"active", "sources"}, "La configuration des notifications est invalide.")
        sources = data["sources"]
        if not isinstance(sources, list) or len(sources) > 3:
            _refuser("La configuration des notifications est invalide.")
        cle = str(guild.id)
        racine = notifications_data.get(cle)
        anciennes = racine.get("sources") if isinstance(racine, dict) else None
        if not isinstance(anciennes, list):
            anciennes = []
        limite = limite_notifications(guild.id)
        if len(sources) > limite and len(sources) >= len(anciennes):
            _refuser(f"Ce serveur peut configurer {limite} source(s) de notification.")
        precedentes = {
            item["id"]: item for item in anciennes
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        vus = set()
        notifications_data[cle] = {
            "active": self._boolean(data["active"], "notifications actives"),
            "sources": [
                self._parse_source_notification(guild, item, precedentes, vus) for item in sources
            ],
        }
        persistance.sauvegarder_json(NOTIFICATIONS_FILE, notifications_data)

    def _parse_support_vocal(self, guild, support, ancien, actor_id):
        from cogs.premium import premium_editeur_autorise
        from cogs.vocal_support import PHRASE_DEFAUT, VOIX_DISPONIBLES, _nettoyer_phrase

        _exiger_champs(
            support,
            {"active", "channel_id", "phrase", "voice", "delai_entree", "delai_sortie", "anti_spam"},
            "Réglages du support vocal invalides.",
        )
        phrase = self._text(support["phrase"], "phrase vocale", 240)
        editeur = actor_id is not None and premium_editeur_autorise(guild.id, actor_id)
        if phrase != (ancien.get("phrase") or "") and not editeur:
            raise web.HTTPForbidden(
                text="La modification de la phrase est réservée au compte Premium lié à ce serveur."
            )
        voix = support["voice"]
        if not isinstance(voix, str) or voix not in VOIX_DISPONIBLES:
            _refuser("Voix sélectionnée invalide.")
        phrase = _nettoyer_phrase(phrase) if phrase else PHRASE_DEFAUT
        auteur = None
        if phrase != PHRASE_DEFAUT:
            auteur = actor_id if editeur else ancien.get("phrase_auteur_id")
        return {
            **ancien,
            "actif": self._boolean(support["active"], "support vocal"),
            "salon_id": self._channel_id(
                guild, support["channel_id"], (discord.VoiceChannel, discord.StageChannel)
            ),
            "phrase": phrase,
            "phrase_auteur_id": auteur,
            "voix": voix,
            "voix_auteur_id": actor_id,
            "delai_entree": self._integer(support["delai_entree"], "délai d’entrée", 1, 10),
            "delai_sortie": self._integer(support["delai_sortie"], "délai de sortie", 1, 15),
            "anti_spam": self._integer(support["anti_spam"], "anti-spam vocal", 10, 120),
        }

    def _parse_ping_vocal(self, guild, ping):
        _exiger_champs(
            ping,
            {"active", "voice_channel_id", "role_id", "text_channel_id"},
            "Configuration du ping vocal invalide.",
        )
        if not self._boolean(ping["active"], "ping vocal actif"):
            return []
        voice_id = self._voice_channel_id(guild, ping["voice_channel_id"])
        text_id = self._channel_id(guild, ping["text_channel_id"], discord.TextChannel)
        if text_id is None:
            _refuser("Choisis le salon d’alerte du ping vocal.")
        role_id = self._optional_role(guild, ping["role_id"])
        if role_id is None:
            _refuser("Choisis le rôle à prévenir par le ping vocal.")
        return [{
            "id": secrets.token_hex(4),
            "salon_vocal": voice_id,
            "role": role_id,
            "salon_texte": text_id,
            "actif": True,
        }]

    def _save_vocal(self, guild, data, actor_id=None):
        from core.stockage import (
            PING_VOCAL_FILE,
            VOCAL_SUPPORT_FILE,
            pingvocal_data,
            vocal_support_data,
        )

        _exiger_champs(data, {"support", "ping"}, "Configuration vocale invalide.")
        cle = str(guild.id)
        ancien = vocal_support_data.get(cle)
        support = self._parse_support_vocal(
            guild, data["support"], ancien if isinstance(ancien, dict) else {}, actor_id
        )
        ping = self._parse_ping_vocal(guild, data["ping"])
        vocal_support_data[cle] = support
        pingvocal_data[cle] = ping
        persistance.sauvegarder_json(VOCAL_SUPPORT_FILE, vocal_support_data)
        persistance.sauvegarder_json(PING_VOCAL_FILE, pingvocal_data)

    def _save_voice_ping(self, guild, data):
        from core.stockage import PING_VOCAL_FILE, pingvocal_data

        alertes = data.get("alerts")
        if set(data) != {"alerts"} or not isinstance(alertes, list) or len(alertes) > 1:
            _refuser("Une seule alerte vocale est possible par serveur.")
        enregistrees = []
        for item in alertes:
            _exiger_champs(
                item,
                {"id", "voice_channel_id", "role_id", "text_channel_id"},
                "Alerte vocale invalide.",
            )
            voice_id = self._voice_channel_id(guild, item["voice_channel_id"])
            text_id = self._channel_id(guild, item["text_channel_id"], discord.TextChannel)
            if text_id is None:
                _refuser("Choisis le salon d’alerte.")
            role_id = self._optional_role(guild, item["role_id"])
            if role_id is None:
                _refuser("Choisis le rôle à notifier.")
            alerte_id = str(item["id"] or "")
            if alerte_id and not re.fullmatch(r"[a-f0-9]{1,32}", alerte_id):
                _refuser("Identifiant d’alerte vocale invalide.")
            enregistrees.append({
                "id": alerte_id or secrets.token_hex(4),
                "salon_vocal": voice_id,
                "role": role_id,
                "salon_texte": text_id,
                "actif": True,
            })
        pingvocal_data[str(guild.id)] = enregistrees
        persistance.sauvegarder_json(PING_VOCAL_FILE, pingvocal_data)

    def _save_autoroles(self, guild, data):
        from core.stockage import (
            AUTOROLE_FILE,
            AUTOROLE_VOCAL_FILE,
            autorole_config,
            autorole_vocal_config,
        )

        _exiger_champs(data, {"role_ids", "voice"}, "Configuration de rôles automatiques invalide.")
        vocal = _exiger_champs(
            data["voice"],
            {"role_id", "allowed_channel_ids", "denied_channel_ids"},
            "Configuration des rôles vocaux invalide.",
        )
        role_ids = self._role_ids(guild, data["role_ids"], assignable=True)
        role_vocal = self._optional_role(guild, vocal["role_id"], assignable=True)
        autorises = self._voice_channel_ids(guild, vocal["allowed_channel_ids"])
        interdits = self._voice_channel_ids(guild, vocal["denied_channel_ids"])
        if set(autorises) & set(interdits):
            _refuser("Un salon vocal ne peut pas être autorisé et interdit à la fois.")
        cle = str(guild.id)
        autorole_config[cle] = role_ids
        autorole_vocal_config[cle] = {
            "role_id": role_vocal,
            "allowed_channel_ids": autorises,
            "denied_channel_ids": interdits,
        }
        persistance.sauvegarder_json(AUTOROLE_FILE, autorole_config)
        persistance.sauvegarder_json(AUTOROLE_VOCAL_FILE, autorole_vocal_config)

    def _parse_raison_ticket(self, guild, raison, existantes, vus):
        _exiger_champs(raison, CHAMPS_RAISON, "Une raison de ticket est invalide.")
        raison_id = self._text(raison["id"], "identifiant de raison", 32) or secrets.token_hex(4)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", raison_id):
            _refuser("Identifiant de raison invalide.")
        if raison_id in vus:
            _refuser("Les identifiants de raisons doivent être uniques.")
        vus.add(raison_id)
        nom = self._text(raison["nom"], "nom de raison", 100).strip()
        if not nom:
            _refuser("Chaque motif de ticket doit avoir un nom.")
        category_id = self._channel_id(guild, raison["category_id"], discord.CategoryChannel)
        role_ids = self._role_ids(guild, raison["role_ids"])
        access_role_ids = self._role_ids(guild, raison["access_role_ids"])
        if len(set(role_ids) | set(access_role_ids)) > 25:
            _refuser("Un motif ne peut pas ajouter plus de 25 rôles d’accès.")
        actif = self._boolean(raison["actif"], "motif actif")
        if actif and not category_id:
            _refuser("Chaque motif actif doit avoir une catégorie d’ouverture.")
        return {
            **existantes.get(raison_id, {}),
            "id": raison_id,
            "nom": nom,
            "description": self._text(raison["description"], "description de raison", 1000),
            "emoji": self._ticket_emoji(guild, raison["emoji"]),
            "actif": actif,
            "motif_requis": self._boolean(raison["motif_requis"], "motif obligatoire du motif"),
            "role_id": role_ids[0] if role_ids else None,
            "role_ids": role_ids,
            "access_role_ids": access_role_ids,
            "category_id": category_id,
            "categorie_id": category_id,
        }

    def _parse_panneau_ticket(self, guild, item, conf, actor_id):
        _exiger_champs(item, CHAMPS_TICKET, "Réglages du panneau de tickets invalides.")
        for champ, permis, message in (
            ("mode_affichage", ("embed", "contenu"), "Mode d’affichage de ticket invalide."),
            ("mode_choix", ("menu", "boutons"), "Mode de choix des tickets invalide."),
            ("priorite_mode", ("aucun", "avant", "apres"), "Mode de priorité de ticket invalide."),
        ):
            if item[champ] not in permis:
                _refuser(message)
        images = {
            champ: self._text(item[champ], libelle, 500).strip()
            for champ, libelle in (
                ("auteur_image", "image de l’auteur"),
                ("miniature", "miniature du ticket"),
                ("image_url", "image principale"),
            )
        }
        if any(url and not _url_https(url) for url in images.values()):
            _refuser("Les images de l’embed doivent utiliser une URL HTTPS valide.")
        if (
            images["image_url"]
            and actor_id is not None
            and images["image_url"] != str(conf.get("image_url") or "")
        ):
            from cogs.premium import premium_editeur_autorise

            if not premium_editeur_autorise(guild.id, actor_id):
                raise web.HTTPForbidden(text="L’image principale personnalisée est réservée au Premium.")
        raisons = item["raisons"]
        if not isinstance(raisons, list) or len(raisons) > 25:
            _refuser("Maximum 25 raisons par système de tickets.")
        existantes = {
            str(raison["id"]): raison
            for raison in conf.get("raisons") or []
            if isinstance(raison, dict) and raison.get("id")
        }
        vus = set()
        textes = {
            champ: self._text(item[champ], libelle, maximum) or None
            for champ, libelle, maximum in (
                ("titre", "titre de ticket", 100),
                ("description", "description de ticket", 1000),
                ("auteur", "auteur du ticket", 256),
                ("pied_de_page", "pied de page", 2048),
                ("texte_ouverture", "message d’ouverture", 1000),
                ("texte_fermeture", "message de fermeture", 1000),
            )
        }
        return {
            **textes,
            **{champ: url or None for champ, url in images.items()},
            "actif": self._boolean(item["actif"], "panneau actif"),
            "mode_affichage": item["mode_affichage"],
            "mode_choix": item["mode_choix"],
            "priorite_mode": item["priorite_mode"],
            "couleur": self._hex_color(item["couleur"], "Couleur d’embed invalide.").upper(),
            "raisons": [
                self._parse_raison_ticket(guild, raison, existantes, vus) for raison in raisons
            ],
        }

    def _save_tickets(self, guild, data, actor_id=None):
        from cogs.tickets import get_ticket_conf, sauvegarder_ticket_config
        from core.stockage import ticket_config

        _exiger_champs(
            data,
            {
                "active", "approval_required", "approval_channel_id", "reason_required",
                "logs_channel_id", "panel_channel_id", "systems",
            },
            "Configuration des tickets invalide.",
        )
        systemes = _exiger_champs(
            data["systems"], {"1"}, "Un seul système de tickets est disponible par serveur."
        )
        reglages = {
            "actif": self._boolean(data["active"], "système de tickets actif"),
            "approbation_requise": self._boolean(data["approval_required"], "approbation obligatoire"),
            "motif_requis": self._boolean(data["reason_required"], "motif obligatoire"),
            "logs_salon_id": self._channel_id(guild, data["logs_channel_id"]),
            "panel_salon_id": self._channel_id(guild, data["panel_channel_id"]),
            "salon_demandes_id": self._channel_id(guild, data["approval_channel_id"]),
            "moderator_role_ids": [],
            "extra_role_ids": [],
        }
        if reglages["approbation_requise"] and not reglages["salon_demandes_id"]:
            _refuser("Choisis un salon pour les demandes avant d’activer l’approbation.")
        conf = get_ticket_conf(guild.id, 1)
        conf.update(self._parse_panneau_ticket(guild, systemes["1"], conf, actor_id))
        for numero in (2, 3):
            get_ticket_conf(guild.id, numero)["actif"] = False
        _racine(ticket_config, str(guild.id)).update(reglages)
        sauvegarder_ticket_config()

    def _save_logs(self, guild, data):
        from cogs.journaux import CATEGORIES_SALONS, EVENTS
        from core.stockage import LOGS_FILE, logs_config

        _exiger_champs(
            data, {"active", "events", "channels", "category_id"}, "Configuration des journaux invalide."
        )
        events = data["events"]
        if not isinstance(events, list) or any(
            not isinstance(event, str) or event not in EVENTS for event in events
        ):
            _refuser("La sélection des événements de logs est invalide.")
        salons = _exiger_champs(data["channels"], CATEGORIES_SALONS, "Destinations des logs invalides.")
        valeurs = {
            "actif": self._boolean(data["active"], "journaux actifs"),
            "events": list(dict.fromkeys(events)),
            "salons": {groupe: self._channel_id(guild, salons[groupe]) for groupe in CATEGORIES_SALONS},
            "categorie_id": self._channel_id(guild, data["category_id"], discord.CategoryChannel),
        }
        _racine(logs_config, str(guild.id)).update(valeurs)
        persistance.sauvegarder_json(LOGS_FILE, logs_config)

    @staticmethod
    def _appliquer_securite(guild_id, valeurs):
        from securite.stockage import config, flush_config, set_param

        config(guild_id)
        for chemin, valeur in valeurs.items():
            set_param(guild_id, chemin, valeur)
        if not flush_config():
            raise web.HTTPInternalServerError(
                text="La configuration de sécurité n’a pas été enregistrée."
            )

    def _save_automod(self, guild, data):
        _exiger_champs(
            data, {"active", "anti_spam", "anti_lien", "anti_mention"}, "Configuration AutoMod invalide."
        )
        spam, liens, mentions = data["anti_spam"], data["anti_lien"], data["anti_mention"]
        if not all(isinstance(item, dict) for item in (spam, liens, mentions)):
            _refuser("Réglages AutoMod invalides.")
        if liens.get("mode_invitation") not in ("propre", "autoriser", "bloquer"):
            _refuser("Mode de filtrage des invitations invalide.")
        if liens.get("mode_lien") not in ("autoriser", "bloquer_tous", "liste_blanche"):
            _refuser("Mode de filtrage des liens invalide.")
        entier = self._integer
        self._appliquer_securite(guild.id, {
            "actif": self._boolean(data["active"], "protection AutoMod"),
            "anti_spam.actif": self._boolean(spam.get("active"), "anti-spam"),
            "anti_spam.flood_messages": entier(spam.get("flood_messages"), "seuil anti-flood", 3, 100),
            "anti_spam.flood_fenetres": entier(spam.get("flood_fenetres"), "fenêtre anti-flood", 1, 3600),
            "anti_spam.dup_messages": entier(spam.get("dup_messages"), "seuil anti-doublon", 2, 50),
            "anti_spam.dup_fenetres": entier(spam.get("dup_fenetres"), "fenêtre anti-doublon", 1, 3600),
            "anti_lien.actif": self._boolean(liens.get("active"), "anti-liens"),
            "anti_lien.mode_invitation": liens["mode_invitation"],
            "anti_lien.mode_lien": liens["mode_lien"],
            "anti_mention.actif": self._boolean(mentions.get("active"), "anti-mentions"),
            "anti_mention.max_utilisateurs": entier(
                mentions.get("max_utilisateurs"), "limite de mentions", 1, 50
            ),
            "anti_mention.max_roles": entier(
                mentions.get("max_roles"), "limite de rôles mentionnés", 1, 25
            ),
        })

    def _save_anti_raid(self, guild, data):
        _exiger_champs(
            data,
            {"active", "anti_raid", "anti_nuke", "anti_webhook", "anti_bot"},
            "Configuration anti-raid invalide.",
        )
        raid, nuke = data["anti_raid"], data["anti_nuke"]
        webhook, anti_bot = data["anti_webhook"], data["anti_bot"]
        if not all(isinstance(item, dict) for item in (raid, nuke, webhook, anti_bot)):
            _refuser("Réglages anti-raid invalides.")
        autorises = self._user_ids(anti_bot.get("bypass_users"), 100, "bypass")
        self._appliquer_securite(guild.id, {
            "actif": self._boolean(data["active"], "protection générale"),
            "anti_raid.actif": self._boolean(raid.get("active"), "anti-raid"),
            "anti_raid.vague_membres": self._integer(raid.get("vague_membres"), "seuil de raid", 3, 100),
            "anti_raid.vague_fenetre": self._integer(raid.get("vague_fenetre"), "fenêtre de raid", 5, 3600),
            "anti_raid.comptes_recents_jours": self._integer(
                raid.get("comptes_recents_jours"), "âge des comptes récents", 0, 365
            ),
            "anti_raid.expulser_arrivants": self._boolean(
                raid.get("expulser_arrivants"), "expulsion automatique des arrivants"
            ),
            "anti_nuke.actif": self._boolean(nuke.get("active"), "anti-nuke"),
            "anti_nuke.combo_actif": self._boolean(
                nuke.get("combo_actif"), "détection de séries d’actions"
            ),
            "anti_webhook.actif": self._boolean(webhook.get("active"), "protection des webhooks"),
            "anti_bot.actif": self._boolean(anti_bot.get("active"), "anti-bot"),
            "anti_bot.bypass_only": True,
            "anti_bot.ajouteurs_autorises": [int(identifiant) for identifiant in autorises],
        })

    def _save_management(self, guild, data):
        from core.langue import LANGUES
        from core.stockage import LANGUE_FILE, langue_data

        langue = data.get("language")
        if set(data) != {"language"} or not isinstance(langue, str) or langue not in LANGUES:
            _refuser("Langue du serveur invalide.")
        langue_data[str(guild.id)] = {"langue": langue}
        persistance.sauvegarder_json(LANGUE_FILE, langue_data)

    def _parse_economie(self, guild, data):
        if set(data) == {"active"}:
            return {"actif": self._boolean(data["active"], "économie active")}
        attendus = {
            "active", "daily_min", "daily_max", "work_min", "work_max",
            "daily_cooldown_hours", "work_cooldown_minutes",
        }
        if not attendus <= set(data) <= attendus | {"articles"}:
            _refuser("Configuration de l’économie invalide.")
        valeurs = {
            "actif": self._boolean(data["active"], "économie active"),
            "quotidien_min": self._integer(data["daily_min"], "minimum quotidien", 1, 1_000_000),
            "quotidien_max": self._integer(data["daily_max"], "maximum quotidien", 1, 1_000_000),
            "travail_min": self._integer(data["work_min"], "minimum du travail", 1, 1_000_000),
            "travail_max": self._integer(data["work_max"], "maximum du travail", 1, 1_000_000),
            "delai_quotidien_heures": self._integer(
                data["daily_cooldown_hours"], "délai quotidien", 1, 168
            ),
            "delai_travail_minutes": self._integer(
                data["work_cooldown_minutes"], "délai de travail", 5, 1440
            ),
        }
        if valeurs["quotidien_min"] > valeurs["quotidien_max"]:
            _refuser("Le minimum quotidien ne peut pas dépasser le maximum.")
        if valeurs["travail_min"] > valeurs["travail_max"]:
            _refuser("Le minimum du travail ne peut pas dépasser le maximum.")
        if "articles" in data:
            valeurs["magasin"] = {"articles": self._parse_articles_magasin(guild, data["articles"])}
        return valeurs

    def _save_economy(self, guild, data):
        from core.stockage import ECONOMIE_CONFIG_FILE, economie_config

        valeurs = self._parse_economie(guild, data)
        _racine(economie_config, str(guild.id)).update(valeurs)
        persistance.sauvegarder_json(ECONOMIE_CONFIG_FILE, economie_config)

    def _save_shop(self, guild, data):
        from core.stockage import ECONOMIE_CONFIG_FILE, economie_config

        _exiger_champs(data, {"articles"}, "Configuration du magasin invalide.")
        articles = self._parse_articles_magasin(guild, data["articles"])
        _racine(economie_config, str(guild.id))["magasin"] = {"articles": articles}
        persistance.sauvegarder_json(ECONOMIE_CONFIG_FILE, economie_config)

    def _save_levels(self, guild, data):
        from cogs.niveaux import get_conf, sauvegarder_niveaux

        ancien_format = set(data) == {"active", "xp_message", "xp_voice", "channel_id"}
        if not ancien_format and set(data) != {
            "active", "xp_message", "xp_voice", "channel_ids", "color"
        }:
            _refuser("Configuration des niveaux invalide.")
        valeurs = {
            "actif": self._boolean(data["active"], "niveaux actifs"),
            "xp_message": self._integer(data["xp_message"], "XP par message", 0, 1000),
            "xp_vocal": self._integer(data["xp_voice"], "XP vocal", 0, 1000),
        }
        if ancien_format:
            salon = self._channel_id(guild, data["channel_id"])
            salons = [salon] if salon else []
        else:
            salons = self._channel_ids(guild, data["channel_ids"])
            valeurs["couleur"] = self._hex_color(
                data["color"], "Couleur des annonces invalide."
            ).upper()
        valeurs["logs_ids"] = salons
        valeurs["logs_id"] = salons[0] if salons else None
        get_conf(guild.id).update(valeurs)
        sauvegarder_niveaux()

    def _save_rules(self, guild, data):
        from core.stockage import REGLEMENT_FILE, reglement_config

        _exiger_champs(
            data,
            {
                "titre", "description", "couleur", "salon_id",
                "roles_ajout", "roles_retrait", "acceptations",
            },
            "Configuration du règlement invalide.",
        )
        titre = self._text(data["titre"], "titre", 256).strip()
        description = self._text(data["description"], "description", 4000).strip()
        if not titre or not description:
            _refuser("Renseigne le titre et la description du règlement.")
        salon_id = self._channel_id(guild, data["salon_id"], discord.TextChannel)
        if salon_id is None:
            _refuser("Choisis le salon du règlement.")
        couleur = data["couleur"]
        if not isinstance(couleur, str) or couleur not in REGLEMENT_COULEURS:
            _refuser("Couleur de bouton invalide.")
        valeurs = {
            "titre": titre,
            "description": description,
            "couleur": couleur,
            "salon": salon_id,
            "roles_ajout": self._role_ids(guild, data["roles_ajout"], assignable=True),
            "roles_retrait": self._role_ids(guild, data["roles_retrait"], assignable=True),
        }
        conf = _racine(reglement_config, str(guild.id))
        conf.update(valeurs)
        conf.setdefault("acceptations", [])
        persistance.sauvegarder_json(REGLEMENT_FILE, reglement_config)
