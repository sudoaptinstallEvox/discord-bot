## By j6hf - test_captcha_join.py
## Pas de betises avec mon bot

import unittest
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import discord

from cogs.verification import CaptchaEntryView, creer_salon_captcha
from dashboard import Dashboard


class CaptchaJoinTests(unittest.IsolatedAsyncioTestCase):
    def test_captcha_image_keeps_each_character_visible(self):
        import cogs.verification as verification

        if not verification.PIL_DISPONIBLE:
            self.skipTest("Pillow is unavailable")
        from PIL import Image

        image = Image.open(verification.generer_image_captcha("ABC234")).convert("RGB")
        for index in range(6):
            cell = image.crop((20 + index * 44, 10, 64 + index * 44, 100))
            pixels = (
                cell.getpixel((x, y))
                for y in range(cell.height)
                for x in range(cell.width)
            )
            visible_ink = sum(
                1 for red, green, blue in pixels
                if red < 60 and green < 70 and blue < 130
            )
            self.assertGreater(visible_ink, 0)

    async def test_web_captcha_challenge_and_successful_role_grant(self):
        guild_id, user_id = 456, 123
        token = "6b150818-e98c-43ed-bb91-e3d39b77c3a4"
        conf = {
            "captcha_salon_actif": True,
            "captcha_liens": {
                str(user_id): {
                    "token": token,
                    "channel_id": 789,
                    "expires_at": 2000000000,
                },
            },
            "roles_ajout": [987],
            "roles_non_verifies": [],
            "captcha_anti_double_compte": False,
        }
        member = SimpleNamespace(id=user_id)
        guild = SimpleNamespace(
            id=guild_id,
            get_member=lambda requested_id: member if requested_id == user_id else None,
            get_channel=lambda channel_id: None,
        )
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.bot = SimpleNamespace(
            get_guild=lambda requested_id: guild if requested_id == guild_id else None,
        )
        dashboard.captcha_challenges = {}
        dashboard.captcha_refreshes = {}
        dashboard.captcha_lockouts = {}

        class ChallengeRequest:
            query = {"t": str(guild_id), "u": str(user_id), "k": token}

        class CompleteRequest:
            async def json(self):
                return {
                    "t": str(guild_id),
                    "u": str(user_id),
                    "k": token,
                    "answer": "abc234",
                    "consent": True,
                }

        import cogs.verification as verification

        with (
            patch.object(verification, "get_verif_conf", return_value=conf),
            patch.object(verification, "est_verifie", return_value=False),
            patch.object(verification, "generer_code", return_value="ABC234"),
            patch.object(verification, "generer_image_captcha", return_value=io.BytesIO(b"png")),
            patch.object(verification, "appliquer_roles_verifies", new=AsyncMock(return_value=True)) as apply_roles,
            patch.object(verification, "sauvegarder_verif") as save,
        ):
            challenge_response = await dashboard._captcha_challenge(ChallengeRequest())
            self.assertEqual(challenge_response.status, 200)
            self.assertTrue(dashboard.captcha_challenges[(guild_id, user_id)])

            complete_response = await dashboard._captcha_complete(CompleteRequest())

        self.assertEqual(complete_response.status, 200)
        self.assertEqual(json.loads(complete_response.text), {"ok": True})
        apply_roles.assert_awaited_once_with(guild, member, conf)
        save.assert_called_once()
        self.assertNotIn(str(user_id), conf["captcha_liens"])
        self.assertNotIn((guild_id, user_id), dashboard.captcha_challenges)
        self.assertNotIn((guild_id, user_id), dashboard.captcha_refreshes)

    async def test_web_captcha_allows_two_regenerations_then_enforces_cooldown(self):
        guild_id, user_id = 456, 123
        token = "6b150818-e98c-43ed-bb91-e3d39b77c3a4"
        conf = {
            "captcha_salon_actif": True,
            "captcha_liens": {
                str(user_id): {
                    "token": token,
                    "channel_id": 789,
                    "expires_at": 2000000000,
                },
            },
            "captcha_anti_double_compte": False,
        }
        member = SimpleNamespace(id=user_id)
        guild = SimpleNamespace(
            id=guild_id,
            get_member=lambda requested_id: member if requested_id == user_id else None,
            get_channel=lambda channel_id: None,
        )
        dashboard = Dashboard.__new__(Dashboard)
        dashboard.bot = SimpleNamespace(
            get_guild=lambda requested_id: guild if requested_id == guild_id else None,
        )
        dashboard.captcha_challenges = {}
        dashboard.captcha_refreshes = {}
        dashboard.captcha_lockouts = {}

        class ChallengeRequest:
            def __init__(self, refresh=False):
                self.query = {"t": str(guild_id), "u": str(user_id), "k": token}
                if refresh:
                    self.query["refresh"] = "1"

        import cogs.verification as verification

        with (
            patch.object(verification, "get_verif_conf", return_value=conf),
            patch.object(verification, "est_verifie", return_value=False),
            patch.object(verification, "generer_code", side_effect=["ABC234", "DEF567", "GHI789"]) as generate_code,
            patch.object(verification, "generer_image_captcha", return_value=io.BytesIO(b"png")),
            patch("dashboard.captcha.time.time", return_value=1000),
        ):
            initial = await dashboard._captcha_challenge(ChallengeRequest())
            self.assertEqual(json.loads(initial.text)["refreshes_remaining"], 2)
            self.assertEqual(initial.headers["Cache-Control"], "no-store")

            reloaded = await dashboard._captcha_challenge(ChallengeRequest())
            self.assertEqual(json.loads(reloaded.text)["refreshes_remaining"], 2)
            self.assertEqual(generate_code.call_count, 1)

            first_refresh = await dashboard._captcha_challenge(ChallengeRequest(refresh=True))
            self.assertEqual(json.loads(first_refresh.text)["refreshes_remaining"], 1)
            second_refresh = await dashboard._captcha_challenge(ChallengeRequest(refresh=True))
            second_payload = json.loads(second_refresh.text)
            self.assertEqual(second_payload["refreshes_remaining"], 0)
            self.assertEqual(second_payload["retry_after"], 1800)

            blocked_refresh = await dashboard._captcha_challenge(ChallengeRequest(refresh=True))
            self.assertEqual(blocked_refresh.status, 429)
            self.assertEqual(json.loads(blocked_refresh.text)["retry_after"], 1800)
            self.assertEqual(blocked_refresh.headers["Retry-After"], "1800")
            self.assertEqual(generate_code.call_count, 3)

        with (
            patch.object(verification, "get_verif_conf", return_value=conf),
            patch.object(verification, "est_verifie", return_value=False),
            patch("dashboard.captcha.time.time", return_value=1301),
        ):
            blocked_reload = await dashboard._captcha_challenge(ChallengeRequest())

        self.assertEqual(blocked_reload.status, 429)
        self.assertEqual(json.loads(blocked_reload.text)["retry_after"], 1499)
        self.assertEqual(generate_code.call_count, 3)

    async def test_private_channel_and_green_verification_button_are_created(self):
        class FakeCategory:
            id = 456

        class FakeDiscordObject:
            pass

        category = FakeCategory()
        default_role = FakeDiscordObject()
        bot_member = FakeDiscordObject()
        member = FakeDiscordObject()
        member.id = 123
        member.name = "Nouveau membre"
        guild = FakeDiscordObject()
        guild.default_role = default_role
        guild.me = bot_member
        guild.get_channel = lambda channel_id: category if channel_id == category.id else None
        channel = FakeDiscordObject()
        channel.id = 789
        channel.send = AsyncMock()
        guild.create_text_channel = AsyncMock(return_value=channel)
        member.guild = guild

        dashboard = SimpleNamespace(public_url="https://example.test")
        bot = SimpleNamespace(_dashboard=dashboard)
        config = {
            "captcha_categorie_id": category.id,
            "captcha_liens": {},
        }

        with (
            patch("cogs.verification.discord.CategoryChannel", FakeCategory),
            patch("cogs.verification.sauvegarder_verif") as save,
        ):
            await creer_salon_captcha(bot, member, config)

        guild.create_text_channel.assert_awaited_once()
        kwargs = guild.create_text_channel.await_args.kwargs
        self.assertEqual(kwargs["name"], "captcha-123")
        self.assertEqual(kwargs["topic"], "Salons captcha de Nouveau membre")
        self.assertIs(kwargs["category"], category)
        self.assertFalse(kwargs["overwrites"][default_role].view_channel)
        self.assertTrue(kwargs["overwrites"][member].view_channel)

        channel.send.assert_awaited_once()
        embed = channel.send.await_args.kwargs["embed"]
        self.assertEqual(embed.author.name, "[/] Captcha - 123 [/]")
        self.assertEqual(
            embed.description,
            "Cliquez sur le bouton ci-dessous pour accéder au serveur.",
        )
        view = channel.send.await_args.kwargs["view"]
        button = next(item for item in view.children if isinstance(item, discord.ui.Button))
        self.assertEqual(button.label, "Se vérifier")
        self.assertEqual(button.style, discord.ButtonStyle.success)
        self.assertIsInstance(view, CaptchaEntryView)
        self.assertEqual(config["captcha_liens"]["123"]["channel_id"], channel.id)
        self.assertEqual(len(config["captcha_liens"]["123"]["token"]), 36)
        save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
