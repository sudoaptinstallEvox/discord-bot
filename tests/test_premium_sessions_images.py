## By j6hf - test_premium_sessions_images.py
## Pas de betises avec mon bot

import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from PIL import Image

import cogs.premium as premium
from dashboard import ASSET_FILES, Dashboard
from dashboard.pages import langue_du_navigateur


class PremiumAccessTests(unittest.TestCase):
    def test_bot_owner_is_automatically_premium_and_can_edit(self):
        with patch("cogs.proprietaire_bot.est_owner_bot", return_value=True):
            self.assertTrue(premium.est_premium_personne(111111111111111111))
            self.assertTrue(premium.premium_editeur_autorise(33333, 111111111111111111))

    def test_only_linked_active_premium_account_can_edit(self):
        data = {
            "personnes": {
                "11111": {"date": 1000, "serveurs": {}},
                "22222": {"date": 1000, "serveurs": {}},
            },
        }
        with (
            patch.object(premium, "premium_data", data),
            patch.object(premium.time, "time", return_value=1001),
            patch.object(premium, "sauvegarder_premium") as save,
        ):
            self.assertEqual(premium.activer_serveur_premium(33333, 11111), "ok")
            self.assertTrue(premium.premium_editeur_autorise(33333, 11111))
            self.assertFalse(premium.premium_editeur_autorise(33333, 22222))
            self.assertEqual(premium.activer_serveur_premium(33333, 22222), "autre_compte")
            self.assertEqual(data["personnes"]["11111"]["serveurs"]["33333"]["actif"], True)
            save.assert_called_once()

    def test_premium_person_expires_after_thirty_days(self):
        data = {"personnes": {"11111": {"date": 1000, "serveurs": {
            "33333": {"actif": True},
        }}}}
        with (
            patch.object(premium, "premium_data", data),
            patch.object(
                premium.time,
                "time",
                return_value=1000 + premium.PREMIUM_PERSONNE_DUREE,
            ),
        ):
            self.assertFalse(premium.est_premium_personne(11111))
            self.assertFalse(premium.premium_actif(33333))

    def test_premium_person_records_normalize_to_requested_fields(self):
        data = {
            "personnes": {
                "11111": {"par": 22222, "date": 1000, "expire_at": 2000},
            }
        }
        with patch.object(premium, "premium_data", data):
            self.assertTrue(premium.normaliser_entrees_premium())
            self.assertEqual(
                data["personnes"]["11111"],
                {"Userid": "11111", "RemoveTime": 2000, "AddedBy": "22222"},
            )
            self.assertFalse(premium.normaliser_entrees_premium())
            with patch.object(premium.time, "time", return_value=1999):
                self.assertTrue(premium.est_premium_personne(11111))
            with patch.object(premium.time, "time", return_value=2000):
                self.assertFalse(premium.est_premium_personne(11111))

class DashboardPersistenceAndImageTests(unittest.TestCase):
    def test_session_survives_reload_without_saving_oauth_token(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch(
                "dashboard.serveur.GLOBAL_DATA_DIR", Path(temporary) / "save" / "global_v2"
            ):
                dashboard = Dashboard(object(), "123456", "secret", "http://localhost", 8080)
                session_id = "session-value"
                key = dashboard._session_key(session_id)
                dashboard.sessions[key] = {
                    "expires_at": time.time() + 60,
                    "csrf": "csrf-value-that-is-long-enough-123456",
                    "user": {"id": "11111", "username": "MonBot"},
                    "guilds": [],
                }
                dashboard._persist_sessions()

                loaded = Dashboard(object(), "123456", "secret", "http://localhost", 8080)
                self.assertIn(key, loaded.sessions)
                serialized = dashboard.session_file.read_text(encoding="utf-8")
                self.assertNotIn("oauth_token", serialized)
                self.assertNotIn("access_token", serialized)
                self.assertNotIn(session_id, serialized)
                self.assertEqual(
                    json.loads(serialized)[key]["csrf"],
                    "csrf-value-that-is-long-enough-123456",
                )

    def test_uploaded_image_is_optimized_to_webp_and_invalid_image_is_rejected(self):
        source = io.BytesIO()
        Image.new("RGB", (240, 120), (180, 190, 200)).save(source, format="PNG")

        optimized = Dashboard._optimiser_image_arrivee(source.getvalue())

        with Image.open(io.BytesIO(optimized)) as result:
            self.assertEqual(result.format, "WEBP")
            self.assertLessEqual(len(optimized), Dashboard.MAX_ARRIVAL_IMAGE_STORAGE)
        with self.assertRaises(web.HTTPBadRequest):
            Dashboard._optimiser_image_arrivee(b"not an image")


class DashboardLocaleTests(unittest.TestCase):
    def test_language_cookie_overrides_browser_and_accept_language_uses_quality(self):
        request = SimpleNamespace(
            cookies={"monbot_language": "de"},
            headers={"Accept-Language": "ru, en-US;q=0.8"},
        )
        self.assertEqual(langue_du_navigateur(request), "en")

        request.cookies = {}
        self.assertEqual(langue_du_navigateur(request), "en")

        request.headers["Accept-Language"] = "ru;q=0.2, en-US;q=0.9, fr;q=0.5"
        self.assertEqual(langue_du_navigateur(request), "en")

    def test_language_catalog_fallbacks_and_native_names_cover_supported_locales(self):
        from core.langue import LANGUE_NOMS, LANGUES, catalogue, t
        from unittest.mock import patch

        self.assertEqual(set(LANGUES), set(LANGUE_NOMS))
        self.assertEqual(set(LANGUES), {"fr", "en"})
        self.assertTrue(catalogue("fr"))
        self.assertTrue(catalogue("en"))
        with patch("core.langue.langue_serveur", return_value="it"):
            self.assertEqual(t(None, "language.title"), catalogue("fr")["language.title"])

    def test_translate_text_uses_the_selected_language_catalog(self):
        from core.langue import _TRADUCTIONS_INVERSES, catalogue, traduire_texte
        from unittest.mock import patch

        _TRADUCTIONS_INVERSES.pop("en", None)
        with patch("core.langue.langue_serveur", return_value="en"):
            self.assertEqual(
                traduire_texte(catalogue("fr")["language.title"], guild_id=1),
                catalogue("en")["language.title"],
            )


class StatusConfigurationTests(unittest.TestCase):
    def test_status_placeholders_count_servers_and_unique_cached_members(self):
        from cogs.statut import formater_statut

        membres = [
            SimpleNamespace(id=10),
            SimpleNamespace(id=20),
            SimpleNamespace(id=10),
        ]
        bot = SimpleNamespace(
            guilds=[object(), object(), object()],
            get_all_members=lambda: iter(membres),
            command_prefix="=",
        )
        config = {
            "support_server": "https://discord.gg/example",
        }
        with patch("cogs.statut.ACTIVITY_CONFIG", config):
            texte = formater_statut(
                bot,
                "{servers_ttlcount}|{members_ttlcount}|{support_server}|{prefix}|{servers}|{members}",
            )
        self.assertEqual(
            texte,
            "3|2|https://discord.gg/example|/help|3|2",
        )

    def test_status_config_migrates_legacy_file_and_rejects_unknown_placeholders(self):
        import json
        import core.configuration_globale as config

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "config"
            directory.mkdir()
            status_path = directory / "status.json"
            legacy_path = directory / "activity_config.json"
            status_path.write_text(
                json.dumps(config._ACTIVITY_DEFAULTS),
                encoding="utf-8",
            )
            legacy_path.write_text(
                json.dumps({
                    "support_guild_id": "444444444444444444",
                    "support_voice_channel_id": "",
                    "rotation_seconds": 60,
                    "statuses": ["{servers} {members}", "{unknown}"],
                }),
                encoding="utf-8",
            )
            with (
                patch.object(config, "ROOT", root),
                patch.object(config, "CONFIG_DIR", directory),
                patch.object(config, "STATUS_CONFIG_FILE", status_path),
                patch.object(config, "LEGACY_ACTIVITY_CONFIG_FILE", legacy_path),
            ):
                loaded = config._load_activity_config()

            self.assertTrue(status_path.is_file())
            self.assertFalse(legacy_path.exists())
            self.assertEqual(loaded["statuses"], ["{servers} {members}"])
            self.assertEqual(
                loaded["support_server"],
                "https://discord.gg/ton-serveur",
            )

    def test_status_config_removes_legacy_file_when_canonical_config_exists(self):
        import core.configuration_globale as config

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "config"
            directory.mkdir()
            status_path = directory / "status.json"
            legacy_path = directory / "activity_config.json"
            status_path.write_text(
                json.dumps({**config._ACTIVITY_DEFAULTS, "statuses": ["custom"]}),
                encoding="utf-8",
            )
            legacy_path.write_text("{}", encoding="utf-8")
            with (
                patch.object(config, "ROOT", root),
                patch.object(config, "CONFIG_DIR", directory),
                patch.object(config, "STATUS_CONFIG_FILE", status_path),
                patch.object(config, "LEGACY_ACTIVITY_CONFIG_FILE", legacy_path),
            ):
                loaded = config._load_activity_config()

            self.assertEqual(loaded["statuses"], ["custom"])
            self.assertFalse(legacy_path.exists())

    def test_only_the_configured_bot_owner_is_authorized(self):
        import core.configuration_globale as config

        with (
            patch.object(
                config,
                "_read_json",
                return_value={"userid": ["222222222222222222", "111111111111111111"]},
            ),
        ):
            self.assertEqual(
                config._load_founder_config(),
                {"userid": [222222222222222222, 111111111111111111]},
            )

    def test_bad_owner_ids_are_ignored(self):
        import core.configuration_globale as config

        with patch.object(config, "_read_json", return_value={"userid": ["abc", "0", "-5", None]}):
            self.assertEqual(config._load_founder_config(), {"userid": []})


class DashboardLocaleRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_localized_page_sets_language_cookie_and_content_language(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.secure_cookie = False
        dashboard.states = {}
        dashboard.sessions = {}
        request = SimpleNamespace(match_info={"lang": "fr"}, cookies={})

        response = await dashboard._localized_index(request)

        self.assertEqual(response.headers["Content-Language"], "fr")
        cookie = response.cookies["monbot_language"]
        self.assertEqual(cookie.value, "fr")
        self.assertEqual(cookie["samesite"], "Lax")

    async def test_premium_root_redirects_to_saved_language(self):
        dashboard = Dashboard.__new__(Dashboard)
        request = SimpleNamespace(
            path="/premium", query_string="", cookies={"monbot_language": "en"}, headers={}
        )

        with self.assertRaises(web.HTTPFound) as result:
            await dashboard._sans_langue(request)

        self.assertEqual(result.exception.headers["Location"], "/en/premium")

    async def test_brand_assets_are_served_from_the_allowlist(self):
        dashboard = Dashboard.__new__(Dashboard)

        response = await dashboard._asset(
            SimpleNamespace(match_info={"name": "favicon.svg"})
        )

        self.assertEqual(response.status, 200)

    async def test_new_brand_assets_are_vector_and_preview_avatar_exists(self):
        dashboard = Dashboard.__new__(Dashboard)
        brand_assets = (
            "brand/logo.svg",
            "brand/favicon.svg",
            "brand/avatar.png",
        )

        for asset_name in brand_assets:
            response = await dashboard._asset(
                SimpleNamespace(match_info={"name": asset_name})
            )
            self.assertEqual(response.status, 200)
            self.assertTrue(ASSET_FILES[asset_name].is_file())

        logo = ASSET_FILES["brand/logo.svg"].read_text(encoding="utf-8")
        self.assertIn("<path", logo)
        self.assertNotIn("<image", logo)
        self.assertEqual(
            ASSET_FILES["brand/avatar.png"].name,
            "logo.png",
        )

    async def test_asset_path_traversal_is_rejected(self):
        dashboard = Dashboard.__new__(Dashboard)

        with self.assertRaises(web.HTTPNotFound):
            await dashboard._asset(
                SimpleNamespace(match_info={"name": "../main.py"})
            )

    async def test_bootstrap_returns_static_and_default_discord_avatars(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.client_id = "123456789012345678"
        dashboard.bot = SimpleNamespace(get_guild=lambda guild_id: None)
        sessions = [
            {
                "user": {"id": "123456789012345678", "username": "Static", "avatar": "abc123"},
                "guilds": [],
                "csrf": "csrf",
            },
            {
                "user": {"id": "123456789012345678", "username": "Animated", "avatar": "a_abc123"},
                "guilds": [],
                "csrf": "csrf",
            },
            {
                "user": {"id": "123456789012345678", "username": "Default", "avatar": None},
                "guilds": [],
                "csrf": "csrf",
            },
        ]

        avatar_urls = []
        for session in sessions:
            dashboard._session = lambda request, session=session: session
            response = await dashboard._bootstrap(SimpleNamespace())
            payload = json.loads(response.text)
            avatar_urls.append(payload["user_avatar_url"])

        self.assertEqual(
            avatar_urls[0],
            "https://cdn.discordapp.com/avatars/123456789012345678/abc123.png?size=96",
        )
        self.assertTrue(avatar_urls[1].endswith("/a_abc123.gif?size=96"))
        default_avatar = (123456789012345678 >> 22) % 6
        self.assertEqual(
            avatar_urls[2],
            f"https://cdn.discordapp.com/embed/avatars/{default_avatar}.png?size=96",
        )

    async def test_unsupported_locale_route_returns_not_found(self):
        dashboard = Dashboard.__new__(Dashboard)
        request = SimpleNamespace(match_info={"lang": "xx"})

        with self.assertRaises(web.HTTPNotFound):
            await dashboard._localized_index(request)


if __name__ == "__main__":
    unittest.main()
