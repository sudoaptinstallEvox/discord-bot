## By j6hf - test_dashboard_configuration.py
## Pas de betises avec mon bot

import unittest
import json
import ipaddress
import tempfile
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

import cogs.economie as economy
import cogs.niveaux as levels
from dashboard import Dashboard


class DashboardConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = Dashboard.__new__(Dashboard)
        self.guild = SimpleNamespace(id=7654321)

    def test_ticket_emoji_accepts_server_emoji_and_unicode(self):
        custom = SimpleNamespace(
            id=123456789012345678,
            name="party",
            animated=False,
            available=True,
        )
        guild = SimpleNamespace(emojis=[custom])

        self.assertEqual(
            self.dashboard._ticket_emoji(guild, "<:party:123456789012345678>"),
            "<:party:123456789012345678>",
        )
        self.assertEqual(
            self.dashboard._ticket_emoji(guild, ":party:"),
            "<:party:123456789012345678>",
        )
        self.assertEqual(self.dashboard._ticket_emoji(guild, "🎫"), "🎫")
        self.assertIsNone(self.dashboard._ticket_emoji(guild, ""))

    def test_ticket_emoji_rejects_unavailable_or_foreign_custom_emoji(self):
        unavailable = SimpleNamespace(id=123456789012345678, available=False)
        guild = SimpleNamespace(emojis=[unavailable])

        with self.assertRaises(web.HTTPBadRequest):
            self.dashboard._ticket_emoji(guild, "<:party:123456789012345678>")
        with self.assertRaises(web.HTTPBadRequest):
            self.dashboard._ticket_emoji(
                SimpleNamespace(emojis=[]), "<:party:123456789012345678>"
            )
        with self.assertRaises(web.HTTPBadRequest):
            self.dashboard._ticket_emoji(guild, "not-an-emoji")
        with self.assertRaises(web.HTTPBadRequest):
            self.dashboard._ticket_emoji(guild, "text🎫")

    def test_webhook_url_accepts_discord_endpoint_only(self):
        url = "https://discord.com/api/webhooks/123456789012345678/token-value"

        self.assertEqual(Dashboard._webhook_url(url), url)
        self.assertEqual(
            Dashboard._webhook_url(
                "https://ptb.discordapp.com/api/webhooks/123456789012345678/token"
            ),
            "https://ptb.discordapp.com/api/webhooks/123456789012345678/token",
        )
        for invalid in (
            "http://discord.com/api/webhooks/123/token",
            "https://discord.com.evil.test/api/webhooks/123/token",
            "https://example.com/api/webhooks/123/token",
            "https://discord.com/api/webhooks/123/token?next=https://evil.test",
            "https://user:pass@discord.com/api/webhooks/123/token",
        ):
            with self.subTest(url=invalid), self.assertRaises(web.HTTPBadRequest):
                Dashboard._webhook_url(invalid)

    def test_notifications_save_respects_free_source_limit(self):
        source = {
            "id": "1234abcd",
            "platform": "youtube",
            "source": f"https://www.youtube.com/channel/UC{'a' * 22}",
            "channel_id": "123",
            "message": "{video.title}",
            "active": True,
            "use_embed": False,
        }
        stored = {}
        with (
            patch("core.stockage.notifications_data", stored),
            patch("dashboard.persistance.sauvegarder_json") as save,
            patch("cogs.premium.limite_notifications", return_value=1),
            patch.object(Dashboard, "_channel_id", return_value=123),
        ):
            self.dashboard._save_category(
                self.guild,
                "notifications",
                {"active": True, "sources": [source]},
            )
            save.assert_called_once()

            with self.assertRaises(web.HTTPBadRequest):
                self.dashboard._save_category(
                    self.guild,
                    "notifications",
                    {
                        "active": True,
                        "sources": [
                            source,
                            {**source, "id": "5678abcd", "source": "https://twitch.tv/streamer"},
                        ],
                    },
                )

        self.assertEqual(len(stored["7654321"]["sources"]), 1)

    def test_notifications_allow_three_sources_with_linked_premium(self):
        source = {
            "id": "1234abcd",
            "platform": "youtube",
            "source": f"https://www.youtube.com/channel/UC{'a' * 22}",
            "channel_id": "123",
            "message": "{video.title}",
            "active": True,
            "use_embed": False,
        }
        stored = {}
        sources = [
            {**source, "id": f"1234abcd{index}", "source": f"https://www.youtube.com/channel/UC{chr(97 + index) * 22}"}
            for index in range(3)
        ]
        with (
            patch("core.stockage.notifications_data", stored),
            patch("dashboard.persistance.sauvegarder_json"),
            patch("cogs.premium.limite_notifications", return_value=3),
            patch.object(Dashboard, "_channel_id", return_value=123),
        ):
            self.dashboard._save_category(
                self.guild,
                "notifications",
                {"active": True, "sources": sources},
            )

        self.assertEqual(len(stored["7654321"]["sources"]), 3)

    def test_ticket_reason_emoji_falls_back_to_standard_unicode(self):
        from cogs.tickets import emoji_pour_raison

        with patch("cogs.tickets.emoji_pour_option", return_value=None):
            emoji = emoji_pour_raison("<:removed:123456789012345678>")

        self.assertEqual(str(emoji), "🎫")

    def test_economy_configuration_preserves_defaults_and_accepts_custom_ranges(self):
        payload = {
            "active": True,
            "daily_min": 200,
            "daily_max": 400,
            "work_min": 50,
            "work_max": 150,
            "daily_cooldown_hours": 36,
            "work_cooldown_minutes": 90,
        }
        stored = {}
        with (
            patch("core.stockage.economie_config", stored),
            patch("dashboard.persistance.sauvegarder_json") as save,
        ):
            self.dashboard._save_category(self.guild, "economy", payload)

        self.assertEqual(stored["7654321"]["quotidien_min"], 200)
        self.assertEqual(stored["7654321"]["quotidien_max"], 400)
        self.assertEqual(stored["7654321"]["travail_min"], 50)
        self.assertEqual(stored["7654321"]["travail_max"], 150)
        self.assertEqual(stored["7654321"]["delai_quotidien_heures"], 36)
        self.assertEqual(stored["7654321"]["delai_travail_minutes"], 90)
        save.assert_called_once()

    def test_economy_rejects_reversed_rewards_without_persisting_partial_values(self):
        payload = {
            "active": True,
            "daily_min": 400,
            "daily_max": 200,
            "work_min": 50,
            "work_max": 150,
            "daily_cooldown_hours": 24,
            "work_cooldown_minutes": 60,
        }
        stored = {}
        with (
            patch("core.stockage.economie_config", stored),
            patch("dashboard.persistance.sauvegarder_json"),
            self.assertRaises(web.HTTPBadRequest),
        ):
            self.dashboard._save_category(self.guild, "economy", payload)
        self.assertEqual(stored, {})

    def test_economy_runtime_settings_keep_existing_defaults(self):
        with patch.object(economy, "economie_config", {"7654321": {"actif": True}}):
            self.assertEqual(
                economy.get_reglages_economie(7654321),
                {
                    "active": True,
                    "quotidien_min": 100,
                    "quotidien_max": 250,
                    "travail_min": 25,
                    "travail_max": 100,
                    "delai_quotidien_heures": 24,
                    "delai_travail_minutes": 60,
                },
            )

    def test_levels_save_multiple_channels_and_normalize_embed_color(self):
        payload = {
            "active": True,
            "xp_message": 7,
            "xp_voice": 4,
            "channel_ids": ["100", "200"],
            "color": "#aabbcc",
        }
        stored = {}
        with (
            patch.object(levels, "niveaux_config", stored),
            patch.object(levels, "sauvegarder_niveaux"),
            patch.object(Dashboard, "_channel_id", side_effect=[100, 200]),
        ):
            self.dashboard._save_category(self.guild, "levels", payload)

        self.assertEqual(stored["7654321"]["logs_ids"], [100, 200])
        self.assertEqual(stored["7654321"]["logs_id"], 100)
        self.assertEqual(stored["7654321"]["couleur"], "#AABBCC")

    def test_legacy_level_channel_migrates_and_embed_uses_custom_color(self):
        stored = {"7654321": {"logs_id": "100", "couleur": "#010203"}}
        with patch.object(levels, "niveaux_config", stored):
            config = levels.get_conf(self.guild.id)
            self.assertEqual(config["logs_ids"], [100])
            self.assertEqual(config["logs_id"], 100)
            self.assertEqual(config["couleur"], "#010203")

            guild = SimpleNamespace(name="Test", get_role=lambda role_id: None)
            member = SimpleNamespace(
                guild=guild,
                mention="<@123>",
                display_avatar=SimpleNamespace(url="https://example.test/avatar.png"),
            )
            embed = levels.construire_embed_palier(
                member, {**config, "paliers": []},
                {"xp": 50, "roles": [], "custom": ""}, 50,
            )
            self.assertEqual(embed.color.value, 0x010203)

    def test_captcha_settings_save_category_roles_and_privacy_option(self):
        stored = {
            "roles_ajout": [],
            "roles_non_verifies": [],
        }
        payload = {
            "active": True,
            "category_id": "200",
            "anti_double": True,
            "role_ids": ["300"],
            "unverified_role_ids": ["400"],
        }
        with (
            patch("cogs.verification.get_verif_conf", return_value=stored),
            patch("cogs.verification.sauvegarder_verif") as save,
            patch.object(Dashboard, "_channel_id", return_value=200),
            patch.object(Dashboard, "_role_ids", side_effect=[[300], [400]]),
        ):
            self.dashboard._save_category(self.guild, "captcha", payload)

        self.assertTrue(stored["captcha_salon_actif"])
        self.assertEqual(stored["captcha_categorie_id"], 200)
        self.assertTrue(stored["captcha_anti_double_compte"])
        self.assertEqual(stored["roles_ajout"], [300])
        self.assertEqual(stored["roles_non_verifies"], [400])
        self.assertTrue(stored["verification_arrivee"])
        save.assert_called_once()

    def test_guild_settings_category_payload_contains_all_dashboard_modules(self):
        arrival_event = {
            "actif": False,
            "salon_id": None,
            "message": "",
            "message_personnalise": False,
            "image": False,
            "couleur": "gris",
            "image_file": None,
        }
        levels_config = {
            "actif": False,
            "xp_message": 5,
            "xp_vocal": 2,
            "logs_ids": [],
            "couleur": "#AABBCC",
        }
        economy_config = {
            "active": False,
            "quotidien_min": 1,
            "quotidien_max": 2,
            "travail_min": 1,
            "travail_max": 2,
            "delai_quotidien_heures": 24,
            "delai_travail_minutes": 60,
        }
        guild = SimpleNamespace(
            id=7654321,
            text_channels=[],
            voice_channels=[],
            stage_channels=[],
            categories=[],
            roles=[],
            emojis=[],
        )
        security = {
            "actif": False,
            "anti_spam": {},
            "anti_lien": {},
            "anti_mention": {},
            "anti_raid": {},
            "anti_nuke": {},
            "anti_webhook": {},
        }
        patches = [
            patch("core.stockage.arrivee_depart_config", {}),
            patch("core.stockage.autorole_config", {}),
            patch("core.stockage.langue_data", {}),
            patch("core.stockage.logs_config", {}),
            patch("core.stockage.messages_panel_data", {}),
            patch("core.stockage.notifications_data", {}),
            patch("core.stockage.pingvocal_data", {}),
            patch("core.stockage.ticket_config", {}),
            patch("core.stockage.vocal_support_data", {}),
            patch("cogs.bienvenue_depart.get_ad_conf", return_value={
                "arrivee": arrival_event.copy(),
                "depart": arrival_event.copy(),
            }),
            patch("cogs.journaux.CATEGORIES_SALONS", {}),
            patch("cogs.journaux.EVENTS", {}),
            patch("cogs.journaux.get_conf", return_value={}),
            patch("cogs.roles_automatiques.get_roles_auto", return_value=[]),
            patch("cogs.roles_automatiques.get_roles_vocaux", return_value=[]),
            patch("cogs.tickets.get_ticket_conf", return_value={}),
            patch("cogs.niveaux.get_conf", return_value=levels_config),
            patch("cogs.economie.get_reglages_economie", return_value=economy_config),
            patch("cogs.economie.get_magasin", return_value=[]),
            patch("securite.stockage.config", return_value=security),
            patch("core.langue.langue_serveur", return_value="fr"),
            patch("cogs.premium.est_premium_personne", return_value=False),
            patch("cogs.premium.id_premium_serveur", return_value=None),
            patch("cogs.suggestions.get_conf", return_value={}),
            patch("cogs.roles_tag.get_conf", return_value={}),
            patch("cogs.absences.get_conf", return_value={}),
            patch("cogs.hierarchie.get_conf", return_value={}),
            patch("cogs.invitations.get_inv_conf", return_value={}),
            patch("cogs.honeypot.get_hp_conf", return_value={}),
            patch("cogs.prise_de_service.get_ps_conf", return_value={}),
            patch("cogs.statistiques.get_conf", return_value={}),
        ]
        with ExitStack() as stack:
            for active_patch in patches:
                stack.enter_context(active_patch)
            settings = Dashboard._category_data(guild)

        self.assertEqual(
            set(settings["categories"]),
            {
                "arrival", "messages", "notifications", "vocal", "autoroles",
                "tickets", "automod", "logs", "anti_raid", "captcha",
                "management", "economy", "levels", "premium",
                "systems", "rules", "voice_ping", "custom_commands", "embeds",
            },
        )

    def test_systems_save_updates_module_configs(self):
        stores = {
            name: {}
            for name in (
                "suggestions", "tagroles", "absences", "hierarchie",
                "invitations", "honeypot", "service", "statistiques",
            )
        }
        payload = {
            "suggestions": {
                "actif": True, "salon_id": "", "role_vote_id": "",
                "role_staff_id": "", "salon_ok_id": "", "salon_ko_id": "",
                "couleur": "Violet",
            },
            "tagroles": {
                "actif": False, "tag": "abc", "roles_add": [],
                "roles_remove": [],
            },
            "absences": {
                "actif": False, "salon_id": "", "role_gerer_id": "",
                "panel_salon_id": "", "panel_titre": "", "panel_texte": "",
            },
            "hierarchie": {
                "actif": False, "salon_id": "", "afficher_membres": True,
            },
            "invitations": {
                "channel_id": "", "ping_nouveau_membre": True,
            },
            "honeypot": {"sanction": "ban", "channel_id": ""},
            "service": {
                "salon_id": "", "panel_titre": "", "panel_texte": "",
            },
            "statistiques": {
                "actif": False, "mode": "vocal", "role_suivi_id": "",
                "categorie_id": "", "stats_vocal": ["bots"],
                "stats_message": [],
            },
        }
        with (
            patch("cogs.suggestions.get_conf", return_value=stores["suggestions"]),
            patch("cogs.roles_tag.get_conf", return_value=stores["tagroles"]),
            patch("cogs.absences.get_conf", return_value=stores["absences"]),
            patch("cogs.hierarchie.get_conf", return_value=stores["hierarchie"]),
            patch("cogs.invitations.get_inv_conf", return_value=stores["invitations"]),
            patch("cogs.honeypot.get_hp_conf", return_value=stores["honeypot"]),
            patch("cogs.prise_de_service.get_ps_conf", return_value=stores["service"]),
            patch("cogs.statistiques.get_conf", return_value=stores["statistiques"]),
            patch("dashboard.persistance.sauvegarder_json"),
            patch.object(Dashboard, "_channel_id", return_value=None),
            patch.object(Dashboard, "_role_ids", return_value=[]),
        ):
            self.dashboard._save_systems(self.guild, payload)

        self.assertTrue(stores["suggestions"]["actif"])
        self.assertEqual(stores["suggestions"]["couleur"], "Violet")
        self.assertEqual(stores["tagroles"]["tag"], "abc")
        self.assertEqual(stores["honeypot"]["sanction"], "ban")
        self.assertEqual(stores["statistiques"]["stats_vocal"], ["bots"])

    def test_rules_save_updates_reglement_config(self):
        stored = {}
        payload = {
            "titre": "Règlement",
            "description": "Sois respectueux.",
            "couleur": "success",
            "salon_id": "100",
            "roles_ajout": ["200"],
            "roles_retrait": ["300"],
            "acceptations": 0,
        }
        with (
            patch("core.stockage.reglement_config", stored),
            patch("dashboard.persistance.sauvegarder_json") as save,
            patch.object(Dashboard, "_channel_id", return_value=100),
            patch.object(Dashboard, "_role_ids", side_effect=[[200], [300]]),
        ):
            self.dashboard._save_category(self.guild, "rules", payload)

        self.assertEqual(stored["7654321"]["titre"], "Règlement")
        self.assertEqual(stored["7654321"]["salon"], 100)
        self.assertEqual(stored["7654321"]["roles_ajout"], [200])
        self.assertEqual(stored["7654321"]["acceptations"], [])
        save.assert_called_once()

    def test_rules_save_rejects_missing_title_or_channel(self):
        with (
            patch("core.stockage.reglement_config", {}),
            patch("dashboard.persistance.sauvegarder_json"),
            patch.object(Dashboard, "_channel_id", return_value=None),
            self.assertRaises(web.HTTPBadRequest),
        ):
            self.dashboard._save_category(self.guild, "rules", {
                "titre": "Règlement",
                "description": "Texte",
                "couleur": "success",
                "salon_id": "",
                "roles_ajout": [],
                "roles_retrait": [],
                "acceptations": 0,
            })

    def test_voice_ping_save_replaces_alerts_and_generates_id(self):
        stored = {}
        payload = {
            "alerts": [{
                "id": "",
                "voice_channel_id": "10",
                "role_id": "30",
                "text_channel_id": "20",
            }],
        }
        with (
            patch("core.stockage.pingvocal_data", stored),
            patch("dashboard.persistance.sauvegarder_json") as save,
            patch.object(Dashboard, "_voice_channel_ids", return_value=[10]),
            patch.object(Dashboard, "_channel_id", return_value=20),
            patch.object(Dashboard, "_role_ids", return_value=[30]),
        ):
            self.dashboard._save_category(self.guild, "voice_ping", payload)

        alerts = stored["7654321"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(len(alerts[0]["id"]), 8)
        self.assertEqual(alerts[0]["salon_vocal"], 10)
        self.assertEqual(alerts[0]["role"], 30)
        self.assertEqual(alerts[0]["salon_texte"], 20)
        save.assert_called_once()

    def test_voice_ping_save_rejects_duplicate_alert(self):
        alert = {
            "id": "1234abcd",
            "voice_channel_id": "10",
            "role_id": "30",
            "text_channel_id": "20",
        }
        with (
            patch("core.stockage.pingvocal_data", {}),
            patch("dashboard.persistance.sauvegarder_json"),
            patch.object(Dashboard, "_voice_channel_ids", return_value=[10]),
            patch.object(Dashboard, "_channel_id", return_value=20),
            patch.object(Dashboard, "_role_ids", return_value=[30]),
            self.assertRaises(web.HTTPBadRequest),
        ):
            self.dashboard._save_category(
                self.guild, "voice_ping", {"alerts": [alert, dict(alert)]}
            )

    def test_custom_commands_save_updates_slot(self):
        target = {}
        payload = {
            "max": 1,
            "slots": {
                "1": {
                    "nom": "infos",
                    "prefix": "+",
                    "description": "Affiche les informations",
                    "actif": True,
                    "type": "info",
                    "salon_id": "",
                    "roles": [],
                    "users": [],
                    "salons_autorises": [],
                    "salons_interdits": [],
                    "supprimer_message": False,
                    "contenu": {
                        "texte": "Bonjour",
                        "titre": "Infos",
                        "couleur": "#AABBCC",
                        "embed": True,
                    },
                },
            },
        }
        with (
            patch("cogs.commandes_personnalisees.limite_commandes", return_value=1),
            patch("cogs.commandes_personnalisees.get_conf", return_value={}),
            patch("cogs.commandes_personnalisees.get_slot_dict", return_value=target),
            patch("cogs.commandes_personnalisees.supprimer_slot"),
            patch("cogs.commandes_personnalisees.sauvegarder") as save,
            patch("cogs.commandes_personnalisees.valider_nom", return_value=None),
            patch.object(Dashboard, "_channel_id", return_value=None),
            patch.object(Dashboard, "_channel_ids", return_value=[]),
            patch.object(Dashboard, "_role_ids", return_value=[]),
        ):
            self.dashboard._save_category(self.guild, "custom_commands", payload)

        self.assertEqual(target["nom"], "infos")
        self.assertEqual(target["prefix"], "+")
        self.assertEqual(target["contenu"]["couleur"], 0xAABBCC)
        self.assertEqual(target["contenu"]["couleur_txt"], "#AABBCC")
        save.assert_called_once()

    def test_custom_command_prefix_rejects_slash_and_whitespace(self):
        from cogs.commandes_personnalisees import valider_prefixe

        self.assertTrue(valider_prefixe("+"))
        self.assertTrue(valider_prefixe("!"))
        self.assertFalse(valider_prefixe("/"))
        self.assertFalse(valider_prefixe("a b"))
        self.assertFalse(valider_prefixe("toolong"))

    def test_custom_command_limits_are_three_and_ten(self):
        from cogs.premium import limite_commandes

        with patch("cogs.premium.premium_actif", return_value=False):
            self.assertEqual(limite_commandes(self.guild.id), 3)
        with patch("cogs.premium.premium_actif", return_value=True):
            self.assertEqual(limite_commandes(self.guild.id), 10)

    def test_custom_command_cannot_grant_a_role_with_management_permissions(self):
        safe_role = SimpleNamespace(
            is_assignable=lambda: True,
            permissions=SimpleNamespace(
                administrator=False,
                manage_guild=False,
                manage_roles=False,
                manage_channels=False,
                manage_webhooks=False,
                manage_messages=False,
                kick_members=False,
                ban_members=False,
                moderate_members=False,
            )
        )
        guild = SimpleNamespace(get_role=lambda role_id: safe_role)
        with patch.object(Dashboard, "_role_ids", return_value=[123]):
            self.assertEqual(
                self.dashboard._parse_commande_contenu(
                    guild, "role_add", {"role_id": "123"}
                ),
                {"role_id": 123},
            )

        safe_role.permissions.administrator = True
        with (
            patch.object(Dashboard, "_role_ids", return_value=[123]),
            self.assertRaises(web.HTTPBadRequest),
        ):
            self.dashboard._parse_commande_contenu(
                guild, "role_add", {"role_id": "123"}
            )

    def test_captcha_cannot_be_enabled_without_category_or_verification_role(self):
        payload = {
            "active": True,
            "category_id": "",
            "anti_double": False,
            "role_ids": [],
            "unverified_role_ids": [],
        }
        with (
            patch.object(Dashboard, "_channel_id", return_value=None),
            patch.object(Dashboard, "_role_ids", side_effect=[[], []]),
            self.assertRaises(web.HTTPBadRequest),
        ):
            self.dashboard._save_category(self.guild, "captcha", payload)

    def test_captcha_fingerprint_storage_is_atomic_json_and_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            dashboard = Dashboard.__new__(Dashboard)
            dashboard.captcha_fingerprints_file = Path(directory) / "fingerprints.json"
            dashboard.client_secret = "oauth-secret"
            fingerprint = dashboard._captcha_ip_fingerprint(7654321, "203.0.113.9")
            saved = {
                "7654321": [{
                    "user_id": "123",
                    "fingerprint": fingerprint,
                    "expires_at": 2000000000,
                }],
            }
            dashboard._save_captcha_fingerprints(saved)

            content = dashboard.captcha_fingerprints_file.read_text(encoding="utf-8")
            self.assertNotIn("203.0.113.9", content)
            self.assertEqual(len(fingerprint), 64)
            self.assertEqual(dashboard._load_captcha_fingerprints(), saved)
            self.assertEqual(json.loads(content), saved)

    def test_captcha_link_requires_a_uuid_token(self):
        valid = {
            "t": "7654321",
            "u": "123",
            "k": "6b150818-e98c-43ed-bb91-e3d39b77c3a4",
        }
        self.assertEqual(Dashboard._captcha_ids(valid), (7654321, 123, valid["k"]))
        with self.assertRaises(web.HTTPBadRequest):
            Dashboard._captcha_ids({**valid, "k": "not-a-token"})

    def test_captcha_ip_uses_forwarded_chain_only_from_trusted_proxy(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.trusted_proxies = {
            ipaddress.ip_address("127.0.0.1"),
            ipaddress.ip_address("10.0.0.2"),
        }
        request = SimpleNamespace(
            remote="127.0.0.1",
            headers={"X-Forwarded-For": "203.0.113.9, 10.0.0.2"},
        )
        self.assertEqual(dashboard._client_ip(request), "203.0.113.9")

        request.remote = "198.51.100.5"
        request.headers["X-Forwarded-For"] = "203.0.113.9"
        self.assertEqual(dashboard._client_ip(request), "198.51.100.5")


class CustomCommandRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_prefix_name_uses_the_configuration_of_its_guild(self):
        from cogs.commandes_personnalisees import CommandesPersosCog

        cog = CommandesPersosCog(SimpleNamespace())
        configurations = {
            101: {"nom": "test", "prefix": "+", "actif": True, "roles": [], "text": "France RP"},
            202: {"nom": "test", "prefix": "+", "actif": True, "roles": [], "text": "Roblox FR"},
        }

        for guild_id, expected in ((101, "France RP"), (202, "Roblox FR")):
            channel = SimpleNamespace(send=AsyncMock())
            guild = SimpleNamespace(id=guild_id, owner_id=999)
            author = SimpleNamespace(id=1, bot=False, roles=[])
            message = SimpleNamespace(
                guild=guild, channel=channel, author=author, content="+test"
            )
            config = configurations[guild_id]
            with (
                patch("cogs.commandes_personnalisees.limite_commandes", return_value=3),
                patch(
                    "cogs.commandes_personnalisees.get_conf",
                    side_effect=lambda current_guild, num: (
                        configurations[current_guild] if num == 1 else None
                    ),
                ),
                patch(
                    "cogs.commandes_personnalisees.construire_message",
                    return_value=(None, config["text"], None, None),
                ),
            ):
                await cog.on_message(message)

            channel.send.assert_awaited_once()
            self.assertEqual(channel.send.await_args.kwargs["content"], expected)


if __name__ == "__main__":
    unittest.main()
