## By j6hf - test_arrival_message_defaults.py
## Pas de betises avec mon bot

import unittest
from types import SimpleNamespace

from cogs.bienvenue_depart import (
    MESSAGES_DEFAUT,
    _est_message_defaut,
    remplacer_placeholders,
)


class ArrivalMessageDefaultsTests(unittest.TestCase):
    def test_default_messages_and_user_placeholders(self):
        member = SimpleNamespace(
            mention="<@123>",
            name="Camille",
            display_name="MonBot",
            guild=SimpleNamespace(name="Mon serveur", member_count=12),
        )

        self.assertEqual(MESSAGES_DEFAUT["arrivee"], "Salut {user}, sur {server} !")
        self.assertEqual(MESSAGES_DEFAUT["depart"], "À très vite {user.username} ! 👋")
        self.assertEqual(
            remplacer_placeholders(MESSAGES_DEFAUT["arrivee"], member),
            "Salut <@123>, sur Mon serveur !",
        )
        self.assertEqual(
            remplacer_placeholders(MESSAGES_DEFAUT["depart"], member),
            "À très vite Camille ! 👋",
        )

    def test_previous_default_messages_are_migrated(self):
        self.assertTrue(_est_message_defaut(
            "Bienvenue {user.name} sur {server.name} !\n\n"
            "Nous sommes désormais {member.count} grâce à toi !",
            "arrivee",
        ))
        self.assertTrue(_est_message_defaut(
            "À bientôt {user.name} !\n\n"
            "Nous sommes désormais {member.count}",
            "depart",
        ))


if __name__ == "__main__":
    unittest.main()
