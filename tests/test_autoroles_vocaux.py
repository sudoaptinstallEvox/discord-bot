## By j6hf - test_autoroles_vocaux.py
## Pas de betises avec mon bot

import unittest
from unittest.mock import patch

from cogs.roles_automatiques import canal_vocal_autorise, get_roles_vocaux
from core import stockage


class AutorolesVocauxTests(unittest.TestCase):
    def test_only_allowed_and_not_denied_channels_are_accepted(self):
        configuration = {
            "allowed_channel_ids": ["10", "12"],
            "denied_channel_ids": ["12"],
        }

        self.assertTrue(canal_vocal_autorise(configuration, 10))
        self.assertFalse(canal_vocal_autorise(configuration, 11))
        self.assertFalse(canal_vocal_autorise(configuration, 12))
        self.assertFalse(canal_vocal_autorise(configuration, None))

    def test_voice_configuration_normalizes_ids_and_ignores_invalid_lists(self):
        with patch.object(
            stockage,
            "autorole_vocal_config",
            {
                "123": {
                    "role_id": 456,
                    "allowed_channel_ids": [789, "invalid"],
                    "denied_channel_ids": "not-a-list",
                }
            },
        ):
            self.assertEqual(
                get_roles_vocaux(123),
                {
                    "role_id": "456",
                    "allowed_channel_ids": ["789"],
                    "denied_channel_ids": [],
                },
            )

    def test_missing_voice_configuration_returns_disabled_defaults(self):
        with patch.object(stockage, "autorole_vocal_config", {}):
            self.assertEqual(
                get_roles_vocaux(123),
                {
                    "role_id": "",
                    "allowed_channel_ids": [],
                    "denied_channel_ids": [],
                },
            )


if __name__ == "__main__":
    unittest.main()
