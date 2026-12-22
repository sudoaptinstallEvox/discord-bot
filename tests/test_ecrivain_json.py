## By j6hf - test_ecrivain_json.py
## Pas de betises avec mon bot

import unittest
from unittest.mock import patch

from core import ecrivain_json


class EcrivainTests(unittest.TestCase):
    def _ecrivain(self):
        return ecrivain_json._Ecrivain()

    def test_premiere_ecriture_couvre_toutes_les_partitions(self):
        ecrivain = self._ecrivain()
        appels = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         appels.append((fichier, guilds))),
        ):
            ecrivain._ecrire("config.json", {"1": {"a": 1}})

        self.assertEqual(appels, [("config.json", None)])

    def test_ecriture_suivante_limitee_aux_serveurs_modifies(self):
        ecrivain = self._ecrivain()
        appels = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         appels.append(guilds)),
        ):
            ecrivain._ecrire("config.json", {"1": {"a": 1}, "2": {"b": 2}})
            ecrivain._ecrire("config.json", {"1": {"a": 1}, "2": {"b": 3}})

        self.assertEqual(appels, [None, {"2"}])

    def test_ecriture_ignoree_sans_changement(self):
        ecrivain = self._ecrivain()
        appels = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         appels.append(guilds)),
        ):
            ecrivain._ecrire("config.json", {"1": {"a": 1}})
            ecrivain._ecrire("config.json", {"1": {"a": 1}})

        self.assertEqual(appels, [None])

    def test_suppression_d_un_serveur_est_persistee(self):
        ecrivain = self._ecrivain()
        appels = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         appels.append(guilds)),
        ):
            ecrivain._ecrire("config.json", {"1": {"a": 1}, "2": {"b": 2}})
            ecrivain._ecrire("config.json", {"1": {"a": 1}})

        self.assertEqual(appels, [None, {"2"}])

    def test_fichier_global_est_ecrit_en_entier(self):
        ecrivain = self._ecrivain()
        appels = []

        with (
            patch.object(ecrivain_json, "guild_partitions") as partitions,
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         appels.append((fichier, guilds))),
        ):
            ecrivain._ecrire("stats_globales.json", {"total": 3})

        partitions.assert_not_called()
        self.assertEqual(appels, [("stats_globales.json", None)])

    def test_vider_ecrit_les_donnees_en_attente(self):
        ecrivain = self._ecrivain()
        ecrits = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         ecrits.append(fichier)),
        ):
            ecrivain.planifier("config.json", {"1": {"a": 1}})
            ecrivain.vider()

        self.assertEqual(ecrits, ["config.json"])

    def test_vider_fichier_attend_son_ecriture(self):
        ecrivain = self._ecrivain()
        ecrits = []

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=lambda fichier, data, guilds=None:
                         ecrits.append(fichier)),
        ):
            ecrivain.planifier("config.json", {"1": {"a": 1}})
            ecrivain.vider_fichier("config.json")

        self.assertEqual(ecrits, ["config.json"])

    def test_vider_signale_une_ecriture_en_echec(self):
        ecrivain = self._ecrivain()

        with (
            patch.object(ecrivain_json, "guild_partitions",
                         side_effect=lambda fichier, data: dict(data)),
            patch.object(ecrivain_json, "write_dataset",
                         side_effect=OSError("disque plein")),
        ):
            ecrivain.planifier("config.json", {"1": {"a": 1}})
            with self.assertRaises(RuntimeError):
                ecrivain.vider()


class StockageValidationTests(unittest.TestCase):
    def test_nom_de_fichier_inconnu_refuse(self):
        from core import stockage

        with self.assertRaises(ValueError):
            stockage.sauvegarder_json("inconnu.json", {})

    def test_donnees_non_dict_refusees(self):
        from core import stockage

        with self.assertRaises(ValueError):
            stockage.sauvegarder_json("config.json", [])


if __name__ == "__main__":
    unittest.main()
