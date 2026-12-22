## By j6hf - test_dashboard_image_previews.py
## Pas de betises avec mon bot

import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from dashboard import Dashboard, _arrival_image_path


class DashboardImagePreviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dashboard = Dashboard.__new__(Dashboard)
        self.guild = SimpleNamespace(
            id=7654321,
            name="Serveur test",
            member_count=12,
        )
        self.session = {"user": {"id": "12345"}}

    def authorization_patches(self):
        return (
            patch.object(Dashboard, "_session", return_value=self.session),
            patch.object(
                Dashboard,
                "_authorized_guild",
                new=AsyncMock(return_value=self.guild),
            ),
        )

    def test_arrival_custom_image_requires_a_real_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "temp_v2" / str(self.guild.id) / "arrivee_depart" / "join.webp"
            with patch("dashboard.images.ROOT", root):
                self.assertIsNone(_arrival_image_path(self.guild.id, "join.webp"))
                image.parent.mkdir(parents=True)
                image.write_bytes(b"image")
                self.assertEqual(_arrival_image_path(self.guild.id, "join.webp"), image)
                self.assertIsNone(_arrival_image_path(self.guild.id, "nested/join.webp"))

    async def test_arrival_preview_uses_the_configured_event_and_color(self):
        request = SimpleNamespace(
            match_info={"event": "depart"},
            query={"color": "violet"},
        )
        auth_patches = self.authorization_patches()
        with (
            auth_patches[0],
            auth_patches[1],
            patch("core.image_bienvenue.disponible", return_value=True),
            patch(
                "core.image_bienvenue.rendu_banniere",
                return_value=io.BytesIO(b"arrival-preview"),
            ) as render,
        ):
            response = await self.dashboard._arrival_preview_image(request)

        self.assertEqual(response.body, b"arrival-preview")
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(render.call_args.kwargs["moment"], "depart")
        self.assertEqual(render.call_args.kwargs["couleur"], (150, 60, 255))

    async def test_arrival_preview_rejects_unknown_colors(self):
        request = SimpleNamespace(
            match_info={"event": "arrivee"},
            query={"color": "invalid"},
        )
        auth_patches = self.authorization_patches()
        with (
            auth_patches[0],
            auth_patches[1],
            patch("core.image_bienvenue.disponible", return_value=True),
            patch("core.image_bienvenue.rendu_banniere") as render,
            self.assertRaises(web.HTTPBadRequest),
        ):
            await self.dashboard._arrival_preview_image(request)

        render.assert_not_called()

    async def test_ticket_preview_uses_the_generated_banner_parameters(self):
        request = SimpleNamespace(query={"title": "Support VIP"})
        auth_patches = self.authorization_patches()
        with (
            auth_patches[0],
            auth_patches[1],
            patch(
                "core.image_bienvenue.rendu_banniere_ticket",
                return_value=io.BytesIO(b"ticket-preview"),
            ) as render,
        ):
            response = await self.dashboard._ticket_preview_image(request)

        self.assertEqual(response.body, b"ticket-preview")
        self.assertEqual(response.content_type, "image/png")
        self.assertEqual(render.call_args.kwargs["titre"], "Support VIP")
        self.assertEqual(render.call_args.kwargs["couleur"], "gris")

    async def test_ticket_preview_defaults_to_the_server_name(self):
        request = SimpleNamespace(query={"title": ""})
        auth_patches = self.authorization_patches()
        with (
            auth_patches[0],
            auth_patches[1],
            patch(
                "core.image_bienvenue.rendu_banniere_ticket",
                return_value=io.BytesIO(b"ticket-preview"),
            ) as render,
        ):
            await self.dashboard._ticket_preview_image(request)

        self.assertEqual(render.call_args.kwargs["titre"], "Support de Serveur test")


if __name__ == "__main__":
    unittest.main()
