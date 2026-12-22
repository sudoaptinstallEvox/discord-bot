## By j6hf - test_ticket_asset_cleanup.py
## Pas de betises avec mon bot

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import base_serveur


class TicketAssetCleanupTests(unittest.TestCase):
    def test_removes_only_unreferenced_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "assets" / "tickets"
            directory.mkdir(parents=True)
            (directory / "used.png").write_bytes(b"used")
            (directory / "orphan.png").write_bytes(b"orphan")
            configurations = {
                "123": {"image_path": "assets/tickets/used.png"}
            }

            with patch.object(base_serveur, "ROOT", root), patch.object(
                base_serveur, "asset_path", lambda *parts: root.joinpath("assets", *parts)
            ):
                removed = base_serveur.purge_orphan_ticket_images(configurations)

            self.assertEqual(removed, 1)
            self.assertTrue((directory / "used.png").is_file())
            self.assertFalse((directory / "orphan.png").exists())


if __name__ == "__main__":
    unittest.main()
