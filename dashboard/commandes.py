## By j6hf - commandes.py
## Pas de betises avec mon bot

import asyncio
import re

import discord
from aiohttp import web

from dashboard.constantes import LOGGER
from dashboard.schemas import COMMANDES_CONTENU, COMMANDES_TYPES, LIMITES_TEXTE_COMMANDES
from dashboard.validation import Validation

CHAMPS_COMMANDE = {
    "nom", "prefix", "description", "actif", "type", "salon_id", "roles", "users",
    "salons_autorises", "salons_interdits", "supprimer_message", "contenu",
}


class CommandesPersonnalisees(Validation):
    @staticmethod
    def _commande_couleur(value):
        try:
            return f"#{int(value):06X}"
        except (TypeError, ValueError):
            return "#B7BEC8"

    @classmethod
    def _commande_contenu_values(cls, kind, contenu):
        if not isinstance(contenu, dict):
            contenu = {}
        if kind == "annonce":
            return {
                "titre": str(contenu.get("titre") or ""),
                "description": str(contenu.get("description") or ""),
                "couleur": str(
                    contenu.get("couleur_txt") or cls._commande_couleur(contenu.get("couleur"))
                ),
                "footer": str(contenu.get("footer") or ""),
                "image": str(contenu.get("image") or ""),
                "miniature": str(contenu.get("miniature") or ""),
                "mention_role_id": str(contenu.get("mention_role_id") or ""),
            }
        if kind == "info":
            return {
                "texte": str(contenu.get("texte") or ""),
                "titre": str(contenu.get("titre") or ""),
                "couleur": str(
                    contenu.get("couleur_txt") or cls._commande_couleur(contenu.get("couleur"))
                ),
                "embed": bool(contenu.get("embed", True)),
            }
        if kind == "boutons":
            return {
                "titre": str(contenu.get("titre") or ""),
                "description": str(contenu.get("description") or ""),
                "boutons": [
                    {
                        "label": str(item.get("label") or ""),
                        "url": str(item.get("url") or ""),
                    }
                    for item in contenu.get("boutons") or []
                    if isinstance(item, dict)
                ][:3],
            }
        if kind == "embed":
            return {"message_id": str(contenu.get("message_id") or "")}
        if kind in {"role_add", "role_remove"}:
            return {"role_id": str(contenu.get("role_id") or "")}
        return {
            "texte": str(contenu.get("texte") or ""),
            "mention_role_id": str(contenu.get("mention_role_id") or ""),
        }

    @classmethod
    def _custom_commands_values(cls, guild_id):
        from cogs.commandes_personnalisees import get_conf, limite_commandes

        limit = limite_commandes(guild_id)
        slots = {}
        for number in range(1, limit + 1):
            conf = get_conf(guild_id, number) or {}
            kind = conf.get("type")
            if kind not in COMMANDES_TYPES:
                kind = "info"
            slots[str(number)] = {
                "nom": str(conf.get("nom") or ""),
                "prefix": str(conf.get("prefix") or "+"),
                "description": str(conf.get("description") or ""),
                "actif": bool(conf.get("actif", False)),
                "type": kind,
                "salon_id": str(conf.get("salon_id") or ""),
                "roles": [str(value) for value in conf.get("roles") or []],
                "users": [str(value) for value in conf.get("users") or []],
                "salons_autorises": [str(value) for value in conf.get("salons_autorises") or []],
                "salons_interdits": [str(value) for value in conf.get("salons_interdits") or []],
                "supprimer_message": bool(conf.get("supprimer_message", False)),
                "contenu": cls._commande_contenu_values(kind, conf.get("contenu")),
            }
        return {"max": limit, "slots": slots}

    @classmethod
    def _custom_commands_schema(cls):
        return [
            {
                "id": kind,
                "label": label,
                "fields": [
                    {
                        "key": field[0],
                        "type": field[1],
                        "label": field[2],
                        "max": LIMITES_TEXTE_COMMANDES.get(field[0]),
                    }
                    for field in COMMANDES_CONTENU[kind]
                ],
            }
            for kind, label in COMMANDES_TYPES.items()
        ]

    @classmethod
    def _commande_couleur_saisie(cls, value):
        text = cls._text(value, "couleur", 7).strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
            raise web.HTTPBadRequest(text="Couleur invalide : utilise le format #RRGGBB.")
        return text.upper()

    def _parse_commande_contenu(self, guild, kind, value):
        expected = {field[0] for field in COMMANDES_CONTENU[kind]}
        if not isinstance(value, dict) or set(value) != expected:
            raise web.HTTPBadRequest(text="Contenu de la commande invalide.")
        if kind == "annonce":
            titre = self._text(value["titre"], "titre", 256).strip()
            if not titre:
                raise web.HTTPBadRequest(text="Renseigne le titre de l’annonce.")
            couleur = self._commande_couleur_saisie(value["couleur"])
            return {
                "titre": titre,
                "description": self._text(value["description"], "description", 2000).strip(),
                "couleur": int(couleur[1:], 16),
                "couleur_txt": couleur,
                "footer": self._text(value["footer"], "pied de page", 2048).strip(),
                "image": self._url(value["image"], "image"),
                "miniature": self._url(value["miniature"], "miniature"),
                "mention_role_id": self._optional_role(guild, value["mention_role_id"]),
            }
        if kind == "info":
            texte = self._text(value["texte"], "texte", 2000).strip()
            if not texte:
                raise web.HTTPBadRequest(text="Renseigne le texte du message.")
            couleur = self._commande_couleur_saisie(value["couleur"])
            return {
                "texte": texte,
                "titre": self._text(value["titre"], "titre", 256).strip(),
                "couleur": int(couleur[1:], 16),
                "couleur_txt": couleur,
                "embed": self._boolean(value["embed"], "embed"),
            }
        if kind == "boutons":
            boutons = value["boutons"]
            if not isinstance(boutons, list) or not 1 <= len(boutons) <= 3:
                raise web.HTTPBadRequest(text="Ajoute entre un et trois boutons.")
            clean = []
            for item in boutons:
                if not isinstance(item, dict) or set(item) != {"label", "url"}:
                    raise web.HTTPBadRequest(text="Bouton invalide.")
                label = self._text(item["label"], "libellé de bouton", 80).strip()
                url = self._url(item["url"], "lien de bouton")
                if not label or not url:
                    raise web.HTTPBadRequest(text="Chaque bouton doit avoir un texte et un lien.")
                clean.append({"label": label, "url": url})
            titre = self._text(value["titre"], "titre", 256).strip()
            if not titre:
                raise web.HTTPBadRequest(text="Renseigne le titre du message.")
            return {
                "titre": titre,
                "description": self._text(value["description"], "description", 2000).strip(),
                "boutons": clean,
            }
        if kind == "embed":
            message_id = self._text(value["message_id"], "identifiant de message", 32).strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", message_id):
                raise web.HTTPBadRequest(text="Renseigne l’identifiant d’un message enregistré.")
            return {"message_id": message_id}
        if kind in {"role_add", "role_remove"}:
            roles = self._role_ids(guild, [value["role_id"]], assignable=True)
            if not roles:
                raise web.HTTPBadRequest(text="Choisis un rôle attribuable.")
            if kind == "role_add":
                from cogs.commandes_personnalisees import role_autorisable_par_commande
                if not role_autorisable_par_commande(guild.get_role(roles[0])):
                    raise web.HTTPBadRequest(
                        text="Choisis un rôle attribuable sans permissions de gestion."
                    )
            return {"role_id": roles[0]}
        texte = self._text(value["texte"], "texte", 2000).strip()
        if not texte:
            raise web.HTTPBadRequest(text="Renseigne le texte du message.")
        return {
            "texte": texte,
            "mention_role_id": self._optional_role(guild, value["mention_role_id"]),
        }

    def _save_custom_commands(self, guild, data):
        from cogs.commandes_personnalisees import (
            get_conf,
            get_slot_dict,
            limite_commandes,
            sauvegarder,
            supprimer_slot,
            valider_nom,
            valider_prefixe,
        )

        slots = data.get("slots")
        if set(data) != {"max", "slots"} or not isinstance(slots, dict):
            raise web.HTTPBadRequest(text="Configuration des commandes invalide.")
        limit = limite_commandes(guild.id)
        expected = {str(number) for number in range(1, limit + 1)}
        if set(slots) != expected:
            raise web.HTTPBadRequest(text="Nombre de commandes personnalisées invalide.")
        bot = getattr(self, "bot", None)
        prepared = {}
        names = set()
        for number in range(1, limit + 1):
            item = slots[str(number)]
            if not isinstance(item, dict) or set(item) != CHAMPS_COMMANDE:
                raise web.HTTPBadRequest(text=f"Commande {number} invalide.")
            prefix = self._text(item["prefix"], "déclencheur", 1)
            if not valider_prefixe(prefix):
                raise web.HTTPBadRequest(
                    text="Préfixe invalide : utilise &, +, =, :, ! ou ?."
                )
            nom = self._text(item["nom"], "nom", 32).strip().lower()
            if not nom:
                prepared[number] = None
                continue
            if not re.fullmatch(r"[a-z0-9_-]{1,32}", nom) or nom in names:
                raise web.HTTPBadRequest(text="Nom de commande invalide ou déjà utilisé.")
            if bot is not None:
                erreur = valider_nom(nom, bot)
                if erreur:
                    raise web.HTTPBadRequest(text=erreur)
            names.add(nom)
            description = self._text(item["description"], "description", 100).strip()
            if not description:
                raise web.HTTPBadRequest(text="Renseigne la description de la commande.")
            kind = item["type"]
            if not isinstance(kind, str) or kind not in COMMANDES_TYPES:
                raise web.HTTPBadRequest(text="Type de commande invalide.")
            users = self._user_ids(item["users"], 50, "utilisateurs autorisés")
            salons_autorises = self._channel_ids(guild, item["salons_autorises"])
            salons_interdits = self._channel_ids(guild, item["salons_interdits"])
            if set(salons_autorises) & set(salons_interdits):
                raise web.HTTPBadRequest(
                    text="Un salon ne peut pas être autorisé et interdit à la fois."
                )
            conf = {
                "nom": nom,
                "prefix": prefix,
                "description": description,
                "actif": self._boolean(item["actif"], "actif"),
                "type": kind,
                "salon_id": self._channel_id(guild, item["salon_id"], discord.TextChannel),
                "roles": self._role_ids(guild, item["roles"]),
                "users": users,
                "salons_autorises": salons_autorises,
                "salons_interdits": salons_interdits,
                "supprimer_message": self._boolean(
                    item["supprimer_message"], "suppression du message"
                ),
                "contenu": self._parse_commande_contenu(guild, kind, item["contenu"]),
            }
            previous = get_conf(guild.id, number) or {}
            if previous.get("_nom_enregistre"):
                conf["_nom_enregistre"] = previous["_nom_enregistre"]
            prepared[number] = conf

        for number, conf in prepared.items():
            if conf is None:
                if get_conf(guild.id, number):
                    supprimer_slot(guild.id, number)
                continue
            target = get_slot_dict(guild.id, number)
            for key in list(target):
                if key != "slots":
                    del target[key]
            target.update(conf)
        sauvegarder()
        self._sync_custom_commands(guild)

    def _sync_custom_commands(self, guild):
        if getattr(self, "bot", None) is None:
            return
        from cogs.commandes_personnalisees import resynchroniser_guild

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(resynchroniser_guild(self.bot, guild))

        def done(result):
            try:
                result.result()
            except Exception:
                LOGGER.exception("Synchronisation des commandes personnalisées impossible.")

        task.add_done_callback(done)
