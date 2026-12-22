## By j6hf - test_write_dataset_partitions.py
## Pas de betises avec mon bot

import unittest
from pathlib import Path
from unittest.mock import patch

from core import fichiers_serveur, server_store


class PartitionWriteTests(unittest.TestCase):
    def test_ecriture_complete_puis_filtree(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        db = Path(tmp.name) / "server_store.sqlite3"
        with patch.object(server_store, "DB_PATH", db):
            fichiers_serveur.write_dataset(
                "config.json", {"111": {"a": 1}, "222": {"b": 2}}
            )
            self.assertEqual(server_store.load_guild_dataset("config.json", "111"), {"a": 1})
            self.assertEqual(server_store.load_guild_dataset("config.json", "222"), {"b": 2})

            fichiers_serveur.write_dataset(
                "config.json", {"111": {"a": 9}, "222": {"b": 2}}, guilds={"111"}
            )
            self.assertEqual(server_store.load_guild_dataset("config.json", "111"), {"a": 9})
            self.assertEqual(server_store.load_guild_dataset("config.json", "222"), {"b": 2})

    def test_partition_retiree_est_videe(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "server_store.sqlite3"
        with patch.object(server_store, "DB_PATH", db):
            fichiers_serveur.write_dataset(
                "config.json", {"111": {"a": 1}, "222": {"b": 2}}
            )
            fichiers_serveur.write_dataset(
                "config.json", {"222": {"b": 2}}, guilds={"111"}
            )
            self.assertIsNone(server_store.load_guild_dataset("config.json", "111"))
            self.assertEqual(server_store.load_guild_dataset("config.json", "222"), {"b": 2})

    def test_partitions_serveur(self):
        partitions = fichiers_serveur.guild_partitions(
            "config.json", {"111": {"a": 1}, "222": {"b": 2}}
        )
        self.assertEqual(partitions, {"111": {"a": 1}, "222": {"b": 2}})

    def test_fichier_global_sans_partition(self):
        self.assertEqual(
            fichiers_serveur.guild_partitions("stats_globales.json", {"total": 1}),
            {},
        )


if __name__ == "__main__":
    unittest.main()
