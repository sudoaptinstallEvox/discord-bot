## By j6hf - test_removed_commands.py
## Pas de betises avec mon bot

import unittest

from cogs.confidentialite import ConfidentialiteView
from cogs.permissions import META
from core.registre_extensions import EXTENSIONS_REQUISES


class RemovedCommandTests(unittest.TestCase):
    def test_confidentiality_view_keeps_data_controls_without_documents_button(self):
        labels = {item.label for item in ConfidentialiteView(123).children}

        self.assertIn("Exporter mes données", labels)
        self.assertIn("Supprimer dans ce serveur", labels)
        self.assertNotIn("Documents", labels)

    def test_roblox_lookup_is_not_loaded_or_listed(self):
        self.assertNotIn("cogs.profil_roblox", EXTENSIONS_REQUISES)
        self.assertNotIn("roblox_id", META)


if __name__ == "__main__":
    unittest.main()
