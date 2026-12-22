## By j6hf - test_sauvegardes_bot.py
## Pas de betises avec mon bot

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cogs import sauvegardes_bot
from core import base_serveur, server_store, stockage as storage


class SauvegardesBotEndToEndTests(unittest.TestCase):
    def test_backup_and_restore_round_trip(self):
        guild_id = 987654321
        gid = str(guild_id)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            db_path = root / "server_store.sqlite3"
            backup_root = root / "bot_backups"
            assets_root = root / "assets"
            tickets_dir = assets_root / "tickets"
            tickets_dir.mkdir(parents=True)
            image = tickets_dir / f"{guild_id}_ticket.png"
            image.write_bytes(b"image")

            config = {gid: {"valeur": "originale"}}
            tickets = {}
            premium = {"serveurs": {}, "activite": {}}
            patched_modules = {
                "cogs.niveaux": None,
                "securite.stockage": None,
                "core.stockage_sauvegardes": None,
            }

            with (
                patch.object(server_store, "DB_PATH", db_path),
                patch.object(sauvegardes_bot, "BACKUP_ROOT", backup_root),
                patch.object(sauvegardes_bot, "asset_path",
                             lambda *parts: assets_root.joinpath(*parts)),
                patch.object(base_serveur, "ROOT", root),
                patch.object(base_serveur, "asset_path",
                             lambda *parts: assets_root.joinpath(*parts)),
                patch.object(storage, "_DONNEES_PAR_SERVEUR",
                             [("config", "config.json", config)]),
                patch.object(storage, "tickets_data", tickets),
                patch.object(storage, "premium_data", premium),
                patch.object(storage, "charger_json", return_value={}),
                patch.object(storage, "sauvegarder_json"),
                patch.object(storage, "flush_maintenant"),
                patch.object(storage, "recharger_en_place", return_value=["config.json"]),
                patch.dict(sys.modules, patched_modules),
            ):
                nom, count = sauvegardes_bot.creer(guild_id)
                self.assertGreaterEqual(count, 1)
                ok, lignes = sauvegardes_bot.verifier(nom, guild_id)
                self.assertTrue(ok, lignes)

                config[gid]["valeur"] = "modifiee"
                server_store.save_dataset(
                    "config.json", {gid: {"valeur": "modifiee"}}, guilds={gid}
                )
                image.unlink()

                rapport = sauvegardes_bot.restaurer(nom, guild_id)

            self.assertEqual(rapport["echecs"], [])
            self.assertIn("configuration/config.json", rapport["restaures"])
            self.assertEqual(config[gid], {"valeur": "originale"})
            self.assertTrue(image.is_file())


if __name__ == "__main__":
    unittest.main()
