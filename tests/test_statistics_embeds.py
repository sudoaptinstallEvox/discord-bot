## By j6hf - test_statistics_embeds.py
## Pas de betises avec mon bot

import unittest

from cogs.statistiques_globales import construire_embed
from core import ui


class StatisticsEmbedTests(unittest.TestCase):
    def setUp(self):
        class FakeEmoji:
            name = "users"
            id = 333333333333333333
            def __str__(self):
                return "<:users:333333333333333333>"
        ui.definir_emojis_application([FakeEmoji()])
    def test_member_total_uses_the_group_users_emoji(self):
        self.assertIn(
            "<:users:333333333333333333>",
            ui.champ("Membres cumulés"),
        )

    def test_global_statistics_embed_marks_online_status(self):
        embed = construire_embed({
            "latence_ms": 42,
            "commandes": 18,
            "groupes": 3,
            "serveurs": 5,
            "membres": 1200,
            "bots": 7,
            "uptime": "2 h 15 min",
            "demarrage_ts": 1764700000,
        })

        status = next(field for field in embed.fields if "État" in field.name)
        member_total = next(field for field in embed.fields if "Membres cumulés" in field.name)
        self.assertIn("🟢", status.value)
        self.assertIn("Opérationnel (42 ms)", status.value)
        self.assertIn("<:users:333333333333333333>", member_total.name)


if __name__ == "__main__":
    unittest.main()
