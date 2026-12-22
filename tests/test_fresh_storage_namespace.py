## By j6hf - test_fresh_storage_namespace.py
## Pas de betises avec mon bot

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import base_serveur


class FreshStorageNamespaceTests(unittest.TestCase):
    def test_legacy_server_records_are_not_imported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            save_root = root / "save"
            legacy_file = save_root / "12345" / "Database" / "config.json"
            legacy_file.parent.mkdir(parents=True)
            legacy_file.write_text('{"old":true}', encoding="utf-8")

            with patch.object(base_serveur, "ROOT", root):
                self.assertEqual(base_serveur.migrate_legacy_database_layout(), 0)
                self.assertTrue(legacy_file.is_file())
                self.assertFalse((save_root / "databases_v2" / "12345").exists())


if __name__ == "__main__":
    unittest.main()
