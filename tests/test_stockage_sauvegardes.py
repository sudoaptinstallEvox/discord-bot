## By j6hf - test_stockage_sauvegardes.py
## Pas de betises avec mon bot

import json
import unittest
from unittest.mock import patch

from core import stockage_sauvegardes as stockage


class StockageSauvegardesTests(unittest.TestCase):
    def test_backup_is_compressed_and_round_trips(self):
        data = {
            "guild_name": "MonBot",
            "messages": {
                "salons": [
                    {"messages": [{"c": "m" * 1000} for _ in range(100)]}
                ]
            },
        }
        with patch.object(stockage, "_data", {"guilds": {}}), patch.object(
            stockage, "_sauvegarder"
        ):
            metadata = stockage.creer_backup(123, "test", 456, data)
            stored = stockage._data["guilds"]["123"][metadata["backup_id"]]

            self.assertNotIn("backup_data", stored)
            self.assertLess(
                len(stored[stockage._BACKUP_DATA_COMPRESSED]),
                len(json.dumps(data, ensure_ascii=False, separators=(",", ":"))),
            )
            self.assertEqual(
                stockage.obtenir_backup(123, metadata["backup_id"])["backup_data"],
                data,
            )
            self.assertEqual(
                stockage.trouver_backup(metadata["backup_id"])["backup_data"],
                data,
            )

    def test_legacy_backup_is_migrated_on_load(self):
        legacy = {
            "guilds": {
                "123": {
                    "BK-ABC234": {
                        "backup_id": "BK-ABC234",
                        "backup_data": {"guild_name": "Ancien"},
                    }
                }
            }
        }
        with patch.object(stockage, "_MIGRATION_NECESSAIRE", False), patch(
            "core.fichiers_serveur.read_dataset", return_value=legacy
        ):
            loaded = stockage._charger()

        backup = loaded["guilds"]["123"]["BK-ABC234"]
        self.assertNotIn("backup_data", backup)
        self.assertEqual(stockage._decoder(backup), {"guild_name": "Ancien"})

    def test_load_keeps_all_user_backups(self):
        legacy = {
            "guilds": {
                "123": {
                    f"BK-{index:06d}": {"created_at": index}
                    for index in range(7)
                }
            }
        }
        with patch.object(stockage, "_MIGRATION_NECESSAIRE", False), patch(
            "core.fichiers_serveur.read_dataset", return_value=legacy
        ):
            loaded = stockage._charger()

        self.assertEqual(len(loaded["guilds"]["123"]), 7)

    def test_user_message_purge_updates_compressed_backup(self):
        backup_data = {
            "messages": {
                "salons": [
                    {"messages": [{"i": "111", "c": "à supprimer"},
                                  {"i": "222", "c": "à garder"}]}
                ]
            }
        }
        stored = {
            "backup_id": "BK-ABC234",
            stockage._BACKUP_DATA_COMPRESSED: stockage._encoder(backup_data),
        }
        with patch.object(
            stockage,
            "_data",
            {"guilds": {"123": {"BK-ABC234": stored}}},
        ), patch.object(stockage, "_sauvegarder"):
            self.assertEqual(stockage.purger_messages_utilisateur(123, 111), 1)
            restored = stockage.obtenir_backup(123, "BK-ABC234")["backup_data"]

        messages = restored["messages"]["salons"][0]["messages"]
        self.assertEqual(messages, [{"i": "222", "c": "à garder"}])


if __name__ == "__main__":
    unittest.main()
