## By j6hf - test_dashboard_securite.py
## Pas de betises avec mon bot

import hashlib
import re
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import discord
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from cogs.suggestions import _url_image_discord
from core.erreurs import MESSAGE_GENERIQUE, message_erreur
from dashboard import ASSET_FILES, Dashboard
from dashboard.constantes import MAX_SESSIONS_PAR_COMPTE, RATE_LIMITS
from dashboard.droits import verifier_roles_delegues, verifier_salon_acteur

SESSION = "session-de-test"
CSRF = "c" * 43
GUILD = "100000000000000001"


class Role:
    def __init__(self, position, **permissions):
        self.position = position
        self.permissions = discord.Permissions(**permissions)

    def __ge__(self, other):
        return self.position >= other.position


class DroitsTests(unittest.TestCase):
    def setUp(self):
        self.roles = {1: Role(1), 2: Role(9), 3: Role(2, manage_roles=True)}
        self.guild = SimpleNamespace(owner_id=99, get_role=self.roles.get)
        self.gestionnaire = SimpleNamespace(
            id=5, top_role=Role(5), guild_permissions=discord.Permissions(manage_guild=True)
        )

    def verifier(self, role_id, ancien=(), membre=None):
        verifier_roles_delegues(
            self.guild, membre or self.gestionnaire, "autoroles",
            {"role_ids": list(ancien)}, {"role_ids": [role_id]},
        )

    def test_role_inferieur_accepte(self):
        self.verifier("1")

    def test_role_superieur_refuse(self):
        with self.assertRaises(web.HTTPForbidden):
            self.verifier("2")

    def test_role_sensible_refuse(self):
        with self.assertRaises(web.HTTPForbidden):
            self.verifier("3")

    def test_role_deja_configure_conserve(self):
        self.verifier("2", ancien=["2"])

    def test_administrateur_autorise(self):
        admin = SimpleNamespace(
            id=6, top_role=Role(5), guild_permissions=discord.Permissions(administrator=True)
        )
        self.verifier("3", membre=admin)

    def test_publication_refusee_sans_droit_d_ecriture(self):
        salon = SimpleNamespace(permissions_for=lambda _membre: discord.Permissions(view_channel=True))
        with self.assertRaises(web.HTTPForbidden):
            verifier_salon_acteur({"monbot_member": self.gestionnaire}, salon)


class ErreursTests(unittest.TestCase):
    def test_erreur_technique_masquee(self):
        with self.assertLogs("monbot.erreurs", level="ERROR"):
            self.assertEqual(message_erreur(OSError(2, "secret", "C:/prive")), MESSAGE_GENERIQUE)

    def test_message_volontaire_conserve(self):
        self.assertEqual(message_erreur(RuntimeError("Salon invalide.")), "Salon invalide.")

    def test_telechargement_limite_a_discord(self):
        self.assertTrue(_url_image_discord("https://cdn.discordapp.com/attachments/1/2/a.png?ex=1"))
        for url in (
            "http://cdn.discordapp.com/a.png",
            "https://127.0.0.1/a.png",
            "https://cdn.discordapp.com.evil.test/a.png",
            "https://cdn.discordapp.com@evil.test/a.png",
            "https://cdn.discordapp.com:8443/a.png",
        ):
            self.assertFalse(_url_image_discord(url), url)


class ServeurTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        with patch("dashboard.serveur.GLOBAL_DATA_DIR", Path(dossier.name)):
            self.dashboard = Dashboard(
                SimpleNamespace(get_guild=lambda _id: None), "123456789012345678", "x" * 32,
                "http://127.0.0.1:8080", 8080,
            )
        self.dashboard.sessions = {hashlib.sha256(SESSION.encode()).hexdigest(): self.session()}
        self.client = TestClient(TestServer(self.dashboard._application()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.cookies = {"Cookie": f"monbot_session={SESSION}"}

    @staticmethod
    def session(created_at=None):
        return {
            "user": {"id": "5", "username": "test", "avatar": None},
            "guilds": [{"id": GUILD, "name": "Test", "icon": None, "permissions": "32"}],
            "csrf": CSRF,
            "created_at": created_at or time.time(),
            "expires_at": time.time() + 86400 * 20,
        }

    async def patcher(self, **headers):
        return await self.client.patch(
            f"/api/guilds/{GUILD}/settings/levels", json={"config": {}},
            headers={**self.cookies, **headers},
        )

    async def test_adresses_sans_langue_redirigees(self):
        attendues = {
            "/": "/", "/home": "/", "/dash": "/dash", "/dashboard": "/dash", "/premium": "/premium",
            "/settings": "/settings", "/login": "/login", "/legal": "/legal/notice",
            "/legal/cookies": "/legal/cookies", "/verify?t=1&u=2": "/verify?t=1&u=2",
        }
        for langue in ("fr", "en"):
            for adresse, suite in attendues.items():
                with self.subTest(langue=langue, adresse=adresse):
                    reponse = await self.client.get(
                        adresse, headers={"Accept-Language": langue}, allow_redirects=False
                    )
                    self.assertEqual(reponse.status, 302)
                    self.assertEqual(reponse.headers["Location"], f"/{langue}{suite}")

    async def test_pages_servies_dans_les_deux_langues(self):
        pages = ("/", "/dash", "/premium", "/settings", "/legal/notice", "/legal/privacy",
                 "/legal/terms", "/legal/cookies", f"/verify?t=1{'0' * 17}&u=2{'0' * 17}"
                 "&k=00000000-0000-4000-8000-000000000000")
        for langue in ("fr", "en"):
            for page in pages:
                with self.subTest(langue=langue, page=page):
                    reponse = await self.client.get(f"/{langue}{page}", allow_redirects=False)
                    self.assertEqual(reponse.status, 200)
                    self.assertEqual(reponse.headers["Content-Language"], langue)
                    self.assertIn(f'<html lang="{langue}"', await reponse.text())
            reponse = await self.client.get(f"/{langue}", allow_redirects=False)
            self.assertEqual(reponse.headers["Location"], f"/{langue}/")

    async def test_page_captcha_sans_referent(self):
        for langue in ("fr", "en"):
            reponse = await self.client.get(f"/{langue}/verify?t=1")
            self.assertEqual(reponse.status, 400)
            self.assertEqual(reponse.headers["Referrer-Policy"], "no-referrer")
            self.assertEqual(reponse.headers["X-Robots-Tag"], "noindex, nofollow")

    async def test_api_fermee_sans_session(self):
        for chemin in (f"/api/guilds/{GUILD}", "/api/inconnu", "/api/backup/v1/user"):
            reponse = await self.client.get(chemin)
            self.assertEqual(reponse.status, 401, chemin)
            self.assertEqual(reponse.content_type, "application/json")

    async def test_route_api_inconnue_en_json(self):
        reponse = await self.client.get("/api/inconnu", headers=self.cookies)
        self.assertEqual(reponse.status, 404)
        self.assertEqual(reponse.content_type, "application/json")

    async def test_csrf(self):
        self.assertEqual((await self.patcher()).status, 403)
        self.assertEqual((await self.patcher(**{"X-CSRF-Token": "é" * 43})).status, 403)
        self.assertEqual((await self.patcher(**{
            "X-CSRF-Token": CSRF, "Origin": "https://evil.test",
        })).status, 403)
        self.assertEqual((await self.patcher(**{
            "X-CSRF-Token": CSRF, "Sec-Fetch-Site": "cross-site",
        })).status, 403)
        self.assertEqual((await self.patcher(**{"X-CSRF-Token": CSRF})).status, 404)

    async def test_limite_de_debit(self):
        statuts = [
            (await self.client.get("/api/session", headers=self.cookies)).status
            for _ in range(RATE_LIMITS["api"] + 1)
        ]
        self.assertEqual(set(statuts[:-1]), {200})
        self.assertEqual(statuts[-1], 429)

    async def test_nombre_de_sessions_limite(self):
        self.dashboard.sessions = {f"{index:064x}": self.session(index + 1) for index in range(15)}
        self.dashboard._limiter_sessions_compte("5")
        self.assertEqual(len(self.dashboard.sessions), MAX_SESSIONS_PAR_COMPTE)
        self.assertIn(f"{14:064x}", self.dashboard.sessions)
        self.assertNotIn(f"{0:064x}", self.dashboard.sessions)

    async def test_page_et_modules_servis(self):
        reponse = await self.client.get("/fr/premium")
        corps = await reponse.text()
        politique = reponse.headers["Content-Security-Policy"]
        self.assertNotIn("'unsafe-inline'", politique.split("script-src", 1)[1].split(";", 1)[0])
        for balise in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", corps):
            self.assertIn("nonce=", balise)
        for nom, fichier in ASSET_FILES.items():
            self.assertTrue(fichier.is_file(), nom)
            if not nom.startswith("js/"):
                continue
            module = await self.client.get(f"/assets/{nom}")
            self.assertEqual(module.status, 200, nom)
            self.assertIn("javascript", module.content_type)
            for cible in re.findall(r'^\}? ?(?:import .*)?from "(.+)";$', await module.text(), re.M):
                self.assertIn((fichier.parent / cible).resolve(), {f.resolve() for f in ASSET_FILES.values()})

    async def test_fichier_hors_liste_refuse(self):
        for chemin in ("/assets/js/../serveur.py", "/assets/%2e%2e/.env", "/assets/js/panneau"):
            self.assertEqual((await self.client.get(chemin)).status, 404, chemin)

    async def test_erreur_dans_la_langue_de_l_adresse(self):
        reponse = await self.client.get("/fr/inconnu", headers={"Accept-Language": "en"})
        self.assertEqual(reponse.status, 404)
        self.assertIn('<html lang="fr">', await reponse.text())


if __name__ == "__main__":
    unittest.main()
