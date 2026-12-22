## By j6hf - lecture.py
## Pas de betises avec mon bot

import re

from aiohttp import web

from core.langue import LANGUES, langue_serveur
from dashboard.commandes import CommandesPersonnalisees
from dashboard.droits import journaliser, acteur, verifier_roles_delegues
from dashboard.images import _arrival_image_path
from dashboard.schemas import (
    COMMANDES_TYPES,
    LIBELLES_JOURNAUX,
    REGLEMENT_COULEURS,
    TICKET_PANEL_COLORS,
)
from dashboard.systemes import Systemes

ACTIONS_ROLE = ("add_role", "remove_role", "toggle_role")
EVENEMENTS = ("arrivee", "depart")
FONCTIONS_PREMIUM = [
    "feature.server_settings",
    "feature.tickets",
    "feature.custom_commands",
    "feature.statistics",
    "feature.images",
    "feature.backups",
]


def _ident(value):
    return str(value) if value else ""


def _dictionnaire(value):
    return value if isinstance(value, dict) else {}


def _liste(value):
    return value if isinstance(value, list) else []


def _idents(values):
    propres = []
    for value in _liste(values):
        texte = "" if isinstance(value, bool) else str(value)
        if texte.isascii() and texte.isdecimal() and int(texte) > 0 and texte not in propres:
            propres.append(texte)
    return propres


def _couleur_hex(value, defaut):
    texte = str(value or "")
    return texte if re.fullmatch(r"#[0-9a-fA-F]{6}", texte) else defaut


def _salons(channels):
    return [{"id": str(channel.id), "name": channel.name} for channel in channels]


class Lecture(CommandesPersonnalisees, Systemes):
    async def _guild_settings(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        return web.json_response({
            "guild": {"id": str(guild.id), "name": guild.name},
            **self._category_data(guild, session["user"]["id"]),
            "csrf": session["csrf"],
        })

    async def _update_setting(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        try:
            payload = await request.json()
        except (ValueError, RecursionError, web.HTTPBadRequest) as exc:
            raise web.HTTPBadRequest(text="Corps JSON invalide.") from exc
        category = request.match_info["feature"]
        if not isinstance(payload, dict) or not isinstance(payload.get("config"), dict):
            raise web.HTTPBadRequest(text="Le corps doit contenir la configuration à enregistrer.")
        config = payload["config"]
        user_id = session["user"]["id"]
        actuelle = self._category_data(guild, user_id)["categories"]
        source = "economy" if category == "shop" else category
        verifier_roles_delegues(guild, acteur(request), category, actuelle.get(source), config)
        self._save_category(guild, category, config, user_id)
        if category == "captcha" and config.get("active") is False:
            await self._delete_captcha_channels(guild)
        journaliser(guild.id, user_id, "dashboard", f"réglages modifiés : {category}")
        categories = self._category_data(guild, user_id)["categories"]
        return web.json_response({
            "category": category,
            "config": categories.get(source),
            "csrf": session["csrf"],
        })

    @staticmethod
    def _category_data(guild, viewer_id=None):
        gid = guild.id
        return {
            "options": Lecture._options_values(guild),
            "categories": {
                "arrival": Lecture._arrival_values(gid),
                "messages": {},
                "embeds": Lecture._embeds_values(gid),
                "notifications": Lecture._notifications_values(gid),
                "vocal": Lecture._vocal_values(gid),
                "autoroles": Lecture._autoroles_values(gid),
                "tickets": Lecture._tickets_values(gid),
                "automod": Lecture._automod_values(gid),
                "logs": Lecture._logs_values(gid),
                "anti_raid": Lecture._anti_raid_values(gid),
                "captcha": Lecture._captcha_settings(gid),
                "rules": Lecture._rules_values(gid),
                "voice_ping": Lecture._voice_ping_values(gid),
                "custom_commands": Lecture._custom_commands_values(gid),
                "management": {"language": langue_serveur(gid)},
                "systems": Lecture._systems_values(gid),
                "economy": Lecture._economy_values(gid),
                "levels": Lecture._levels_values(guild),
                "premium": Lecture._premium_values(gid, viewer_id),
            },
            "systems_schema": Lecture._systems_schema(),
            "custom_commands_schema": Lecture._custom_commands_schema(),
            "notification_limits": {"max_sources": Lecture._limite_notifications(gid)},
            "voice_options": _salons((*guild.voice_channels, *guild.stage_channels)),
            "arrival_images": Lecture._arrival_images_values(gid),
        }

    @staticmethod
    def _options_values(guild):
        from cogs.journaux import CATEGORIES_SALONS, EVENTS

        return {
            "channels": _salons(guild.text_channels),
            "categories": _salons(guild.categories),
            "roles": [
                {
                    "id": str(role.id),
                    "name": role.name,
                    "assignable": role.is_assignable(),
                    "color": f"#{role.color.value:06X}",
                }
                for role in sorted(guild.roles, key=lambda item: item.position, reverse=True)
                if not role.is_default() and not role.managed
            ],
            "emojis": [
                {
                    "value": str(emoji),
                    "name": emoji.name,
                    "url": str(emoji.url),
                    "animated": bool(emoji.animated),
                }
                for emoji in guild.emojis
                if emoji.available
            ],
            "events": [
                {"id": event_id, "name": details[1], "group": details[0]}
                for event_id, details in EVENTS.items()
            ],
            "log_groups": [
                {"id": group, "name": name, "label": LIBELLES_JOURNAUX.get(group, group)}
                for group, name in CATEGORIES_SALONS.items()
            ],
            "languages": [
                {"id": code, "name": "Français" if code == "fr" else "English"} for code in LANGUES
            ],
            "stats": Systemes._stats_options(),
            "custom_command_types": [
                {"id": key, "name": label} for key, label in COMMANDES_TYPES.items()
            ],
        }

    @staticmethod
    def _limite_notifications(guild_id):
        from cogs.premium import limite_notifications

        return limite_notifications(guild_id)

    @staticmethod
    def _premium_values(guild_id, viewer_id):
        from cogs.premium import (
            MAX_SERVEURS_PREMIUM,
            est_premium_personne,
            id_premium_serveur,
            premium_editeur_autorise,
            premium_personne_expire_a,
            serveurs_premium,
        )

        connecte = viewer_id is not None
        actif = connecte and est_premium_personne(viewer_id)
        return {
            "user_active": actif,
            "user_expires_at": premium_personne_expire_a(viewer_id) if actif else None,
            "servers_used": len(serveurs_premium(viewer_id)) if actif else 0,
            "servers_max": MAX_SERVEURS_PREMIUM,
            "server_active": id_premium_serveur(guild_id) is not None,
            "editor": connecte and premium_editeur_autorise(guild_id, viewer_id),
            "features": FONCTIONS_PREMIUM,
        }

    @staticmethod
    def _arrival_values(guild_id):
        from cogs.bienvenue_depart import get_ad_conf

        conf = get_ad_conf(guild_id)
        return {
            nom: {
                "actif": bool(conf[nom].get("actif")),
                "salon_id": _ident(conf[nom].get("salon_id")),
                "message": str(conf[nom].get("message") or ""),
                "message_personnalise": bool(conf[nom].get("message_personnalise")),
                "image": bool(conf[nom].get("image", True)),
                "couleur": str(conf[nom].get("couleur") or "argent"),
            }
            for nom in EVENEMENTS
        }

    @staticmethod
    def _arrival_images_values(guild_id):
        from cogs.bienvenue_depart import get_ad_conf

        conf = get_ad_conf(guild_id)
        return {
            nom: {
                "custom": _arrival_image_path(guild_id, conf[nom].get("image_file")) is not None,
                "url": f"/api/guilds/{guild_id}/arrival-image/{nom}",
            }
            for nom in EVENEMENTS
        }

    @staticmethod
    def _saved_embed_values(embed):
        data = _dictionnaire(embed)
        return {
            **{
                cle: str(data.get(cle) or "")
                for cle in ("title", "description", "footer", "image", "thumbnail")
            },
            "color": _couleur_hex(data.get("color"), "#54BFAE"),
        }

    @staticmethod
    def _message_action_values(action):
        genre = action.get("type") or action.get("action")
        if genre in ACTIONS_ROLE:
            return {"type": genre, "role_id": str(action.get("role_id") or "")}
        if genre == "reply":
            return {"type": genre, "text": str(action.get("text") or "")}
        if genre == "link":
            return {"type": genre, "url": str(action.get("url") or "")}
        return None

    @staticmethod
    def _message_buttons_values(buttons):
        boutons = []
        for button in _liste(buttons):
            if not isinstance(button, dict):
                continue
            brut = button.get("actions")
            if not isinstance(brut, list) or not brut:
                brut = [button]
            actions = [
                action
                for action in (
                    Lecture._message_action_values(item) for item in brut if isinstance(item, dict)
                )
                if action is not None
            ]
            lien = len(actions) == 1 and actions[0]["type"] == "link"
            boutons.append({
                "label": str(button.get("label") or ""),
                "emoji": str(button.get("emoji") or ""),
                "style": "link" if lien else str(button.get("style") or "primary"),
                "actions": actions,
            })
        return boutons

    @staticmethod
    def _embeds_values(guild_id):
        from core.stockage import messages_panel_data

        racine = _dictionnaire(messages_panel_data.get(str(guild_id)))
        return {
            "limit": Lecture._limite_messages_enregistres(guild_id),
            "items": [
                {
                    "id": str(item.get("id") or ""),
                    "channel_id": str(item.get("channel_id") or ""),
                    "mode": "plain" if item.get("mode") == "plain" else "embed",
                    "content": str(item.get("content") or ""),
                    "embed": Lecture._saved_embed_values(item.get("embed")),
                    "buttons": Lecture._message_buttons_values(item.get("buttons")),
                    "published_message_ids": [
                        str(value) for value in _liste(item.get("published_message_ids"))
                    ],
                }
                for item in _liste(racine.get("items"))
                if isinstance(item, dict)
            ],
        }

    @staticmethod
    def _notifications_values(guild_id):
        from core.stockage import notifications_data

        racine = _dictionnaire(notifications_data.get(str(guild_id)))
        adresses = {
            "youtube": "https://www.youtube.com/channel/{}",
            "twitch": "https://www.twitch.tv/{}",
        }
        return {
            "active": bool(racine.get("active")),
            "sources": [
                {
                    "id": str(item.get("id") or ""),
                    "platform": str(item.get("platform") or ""),
                    "source": adresses.get(item.get("platform"), "{}").format(item.get("source") or ""),
                    "channel_id": str(item.get("channel_id") or ""),
                    "message": str(item.get("message") or ""),
                    "active": bool(item.get("active", True)),
                    "use_embed": bool(item.get("use_embed", False)),
                }
                for item in _liste(racine.get("sources"))
                if isinstance(item, dict)
            ],
        }

    @staticmethod
    def _voice_ping_values(guild_id):
        from core.stockage import pingvocal_data

        alerte = next(
            (item for item in _liste(pingvocal_data.get(str(guild_id))) if isinstance(item, dict)),
            None,
        )
        return {
            "active": alerte is not None and alerte.get("actif") is not False,
            "voice_channel_id": _ident(alerte.get("salon_vocal")) if alerte else "",
            "role_id": _ident(alerte.get("role")) if alerte else "",
            "text_channel_id": _ident(alerte.get("salon_texte")) if alerte else "",
        }

    @staticmethod
    def _vocal_values(guild_id):
        from core.stockage import vocal_support_data

        support = _dictionnaire(vocal_support_data.get(str(guild_id)))
        return {
            "support": {
                "active": bool(support.get("actif", False)),
                "channel_id": _ident(support.get("salon_id")),
                "phrase": str(support.get("phrase") or ""),
                "voice": str(support.get("voix") or "homme"),
                "delai_entree": int(support.get("delai_entree", 3)),
                "delai_sortie": int(support.get("delai_sortie", 5)),
                "anti_spam": int(support.get("anti_spam", 20)),
            },
            "ping": Lecture._voice_ping_values(guild_id),
        }

    @staticmethod
    def _autoroles_values(guild_id):
        from cogs.roles_automatiques import get_roles_auto, get_roles_vocaux

        return {
            "role_ids": [str(role_id) for role_id in get_roles_auto(guild_id)],
            "voice": get_roles_vocaux(guild_id),
        }

    @staticmethod
    def _raison_ticket_values(raison, roles_staff, roles_acces):
        roles = raison.get("role_ids")
        if not isinstance(roles, list):
            roles = [raison.get("role_id")]
        return {
            "id": str(raison.get("id") or ""),
            "nom": str(raison.get("nom") or ""),
            "description": str(raison.get("description") or ""),
            "emoji": str(raison.get("emoji") or ""),
            "actif": bool(raison.get("actif", True)),
            "motif_requis": bool(raison.get("motif_requis", False)),
            "role_ids": list(dict.fromkeys([*roles_staff, *_idents(roles)])),
            "access_role_ids": list(
                dict.fromkeys([*roles_acces, *_idents(raison.get("access_role_ids"))])
            ),
            "category_id": _ident(raison.get("category_id") or raison.get("categorie_id")),
        }

    @staticmethod
    def _tickets_values(guild_id):
        from cogs.tickets import get_ticket_conf
        from core.stockage import ticket_config

        racine = _dictionnaire(ticket_config.get(str(guild_id)))
        conf = get_ticket_conf(guild_id, 1)
        roles_staff = _idents(racine.get("moderator_role_ids"))
        roles_acces = _idents(racine.get("extra_role_ids"))
        couleur = str(conf.get("couleur") or "")
        textes = (
            "titre", "description", "auteur", "auteur_image", "miniature", "pied_de_page",
            "image_url", "texte_ouverture", "texte_fermeture",
        )
        return {
            "active": bool(racine.get("actif", True)),
            "approval_required": bool(racine.get("approbation_requise", False)),
            "approval_channel_id": _ident(racine.get("salon_demandes_id")),
            "reason_required": bool(racine.get("motif_requis", False)),
            "logs_channel_id": _ident(racine.get("logs_salon_id")),
            "panel_channel_id": _ident(racine.get("panel_salon_id")),
            "systems": {
                "1": {
                    **{cle: str(conf.get(cle) or "") for cle in textes},
                    "actif": bool(conf.get("actif", True)),
                    "mode_affichage": str(conf.get("mode_affichage") or "embed"),
                    "mode_choix": str(conf.get("mode_choix") or "menu"),
                    "priorite_mode": str(conf.get("priorite_mode") or "aucun"),
                    "couleur": TICKET_PANEL_COLORS.get(couleur, _couleur_hex(couleur, "#6C5CE7")),
                    "custom_image_url": (
                        f"/api/guilds/{guild_id}/ticket-image/1" if conf.get("image_path") else ""
                    ),
                    "raisons": [
                        Lecture._raison_ticket_values(raison, roles_staff, roles_acces)
                        for raison in _liste(conf.get("raisons"))
                        if isinstance(raison, dict)
                    ],
                },
            },
        }

    @staticmethod
    def _logs_values(guild_id):
        from cogs.journaux import CATEGORIES_SALONS, get_conf

        conf = get_conf(guild_id)
        salons = _dictionnaire(conf.get("salons"))
        return {
            "active": bool(conf.get("actif")),
            "events": list(conf.get("events") or []),
            "channels": {group: _ident(salons.get(group)) for group in CATEGORIES_SALONS},
            "category_id": _ident(conf.get("categorie_id")),
        }

    @staticmethod
    def _automod_values(guild_id):
        from securite.stockage import config

        conf = config(guild_id)
        spam = conf.get("anti_spam", {})
        liens = conf.get("anti_lien", {})
        mentions = conf.get("anti_mention", {})
        return {
            "active": bool(conf.get("actif", True)),
            "anti_spam": {
                "active": bool(spam.get("actif", True)),
                "flood_messages": spam.get("flood_messages", 6),
                "flood_fenetres": spam.get("flood_fenetres", 5),
                "dup_messages": spam.get("dup_messages", 3),
                "dup_fenetres": spam.get("dup_fenetres", 30),
            },
            "anti_lien": {
                "active": bool(liens.get("actif", True)),
                "mode_invitation": liens.get("mode_invitation", "propre"),
                "mode_lien": liens.get("mode_lien", "autoriser"),
            },
            "anti_mention": {
                "active": bool(mentions.get("actif", True)),
                "max_utilisateurs": mentions.get("max_utilisateurs", 5),
                "max_roles": mentions.get("max_roles", 3),
            },
        }

    @staticmethod
    def _anti_raid_values(guild_id):
        from securite.stockage import config

        conf = config(guild_id)
        raid = conf.get("anti_raid", {})
        nuke = conf.get("anti_nuke", {})
        anti_bot = conf.get("anti_bot", {})
        return {
            "active": bool(conf.get("actif", True)),
            "anti_raid": {
                "active": bool(raid.get("actif", True)),
                "vague_membres": raid.get("vague_membres", 8),
                "vague_fenetre": raid.get("vague_fenetre", 20),
                "comptes_recents_jours": raid.get("comptes_recents_jours", 7),
                "expulser_arrivants": bool(raid.get("expulser_arrivants", False)),
            },
            "anti_nuke": {
                "active": bool(nuke.get("actif", True)),
                "combo_actif": bool(nuke.get("combo_actif", True)),
            },
            "anti_webhook": {"active": bool(conf.get("anti_webhook", {}).get("actif", True))},
            "anti_bot": {
                "active": bool(anti_bot.get("actif", False)),
                "bypass_users": _idents(anti_bot.get("ajouteurs_autorises")),
            },
        }

    @staticmethod
    def _captcha_settings(guild_id):
        from cogs.verification import get_verif_conf

        conf = get_verif_conf(guild_id)
        return {
            "active": bool(conf.get("captcha_salon_actif", False)),
            "category_id": _ident(conf.get("captcha_categorie_id")),
            "anti_double": bool(conf.get("captcha_anti_double_compte", False)),
            "role_ids": _idents(conf.get("roles_ajout")),
            "unverified_role_ids": _idents(conf.get("roles_non_verifies")),
        }

    @staticmethod
    def _rules_values(guild_id):
        from core.stockage import reglement_config

        conf = _dictionnaire(reglement_config.get(str(guild_id)))
        couleur = conf.get("couleur")
        return {
            "titre": str(conf.get("titre") or ""),
            "description": str(conf.get("description") or ""),
            "couleur": couleur if couleur in REGLEMENT_COULEURS else "success",
            "salon_id": _ident(conf.get("salon")),
            "roles_ajout": _idents(conf.get("roles_ajout")),
            "roles_retrait": _idents(conf.get("roles_retrait")),
            "acceptations": len(conf.get("acceptations") or []),
        }

    @staticmethod
    def _economy_values(guild_id):
        from cogs.economie import get_magasin, get_reglages_economie

        conf = get_reglages_economie(guild_id)
        return {
            "active": conf["active"],
            "daily_min": conf["quotidien_min"],
            "daily_max": conf["quotidien_max"],
            "work_min": conf["travail_min"],
            "work_max": conf["travail_max"],
            "daily_cooldown_hours": conf["delai_quotidien_heures"],
            "work_cooldown_minutes": conf["delai_travail_minutes"],
            "articles": get_magasin(guild_id),
        }

    @staticmethod
    def _levels_values(guild):
        from cogs.niveaux import get_conf

        conf = get_conf(guild.id)
        existants = {channel.id for channel in guild.text_channels}
        return {
            "active": bool(conf["actif"]),
            "xp_message": conf["xp_message"],
            "xp_voice": conf["xp_vocal"],
            "channel_ids": [str(value) for value in conf["logs_ids"] if value in existants],
            "color": conf["couleur"],
        }
