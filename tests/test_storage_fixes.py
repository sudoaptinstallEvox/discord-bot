## By j6hf - test_storage_fixes.py
## Pas de betises avec mon bot

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import premium_store, server_store, user_store


class UserStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.users_dir = Path(self.temporary.name).resolve() / "users"
        self.users_dir.mkdir()
        patcher = patch.object(user_store, "USERS_DIR", self.users_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        user_store._INITIALISES.clear()
        self.addCleanup(user_store._INITIALISES.clear)

    def test_schema_initialized_once_per_database(self):
        with patch.object(user_store, "_init_schema", wraps=user_store._init_schema) as init:
            user_store.get_settings(42)
            user_store.set_setting(42, "theme", "dark")
            user_store.get_settings(42)
            user_store.get_autres(42)
            self.assertEqual(init.call_count, 1)

    def test_connect_sets_wal_and_synchronous_normal(self):
        statements = []
        real_connect = sqlite3.connect

        def traced_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            conn.set_trace_callback(statements.append)
            return conn

        with patch.object(user_store.sqlite3, "connect", side_effect=traced_connect):
            user_store.set_setting(7, "langue", "fr")

        self.assertIn("PRAGMA journal_mode = WAL", statements)
        self.assertIn("PRAGMA synchronous = NORMAL", statements)

    def test_delete_user_removes_database_and_wal_files(self):
        user_store.set_setting(99, "theme", "dark")
        path = self.users_dir / "99.db"
        self.assertTrue(path.exists())
        wal = path.with_name("99.db-wal")
        shm = path.with_name("99.db-shm")
        journal = path.with_name("99.db-journal")
        for extra in (wal, shm, journal):
            extra.write_bytes(b"x")

        user_store.delete_user(99)

        self.assertFalse(path.exists())
        self.assertFalse(wal.exists())
        self.assertFalse(shm.exists())
        self.assertFalse(journal.exists())
        self.assertNotIn(str(path), user_store._INITIALISES)

    def test_delete_user_then_recreate_initializes_schema(self):
        user_store.set_setting(55, "theme", "light")
        user_store.delete_user(55)
        user_store.set_setting(55, "theme", "dark")
        self.assertEqual(user_store.get_settings(55), {"theme": "dark"})


class ServerStoreFixTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.db_path = self.root / "server_store.sqlite3"
        patcher = patch.object(server_store, "DB_PATH", self.db_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_save_dataset_with_guilds_persists_global_keys(self):
        self.assertTrue(server_store.save_dataset(
            "config.json",
            {"_meta": {"version": 3}, "111": {"a": 1}},
            guilds={"111"},
        ))
        loaded = server_store.load_dataset("config.json")
        self.assertEqual(loaded["_meta"], {"version": 3})
        self.assertEqual(loaded["111"], {"a": 1})

    def test_save_dataset_with_guilds_keeps_other_guilds(self):
        server_store.save_dataset("config.json", {"111": {"a": 1}, "222": {"b": 2}})
        server_store.save_dataset(
            "config.json",
            {"_meta": {"version": 1}, "111": {"a": 9}, "222": {"b": 2}},
            guilds={"111"},
        )
        self.assertEqual(server_store.load_guild_dataset("config.json", "111"), {"a": 9})
        self.assertEqual(server_store.load_guild_dataset("config.json", "222"), {"b": 2})
        self.assertEqual(server_store.load_dataset("config.json")["_meta"], {"version": 1})

    def test_migrate_from_json_skips_invalid_guild_ids(self):
        db_root = self.root / "save" / "databases_v2"
        for name in ("123", "abc", "0", "-5"):
            folder = db_root / name / "state"
            folder.mkdir(parents=True)
            (folder / "config.json").write_text('{"ok": true}', encoding="utf-8")

        count = server_store.migrate_from_json(self.root)

        self.assertEqual(count, 1)
        self.assertEqual(server_store.load_guild_dataset("config.json", "123"), {"ok": True})
        self.assertIsNone(server_store.load_guild_dataset("config.json", "abc"))
        self.assertIsNone(server_store.load_guild_dataset("config.json", "0"))
        self.assertIsNone(server_store.load_guild_dataset("config.json", "-5"))
        self.assertEqual(server_store.list_guilds(), ["123"])

    def test_migrate_from_json_is_idempotent(self):
        folder = self.root / "save" / "databases_v2" / "555" / "config"
        folder.mkdir(parents=True)
        (folder / "reglement.json").write_text('{"titre": "Regles"}', encoding="utf-8")

        server_store.migrate_from_json(self.root)
        server_store.migrate_from_json(self.root)

        self.assertEqual(server_store.list_guilds(), ["555"])
        self.assertEqual(
            server_store.load_guild_dataset("reglement.json", "555"),
            {"titre": "Regles"},
        )

    def test_delete_guild_removes_inactive_marker(self):
        server_store.save_dataset("config.json", {"111": {"a": 1}})
        server_store.mark_inactive(111)
        self.assertTrue(server_store.is_inactive(111))

        server_store.delete_guild(111)

        self.assertFalse(server_store.is_inactive(111))
        self.assertIsNone(server_store.load_guild_dataset("config.json", "111"))
        self.assertEqual(server_store.list_guilds(), [])

    def test_checkpoint_succeeds(self):
        server_store.save_dataset("config.json", {"111": {"a": 1}})
        server_store.checkpoint()
        self.assertEqual(server_store.load_guild_dataset("config.json", "111"), {"a": 1})

    def test_save_datasets_writes_all_files_in_one_call(self):
        ok = server_store.save_datasets(
            {
                "config.json": {"111": {"a": 1}},
                "reglement.json": {"111": {"titre": "Regles"}},
            },
            guilds={"111"},
        )
        self.assertTrue(ok)
        self.assertEqual(server_store.load_guild_dataset("config.json", "111"), {"a": 1})
        self.assertEqual(
            server_store.load_guild_dataset("reglement.json", "111"),
            {"titre": "Regles"},
        )

    def test_save_datasets_keeps_global_keys_untouched_when_absent(self):
        server_store.save_dataset("config.json", {"_meta": {"v": 1}, "111": {"a": 1}})
        server_store.save_datasets(
            {"config.json": {"111": {"a": 2}}},
            guilds={"111"},
        )
        loaded = server_store.load_dataset("config.json")
        self.assertEqual(loaded["_meta"], {"v": 1})
        self.assertEqual(loaded["111"], {"a": 2})


class PremiumStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.db_path = self.root / "save" / "premium.sqlite3"
        patcher = patch.object(premium_store, "DB_PATH", self.db_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        premium_store._INITIALISED.clear()
        self.addCleanup(premium_store._INITIALISED.clear)

    def test_premium_is_stored_in_global_database_outside_user_databases(self):
        data = {
            "personnes": {
                "11111": {
                    "Userid": "11111",
                    "RemoveTime": 4102444800,
                    "AddedBy": "99999",
                    "serveurs": {"33333": {"actif": True, "date": 10}},
                }
            },
            "activite": {"33333": {"2026-01-01": {"actifs": ["11111"]}}},
        }

        self.assertTrue(premium_store.save_all(data))
        loaded = premium_store.load_all()

        self.assertEqual(loaded["personnes"]["11111"]["RemoveTime"], 4102444800)
        self.assertEqual(loaded["personnes"]["11111"]["AddedBy"], "99999")
        self.assertEqual(
            loaded["personnes"]["11111"]["serveurs"]["33333"]["actif"],
            True,
        )
        self.assertEqual(
            loaded["activite"]["33333"]["2026-01-01"]["actifs"],
            ["11111"],
        )
        self.assertTrue(self.db_path.is_file())
        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            conn.close()
        self.assertIn("premium_users", tables)

    def test_user_database_has_no_premium_table(self):
        users_dir = self.root / "users"
        users_dir.mkdir()
        with patch.object(user_store, "USERS_DIR", users_dir):
            user_store._INITIALISES.clear()
            user_store.set_setting(77, "theme", "dark")
        conn = sqlite3.connect(users_dir / "77.db")
        try:
            tables = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            conn.close()
        self.assertNotIn("premium", tables)

    def test_legacy_user_premium_is_migrated_to_global_database(self):
        root = self.root
        users_dir = root / "save" / "users"
        users_dir.mkdir(parents=True)
        legacy = root / "save" / "premium.sqlite3"
        conn = sqlite3.connect(users_dir / "44444.db")
        try:
            conn.execute(
                "CREATE TABLE premium (status INTEGER, expires_at REAL, "
                "added_by INTEGER, added_at REAL, data TEXT)"
            )
            conn.execute(
                "INSERT INTO premium VALUES (1, 4102444800, 55555, 1000, '{}')"
            )
            conn.commit()
        finally:
            conn.close()
        with (
            patch.object(premium_store, "ROOT", root),
            patch.object(premium_store, "DB_PATH", legacy),
            patch.object(premium_store, "DEFAULT_DB_PATH", legacy),
        ):
            premium_store._INITIALISED.clear()
            loaded = premium_store.load_all()
        self.assertIn("44444", loaded["personnes"])
        self.assertEqual(loaded["personnes"]["44444"]["RemoveTime"], 4102444800)
        conn = sqlite3.connect(users_dir / "44444.db")
        try:
            tables = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            conn.close()
        self.assertNotIn("premium", tables)


class DashboardPersistenceTests(unittest.IsolatedAsyncioTestCase):
    def test_dashboard_sauvegarder_json_uses_write_dataset(self):
        import dashboard

        data = {"7654321": {"titre": "Regles"}}
        with patch("core.fichiers_serveur.write_dataset") as write:
            dashboard.persistance.sauvegarder_json("reglement.json", data)

        write.assert_called_once_with("reglement.json", data)

    async def test_html_page_adds_csp_nonce_to_inline_script(self):
        import dashboard

        page = dashboard.Dashboard.__new__(dashboard.Dashboard)
        response = page._html_page({"csp_nonce": "abc123"}, "index.html")
        body = response.text
        self.assertIn('<script nonce="abc123">', body)
        self.assertNotIn("<script>try{", body)
        self.assertIn('<script src="/assets/js/theme.js"></script>', body)
        self.assertNotIn('nonce="abc123" src=', body)
        self.assertIn('<link rel="stylesheet" href="/assets/css/style.css">', body)

    async def test_csp_header_is_only_sent_on_html_and_allows_self_assets(self):
        from aiohttp import web

        import dashboard

        page = dashboard.Dashboard.__new__(dashboard.Dashboard)
        page.states = {}
        page.sessions = {}
        page.secure_cookie = False

        async def html_handler(request):
            return web.Response(text="<html></html>", content_type="text/html")

        async def css_handler(request):
            return web.Response(text="body{}", content_type="text/css")

        class Request(dict):
            path = "/fr/home"
            method = "GET"
            cookies = {}

        html_response = await page._headers(Request(), html_handler)
        css_response = await page._headers(Request(), css_handler)

        policy = html_response.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self' 'nonce-", policy)
        self.assertIn("style-src 'self' https://fonts.googleapis.com", policy)
        self.assertIn("font-src 'self' https://fonts.gstatic.com", policy)
        self.assertNotIn("Content-Security-Policy", css_response.headers)


if __name__ == "__main__":
    unittest.main()
