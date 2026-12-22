## By j6hf - systemes.py
## Pas de betises avec mon bot

import discord
from aiohttp import web

from dashboard import persistance
from dashboard.schemas import LIMITES_TEXTE_SYSTEMES, SYSTEMES_MODULES
from dashboard.validation import Validation


class Systemes(Validation):
    @staticmethod
    def _stats_options():
        from cogs.statistiques import STATS

        return [
            {"value": key, "label": details[1]}
            for key, details in STATS.items()
        ]

    @staticmethod
    def _systems_schema():
        return [
            {
                "id": module["id"],
                "label": module["label"],
                "description": module["description"],
                "fields": [
                    {
                        "key": field[0],
                        "type": field[1],
                        "label": field[2],
                        "max": LIMITES_TEXTE_SYSTEMES.get(field[1]),
                        **({"options": list(field[3])} if field[1] == "choice" else {}),
                    }
                    for field in module["fields"]
                ],
            }
            for module in SYSTEMES_MODULES
        ]

    @staticmethod
    def _systems_values(guild_id):
        from cogs.absences import get_conf as get_absences_conf
        from cogs.hierarchie import get_conf as get_hierarchie_conf
        from cogs.honeypot import get_hp_conf
        from cogs.invitations import get_inv_conf
        from cogs.prise_de_service import get_ps_conf
        from cogs.roles_tag import get_conf as get_tagroles_conf
        from cogs.statistiques import get_conf as get_stats_conf
        from cogs.suggestions import get_conf as get_suggestions_conf

        def ident(value):
            return str(value) if value else ""

        def idents(values):
            return [str(value) for value in values or []]

        suggestions = get_suggestions_conf(guild_id)
        tagroles = get_tagroles_conf(guild_id)
        absences = get_absences_conf(guild_id)
        hierarchie = get_hierarchie_conf(guild_id)
        invitations = get_inv_conf(guild_id)
        honeypot = get_hp_conf(guild_id)
        service = get_ps_conf(guild_id)
        stats = get_stats_conf(guild_id)

        return {
            "suggestions": {
                "actif": bool(suggestions.get("actif")),
                "salon_id": ident(suggestions.get("salon_id")),
                "role_vote_id": ident(suggestions.get("role_vote_id")),
                "role_staff_id": ident(suggestions.get("role_staff_id")),
                "salon_ok_id": ident(suggestions.get("salon_ok_id")),
                "salon_ko_id": ident(suggestions.get("salon_ko_id")),
                "couleur": suggestions.get("couleur") or "Argent",
            },
            "tagroles": {
                "actif": bool(tagroles.get("actif")),
                "tag": str(tagroles.get("tag") or ""),
                "roles_add": idents(tagroles.get("roles_add")),
                "roles_remove": idents(tagroles.get("roles_remove")),
            },
            "absences": {
                "actif": bool(absences.get("actif")),
                "salon_id": ident(absences.get("salon_id")),
                "role_gerer_id": ident(absences.get("role_gerer_id")),
                "panel_salon_id": ident(absences.get("panel_salon_id")),
                "panel_titre": str(absences.get("panel_titre") or ""),
                "panel_texte": str(absences.get("panel_texte") or ""),
            },
            "hierarchie": {
                "actif": bool(hierarchie.get("actif")),
                "salon_id": ident(hierarchie.get("salon_id")),
                "afficher_membres": bool(hierarchie.get("afficher_membres", True)),
            },
            "invitations": {
                "channel_id": ident(invitations.get("channel_id")),
                "ping_nouveau_membre": bool(invitations.get("ping_nouveau_membre", True)),
            },
            "honeypot": {
                "sanction": honeypot.get("sanction") if honeypot.get("sanction") in {
                    "kick", "softban", "ban"
                } else "kick",
                "channel_id": ident(honeypot.get("channel_id")),
            },
            "service": {
                "salon_id": ident(service.get("salon_id")),
                "panel_titre": str(service.get("panel_titre") or ""),
                "panel_texte": str(service.get("panel_texte") or ""),
            },
            "statistiques": {
                "actif": bool(stats.get("actif")),
                "mode": stats.get("mode") if stats.get("mode") in {
                    "vocal", "message", "les_deux"
                } else "vocal",
                "role_suivi_id": ident(stats.get("role_suivi_id")),
                "categorie_id": ident(stats.get("categorie_id")),
                "stats_vocal": idents(stats.get("stats_vocal")),
                "stats_message": idents(stats.get("stats_message")),
            },
        }

    @classmethod
    def _system_value(cls, guild, field, value):
        kind = field[1]
        label = field[2]
        if kind == "bool":
            return cls._boolean(value, label)
        if kind == "channel":
            return cls._channel_id(guild, value)
        if kind == "category":
            return cls._channel_id(guild, value, discord.CategoryChannel)
        if kind == "role":
            role_ids = cls._role_ids(guild, [] if value in (None, "") else [value])
            return role_ids[0] if role_ids else None
        if kind == "roles":
            return cls._role_ids(guild, value)
        if kind == "choice":
            if value not in field[3]:
                raise web.HTTPBadRequest(text=f"Valeur invalide pour « {label} ».")
            return value
        if kind == "stats":
            from cogs.statistiques import STATS

            if not isinstance(value, list) or len(value) > 20:
                raise web.HTTPBadRequest(text=f"Valeur invalide pour « {label} ».")
            if any(not isinstance(item, str) or item not in STATS for item in value):
                raise web.HTTPBadRequest(text=f"Valeur invalide pour « {label} ».")
            return list(dict.fromkeys(value))
        return cls._text(value, label, LIMITES_TEXTE_SYSTEMES[kind]).strip()

    def _save_systems(self, guild, data):
        from cogs.absences import get_conf as get_absences_conf
        from cogs.hierarchie import get_conf as get_hierarchie_conf
        from cogs.honeypot import get_hp_conf
        from cogs.invitations import get_inv_conf
        from cogs.prise_de_service import get_ps_conf
        from cogs.roles_tag import get_conf as get_tagroles_conf
        from cogs.statistiques import get_conf as get_stats_conf
        from cogs.suggestions import get_conf as get_suggestions_conf
        from core.stockage import (
            ABSENCES_FILE,
            HIERARCHIE_FILE,
            HONEYPOT_FILE,
            INVITATIONS_FILE,
            PRISE_SERVICE_FILE,
            STATS_FILE,
            SUGGESTIONS_FILE,
            TAGROLES_FILE,
            absences_data,
            hierarchie_data,
            honeypot_config,
            invitations_data,
            prise_service_data,
            stats_config,
            suggestions_data,
            tagroles_data,
        )

        if not isinstance(data, dict) or set(data) != {
            module["id"] for module in SYSTEMES_MODULES
        }:
            raise web.HTTPBadRequest(text="Configuration des systèmes invalide.")

        values = {}
        for module in SYSTEMES_MODULES:
            item = data.get(module["id"])
            expected = {field[0] for field in module["fields"]}
            if not isinstance(item, dict) or set(item) != expected:
                raise web.HTTPBadRequest(
                    text=f"Configuration invalide pour {module['label']}."
                )
            values[module["id"]] = {
                field[0]: self._system_value(guild, field, item[field[0]])
                for field in module["fields"]
            }

        suggestions = get_suggestions_conf(guild.id)
        suggestions.update(values["suggestions"])
        persistance.sauvegarder_json(SUGGESTIONS_FILE, suggestions_data)

        tagroles = get_tagroles_conf(guild.id)
        tagroles.update(values["tagroles"])
        tagroles["tag"] = tagroles.get("tag") or None
        persistance.sauvegarder_json(TAGROLES_FILE, tagroles_data)

        absences = get_absences_conf(guild.id)
        absences.update(values["absences"])
        absences["panel_titre"] = absences.get("panel_titre") or None
        absences["panel_texte"] = absences.get("panel_texte") or None
        persistance.sauvegarder_json(ABSENCES_FILE, absences_data)

        hierarchie = get_hierarchie_conf(guild.id)
        hierarchie.update(values["hierarchie"])
        persistance.sauvegarder_json(HIERARCHIE_FILE, hierarchie_data)

        invitations = get_inv_conf(guild.id)
        invitations.update(values["invitations"])
        persistance.sauvegarder_json(INVITATIONS_FILE, invitations_data)

        honeypot = get_hp_conf(guild.id)
        if values["honeypot"]["channel_id"] != honeypot.get("channel_id"):
            honeypot["message_id"] = None
        honeypot.update(values["honeypot"])
        persistance.sauvegarder_json(HONEYPOT_FILE, honeypot_config)

        service = get_ps_conf(guild.id)
        if values["service"]["salon_id"] != service.get("salon_id"):
            service["message_id"] = None
        service.update(values["service"])
        service["panel_titre"] = service.get("panel_titre") or None
        service["panel_texte"] = service.get("panel_texte") or None
        persistance.sauvegarder_json(PRISE_SERVICE_FILE, prise_service_data)

        stats = get_stats_conf(guild.id)
        stats.update(values["statistiques"])
        persistance.sauvegarder_json(STATS_FILE, stats_config)
