## By j6hf - test_bot_config.py
## Pas de betises avec mon bot

import unittest
from unittest.mock import patch

from core import configuration_globale as config


class BotConfigTests(unittest.TestCase):
    def test_loads_private_and_maintenance_values(self):
        with patch.object(
            config,
            "_read_json",
            return_value={"parametre": "Private", "status": "En Maintenance"},
        ):
            loaded = config._load_bot_config()

        self.assertEqual(
            loaded,
            {"parametre": "Private", "status": "En Maintenance"},
        )

    def test_normalizes_public_and_available_values(self):
        with patch.object(
            config,
            "_read_json",
            return_value={"parametre": "pUBLIC", "status": "disponible"},
        ):
            loaded = config._load_bot_config()

        self.assertEqual(
            loaded,
            {"parametre": "Public", "status": "Disponible"},
        )

    def test_invalid_values_use_safe_defaults(self):
        with (
            patch.object(config, "_read_json", return_value={"parametre": "unknown", "status": "offline"}),
            patch.object(config.LOGGER, "warning"),
        ):
            loaded = config._load_bot_config()

        self.assertEqual(
            loaded,
            {"parametre": "Private", "status": "Disponible"},
        )


if __name__ == "__main__":
    unittest.main()
