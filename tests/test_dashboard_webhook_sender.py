## By j6hf - test_dashboard_webhook_sender.py
## Pas de betises avec mon bot

import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from dashboard import Dashboard
from aiohttp import web


class MultipartPart:
    def __init__(self, name, value, filename=None):
        self.name = name
        self.filename = filename
        self.value = value

    async def read_chunk(self, size):
        value, self.value = self.value[:size], self.value[size:]
        return value


class MultipartReader:
    def __init__(self, parts):
        self.parts = parts

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.parts:
            raise StopAsyncIteration
        return self.parts.pop(0)


class DashboardWebhookSenderTests(unittest.IsolatedAsyncioTestCase):
    async def _send(self, *, webhook_guild_id=7654321):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.public_url = "https://panel.example"
        dashboard.bot = SimpleNamespace()
        session = {"csrf": "csrf", "user": {"id": "123"}}
        payload = {
            "destination": "url",
            "channel_id": "",
            "webhook_url": "https://discord.com/api/webhooks/123456/token",
            "content": "Hello",
            "embed": {"title": "", "description": "", "color": "#6C5CE7", "footer": ""},
        }
        request = SimpleNamespace(
            content_length=None,
            headers={"X-CSRF-Token": "csrf"},
            match_info={"guild_id": "7654321"},
            multipart=AsyncMock(
                return_value=MultipartReader([
                    MultipartPart("payload", json.dumps(payload).encode()),
                ])
            ),
        )
        guild = SimpleNamespace(id=7654321)
        webhook = SimpleNamespace(
            fetch=AsyncMock(return_value=SimpleNamespace(guild_id=webhook_guild_id)),
            send=AsyncMock(),
        )
        with (
            patch.object(dashboard, "_session", return_value=session),
            patch.object(dashboard, "_authorized_guild", new=AsyncMock(return_value=guild)),
            patch("dashboard.publication.discord.Webhook.from_url", return_value=webhook),
        ):
            result = await dashboard._send_webhook_message(request)
        return result, webhook

    async def test_url_webhook_sends_without_embed_or_file(self):
        result, webhook = await self._send()

        self.assertEqual(result.status, 200)
        self.assertEqual(json.loads(result.text), {"ok": True, "csrf": "csrf"})
        webhook.send.assert_awaited_once()
        kwargs = webhook.send.await_args.kwargs
        self.assertEqual(kwargs["content"], "Hello")
        self.assertNotIn("embed", kwargs)
        self.assertNotIn("file", kwargs)

    async def test_url_webhook_must_belong_to_selected_server(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.public_url = "https://panel.example"
        dashboard.bot = SimpleNamespace()
        session = {"csrf": "csrf", "user": {"id": "123"}}
        payload = {
            "destination": "url",
            "channel_id": "",
            "webhook_url": "https://discord.com/api/webhooks/123456/token",
            "content": "Hello",
            "embed": {"title": "", "description": "", "color": "#6C5CE7", "footer": ""},
        }
        request = SimpleNamespace(
            content_length=None,
            headers={"X-CSRF-Token": "csrf"},
            match_info={"guild_id": "7654321"},
            multipart=AsyncMock(
                return_value=MultipartReader([
                    MultipartPart("payload", json.dumps(payload).encode()),
                ])
            ),
        )
        guild = SimpleNamespace(id=7654321)
        webhook = SimpleNamespace(
            fetch=AsyncMock(return_value=SimpleNamespace(guild_id=1111111)),
            send=AsyncMock(),
        )
        with (
            patch.object(dashboard, "_session", return_value=session),
            patch.object(dashboard, "_authorized_guild", new=AsyncMock(return_value=guild)),
            patch("dashboard.publication.discord.Webhook.from_url", return_value=webhook),
        ):
            with self.assertRaises(web.HTTPForbidden):
                await dashboard._send_webhook_message(request)
        webhook.send.assert_not_awaited()

    async def test_channel_mode_creates_and_sends_through_managed_webhook(self):
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.public_url = "https://panel.example"
        dashboard.bot = SimpleNamespace(user=SimpleNamespace(id=999))
        session = {"csrf": "csrf", "user": {"id": "123"}}
        payload = {
            "destination": "channel",
            "channel_id": "234",
            "webhook_url": "",
            "content": "Hello",
            "embed": {"title": "", "description": "", "color": "#6C5CE7", "footer": ""},
        }
        request = SimpleNamespace(
            content_length=None,
            headers={"X-CSRF-Token": "csrf"},
            match_info={"guild_id": "7654321"},
            multipart=AsyncMock(
                return_value=MultipartReader([
                    MultipartPart("payload", json.dumps(payload).encode()),
                ])
            ),
        )
        webhook = SimpleNamespace(send=AsyncMock())
        channel = SimpleNamespace(
            permissions_for=lambda member: SimpleNamespace(manage_webhooks=True),
            webhooks=AsyncMock(return_value=[]),
            create_webhook=AsyncMock(return_value=webhook),
        )
        guild = SimpleNamespace(
            id=7654321,
            me=object(),
            get_channel=lambda channel_id: channel if channel_id == 234 else None,
        )
        with (
            patch.object(dashboard, "_session", return_value=session),
            patch.object(dashboard, "_authorized_guild", new=AsyncMock(return_value=guild)),
            patch.object(Dashboard, "_channel_id", return_value=234),
        ):
            result = await dashboard._send_webhook_message(request)

        self.assertEqual(result.status, 200)
        channel.create_webhook.assert_awaited_once()
        webhook.send.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
