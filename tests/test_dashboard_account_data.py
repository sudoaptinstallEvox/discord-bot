## By j6hf - test_dashboard_account_data.py
## Pas de betises avec mon bot

import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web

from cogs import confidentialite
from dashboard import Dashboard, SESSION_TTL


class Request(dict):
    cookies = {"monbot_session": "test-session"}
    headers = {"X-CSRF-Token": "test-csrf"}


class DashboardAccountDataTests(unittest.IsolatedAsyncioTestCase):
    administrator = True

    def setUp(self):
        self.guild = SimpleNamespace(
            id=123,
            fetch_member=self._fetch_member,
        )
        self.dashboard = Dashboard.__new__(Dashboard)
        session_id = Dashboard._session_key("test-session")
        self.dashboard.sessions = {
            session_id: {
                "csrf": "test-csrf",
                "expires_at": time.time() + SESSION_TTL,
                "user": {"id": "456"},
                "guilds": [
                    {"id": "123", "permissions": str(1 << 5)},
                    {"id": "789", "permissions": "0"},
                ],
            }
        }
        self.dashboard.states = {}
        self.dashboard.public_url = "https://example.test"
        self.dashboard.bot = SimpleNamespace(
            get_guild=lambda guild_id: self.guild if guild_id == 123 else None,
        )

    async def _fetch_member(self, user_id):
        self.assertEqual(user_id, 456)
        return SimpleNamespace(
            id=user_id,
            guild_permissions=SimpleNamespace(
                manage_guild=True,
                administrator=self.administrator,
            )
        )

    async def test_deletes_only_authorized_server_data(self):
        with (
            patch.object(confidentialite, "purger_serveur") as purge,
            patch.object(self.dashboard, "_remove_captcha_fingerprints"),
        ):
            response = await self.dashboard._delete_account_data(Request())

        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.text), {"ok": True, "servers": 1})
        purge.assert_called_once_with(123)

    async def test_manage_guild_without_administrator_deletes_nothing(self):
        self.administrator = False
        with patch.object(confidentialite, "purger_serveur") as purge:
            response = await self.dashboard._delete_account_data(Request())

        self.assertEqual(json.loads(response.text), {"ok": True, "servers": 0})
        purge.assert_not_called()

    async def test_rejects_invalid_csrf_without_deleting_data(self):
        request = Request()
        request.headers = {"X-CSRF-Token": "invalid"}
        with patch.object(confidentialite, "purger_serveur") as purge:
            with self.assertRaises(web.HTTPForbidden):
                await self.dashboard._delete_account_data(request)

        purge.assert_not_called()


if __name__ == "__main__":
    unittest.main()
