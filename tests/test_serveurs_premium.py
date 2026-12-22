## By j6hf - test_serveurs_premium.py
## Pas de betises avec mon bot

import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web

import cogs.premium as premium
from core import premium_store, stockage
from dashboard.premium import PremiumCompte, purger_options_premium

COMPTE = 111111111111111111
AUTRE = 222222222222222222
SERVEURS = [300000000000000000 + numero for numero in range(5)]


def base_premium(chemin):
    def ouvrir():
        conn = sqlite3.connect(chemin)
        conn.row_factory = sqlite3.Row
        conn.execute(
            "CREATE TABLE IF NOT EXISTS premium_users (user_id TEXT PRIMARY KEY, expires_at INTEGER, "
            "added_by TEXT, added_at INTEGER, serveurs TEXT)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS premium_activite (guild_id TEXT, jour TEXT, genre TEXT, user_id TEXT)"
        )
        return conn

    return ouvrir


class DonneesPremium(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.donnees = {"personnes": {str(COMPTE): {
            "Userid": str(COMPTE), "RemoveTime": time.time() + 86400, "AddedBy": "1", "serveurs": {},
        }}}
        for correctif in (
            patch.object(premium, "premium_data", self.donnees),
            patch.object(stockage, "premium_data", self.donnees),
            patch.object(premium, "sauvegarder_premium"),
            patch.object(premium_store, "get_premium", return_value=None),
        ):
            correctif.start()
            self.addCleanup(correctif.stop)

    def lier(self, serveur, age):
        self.donnees["personnes"][str(COMPTE)]["serveurs"][str(serveur)] = {
            "actif": True, "date": int(time.time()) - age,
        }


class ActivationTests(DonneesPremium):
    def test_trois_serveurs_maximum(self):
        resultats = [premium.activer_serveur_premium(gid, COMPTE) for gid in SERVEURS[:4]]
        self.assertEqual(resultats, ["ok", "ok", "ok", "limite"])
        self.assertFalse(premium.premium_actif(SERVEURS[3]))

    def test_refus_sans_premium_et_deja_actif(self):
        self.assertEqual(premium.activer_serveur_premium(SERVEURS[0], AUTRE), "sans_premium")
        self.assertEqual(premium.activer_serveur_premium(SERVEURS[0], COMPTE), "ok")
        self.assertEqual(premium.activer_serveur_premium(SERVEURS[0], COMPTE), "deja")

    def test_un_quatrieme_lien_ancien_ne_donne_pas_acces(self):
        for rang, gid in enumerate(SERVEURS[:4]):
            self.lier(gid, 1000 - rang)
        self.assertEqual(len(premium.serveurs_premium(COMPTE)), 3)
        self.assertFalse(premium.premium_actif(SERVEURS[3]))

    def test_la_normalisation_garde_les_serveurs(self):
        self.lier(SERVEURS[0], 10)
        premium.normaliser_entrees_premium()
        self.assertTrue(premium.premium_actif(SERVEURS[0]))

    def test_expiration_des_comptes_epargne_les_proprietaires(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
            with (
                patch.object(premium_store, "_sync_stockage"),
                patch.object(premium_store, "_connect", base_premium(Path(dossier) / "premium.sqlite3")),
            ):
                premium_store.add_premium(COMPTE, 0, COMPTE)
                premium_store.add_premium(AUTRE, 1, COMPTE)
                self.assertEqual(premium_store.expire_premium(conserver=[COMPTE]), [str(AUTRE)])
                self.assertIn(str(COMPTE), premium_store._load_all_rows()["personnes"])


class CommandeTests(DonneesPremium):
    def interaction(self, utilisateur=COMPTE, gerer=True):
        return SimpleNamespace(
            guild=SimpleNamespace(id=SERVEURS[0], name="Serveur *test*", icon=None),
            user=SimpleNamespace(
                id=utilisateur,
                guild_permissions=SimpleNamespace(manage_guild=gerer, administrator=False),
            ),
            response=SimpleNamespace(send_message=AsyncMock(), edit_message=AsyncMock()),
            edit_original_response=AsyncMock(),
        )

    async def demander(self, interaction):
        await premium.activer_premium_command.callback(interaction)
        return interaction.response.send_message.await_args.kwargs

    async def test_la_commande_demande_confirmation(self):
        interaction = self.interaction()
        envoi = await self.demander(interaction)
        self.assertIn("Êtes-vous sûr", envoi["embed"].description)
        self.assertIn("Serveur \\*test\\*", envoi["embed"].description)
        self.assertEqual([bouton.label for bouton in envoi["view"].children], ["Confirmer", "Annuler"])
        self.assertFalse(premium.premium_actif(SERVEURS[0]))
        await envoi["view"].confirmer.callback(interaction)
        self.assertTrue(premium.premium_actif(SERVEURS[0]))

    async def test_annuler_ne_change_rien(self):
        interaction = self.interaction()
        envoi = await self.demander(interaction)
        await envoi["view"].annuler.callback(interaction)
        self.assertFalse(premium.premium_actif(SERVEURS[0]))

    async def test_refus_sans_bouton(self):
        for interaction in (self.interaction(utilisateur=AUTRE), self.interaction(gerer=False)):
            self.assertNotIn("view", await self.demander(interaction))

    async def test_droits_reverifies_au_clic(self):
        interaction = self.interaction()
        envoi = await self.demander(interaction)
        interaction.user.guild_permissions.manage_guild = False
        await envoi["view"].confirmer.callback(interaction)
        self.assertFalse(premium.premium_actif(SERVEURS[0]))

    async def test_seul_le_demandeur_utilise_les_boutons(self):
        envoi = await self.demander(self.interaction())
        self.assertFalse(await envoi["view"].interaction_check(self.interaction(utilisateur=AUTRE)))


class PanelTests(DonneesPremium):
    def setUp(self):
        super().setUp()
        self.session = {"user": {"id": str(COMPTE)}, "guilds": [], "csrf": "jeton"}
        self.panel = PremiumCompte()
        self.panel.bot = SimpleNamespace(get_guild=lambda _gid: None)
        self.panel.public_url = "https://panel.example"
        self.panel._session = lambda _request: self.session
        self.panel._check_csrf = MagicMock()

    async def retirer(self, serveur):
        return await self.panel._premium_server_delete(
            SimpleNamespace(match_info={"guild_id": str(serveur)})
        )

    async def test_retrait_refuse_avant_un_jour(self):
        self.lier(SERVEURS[0], 23 * 3600)
        with patch("dashboard.premium.purger_options_premium") as purge:
            with self.assertRaises(web.HTTPConflict):
                await self.retirer(SERVEURS[0])
        purge.assert_not_called()
        self.assertTrue(premium.premium_actif(SERVEURS[0]))

    async def test_retrait_apres_un_jour(self):
        self.lier(SERVEURS[0], 25 * 3600)
        with patch("dashboard.premium.purger_options_premium") as purge, patch("dashboard.premium.journaliser"):
            await self.retirer(SERVEURS[0])
        purge.assert_called_once_with(str(SERVEURS[0]))
        self.panel._check_csrf.assert_called_once()
        self.assertFalse(premium.premium_actif(SERVEURS[0]))

    async def test_retrait_du_serveur_d_un_autre_compte_refuse(self):
        self.lier(SERVEURS[0], 25 * 3600)
        self.session["user"]["id"] = str(AUTRE)
        with patch("dashboard.premium.purger_options_premium") as purge:
            with self.assertRaises(web.HTTPNotFound):
                await self.retirer(SERVEURS[0])
        purge.assert_not_called()

    async def test_purge_en_echec_garde_le_lien(self):
        self.lier(SERVEURS[0], 25 * 3600)
        with patch("dashboard.premium.purger_options_premium", side_effect=OSError):
            with self.assertRaises(web.HTTPInternalServerError), self.assertLogs(level="ERROR"):
                await self.retirer(SERVEURS[0])
        self.assertTrue(premium.premium_actif(SERVEURS[0]))


class PurgeTests(DonneesPremium):
    def test_efface_le_premium_et_garde_le_gratuit(self):
        gid = str(SERVEURS[0])
        self.donnees["activite"] = {gid: {"2026-01-01": {}}, "9": {}}
        contenus = {
            "reglement_config": {"titre": "Base", "systemes": {"2": {}, "3": {}}},
            "ticket_config": {
                "titre": "Base", "systemes": {"2": {}}, "badges_roles": [{"id": 1}],
                "badge_mode": "principal", "image_url": "https://x", "image_path": None,
            },
            "commandes_perso": {"nom": "un", "slots": {"2": {"nom": "deux"}, "5": {"nom": "cinq"}}},
            "notifications_data": {"active": True, "sources": [1, 2, 3]},
            "messages_panel_data": {"items": list(range(8))},
            "arrivee_depart_config": {"arrivee": {"message": "Salut", "image_file": "a.webp"}, "depart": {}},
            "stats_config": {"stats_vocal": ["membres", "premium_actifs"], "stats_message": ["premium_departs"]},
            "vocal_support_data": {
                "actif": True, "phrase": "Perso", "phrase_auteur_id": 1, "voix": "femme", "voix_auteur_id": 1,
            },
        }
        valeurs = {}
        for nom, contenu in contenus.items():
            correctif = patch.dict(getattr(stockage, nom), {gid: contenu}, clear=True)
            correctif.start()
            self.addCleanup(correctif.stop)
            valeurs[nom] = getattr(stockage, nom)[gid]
        with (
            patch.object(stockage, "sauvegarder_json"),
            patch("cogs.tickets.sauvegarder_ticket_config"),
            patch("cogs.bienvenue_depart.sauvegarder_ad_config"),
            patch("cogs.statistiques.sauvegarder"),
            patch("cogs.commandes_personnalisees.sauvegarder"),
        ):
            purger_options_premium(SERVEURS[0])
        self.assertEqual(valeurs["reglement_config"], {"titre": "Base"})
        self.assertEqual(valeurs["ticket_config"]["titre"], "Base")
        self.assertNotIn("systemes", valeurs["ticket_config"])
        self.assertEqual(valeurs["ticket_config"]["badges_roles"], [])
        self.assertIsNone(valeurs["ticket_config"]["image_url"])
        self.assertEqual(valeurs["commandes_perso"]["slots"], {"2": {"nom": "deux"}})
        self.assertEqual(valeurs["notifications_data"]["sources"], [1])
        self.assertEqual(len(valeurs["messages_panel_data"]["items"]), 5)
        self.assertIsNone(valeurs["arrivee_depart_config"]["arrivee"]["image_file"])
        self.assertEqual(valeurs["arrivee_depart_config"]["arrivee"]["message"], "Salut")
        self.assertEqual(valeurs["stats_config"]["stats_vocal"], ["membres"])
        self.assertEqual(valeurs["stats_config"]["stats_message"], [])
        self.assertTrue(valeurs["vocal_support_data"]["actif"])
        self.assertIsNone(valeurs["vocal_support_data"]["phrase_auteur_id"])
        self.assertEqual(self.donnees["activite"], {"9": {}})


if __name__ == "__main__":
    unittest.main()
