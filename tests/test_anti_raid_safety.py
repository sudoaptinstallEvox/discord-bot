## By j6hf - test_anti_raid_safety.py
## Pas de betises avec mon bot

import time
import unittest
from unittest.mock import AsyncMock, patch

from securite.protections import bots, membres
from securite import stockage as securite_stockage


class _CreatedAt:
    @staticmethod
    def timestamp():
        return time.time() - 86400


class _Member:
    def __init__(self, guild, member_id, bot=False):
        self.guild = guild
        self.id = member_id
        self.name = f"member-{member_id}"
        self.bot = bot
        self.created_at = _CreatedAt()


class _Guild:
    id = 123

    def __init__(self):
        self.members = {}

    def get_member(self, member_id):
        return self.members.get(member_id)


class AntiRaidSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def _run_member_wave(self, expulsion_enabled):
        guild = _Guild()
        members_in_wave = [_Member(guild, member_id) for member_id in (1, 2, 3)]
        guild.members = {member.id: member for member in members_in_wave}
        incident = {"id": "raid-test", "sanctionnes": [], "actions": []}
        conf = {
            "actif": True,
            "niveau": 3,
            "anti_raid": {
                "actif": True,
                "vague_membres": 3,
                "vague_fenetre": 20,
                "comptes_min": 3,
                "comptes_recents_jours": 7,
                "expulser_arrivants": expulsion_enabled,
            },
        }
        with (
            patch.object(membres, "_mem", {}),
            patch.object(membres.stockage, "config", return_value=conf),
            patch.object(membres.stockage, "ajouter_historique"),
            patch.object(membres.stockage, "mark_etat"),
            patch.object(membres.actions, "est_exempt", return_value=False),
            patch.object(membres.storage, "est_whiteliste", return_value=False),
            patch.object(membres.niveaux, "facteur_seuils", return_value=1),
            patch.object(membres.niveaux, "infos", return_value={"renfort_auto": False}),
            patch.object(membres.incidents, "recenser", return_value=(incident, True)),
            patch.object(membres, "alertes_flag", new_callable=AsyncMock) as notify,
            patch.object(
                membres.actions,
                "expulser",
                new_callable=AsyncMock,
                return_value={"ok": True, "detail": "expulsé"},
            ) as expel,
            patch.object(
                membres.actions,
                "retirer_roles_dangereux",
                new_callable=AsyncMock,
                return_value={"ok": True, "detail": "rôles retirés"},
            ) as strip_roles,
        ):
            for member in members_in_wave:
                await membres.traiter_arrivee(None, member)

        return expel, strip_roles, notify

    async def test_member_raid_is_logged_and_expulsion_is_opt_in(self):
        expel, strip_roles, notify = await self._run_member_wave(False)

        expel.assert_not_awaited()
        strip_roles.assert_not_awaited()
        self.assertTrue(notify.await_args.kwargs.get("alerte", True))

    async def test_member_raid_expels_only_when_explicitly_enabled(self):
        expel, strip_roles, notify = await self._run_member_wave(True)

        self.assertEqual(expel.await_count, 3)
        strip_roles.assert_not_awaited()
        self.assertTrue(notify.await_args.kwargs.get("alerte", True))

    async def test_bot_raid_is_logged(self):
        guild = _Guild()
        member = _Member(guild, 9, bot=True)
        conf = {
            "actif": True,
            "anti_bot": {
                "actif": True,
                "bots_autorises": [],
                "ajouteurs_autorises": [],
                "roles_ajouteurs_autorises": [],
                "actions": [],
            },
        }
        incident = {"type": "bot_ajoute", "severite": "suspect"}
        with (
            patch.object(bots.stockage, "config", return_value=conf),
            patch.object(
                bots, "_trouver_ajouteur", new_callable=AsyncMock,
                return_value=(None, None, False),
            ),
            patch.object(bots, "_ajouteur_autorise", return_value=(False, "non autorisé")),
            patch.object(bots, "_compter_bots_recents", return_value=bots._SEUIL_RAID_BOTS),
            patch.object(bots.incidents, "recenser", return_value=(incident, True)),
            patch.object(bots.stockage, "mark_etat"),
            patch.object(bots, "alertes_flag", new_callable=AsyncMock) as notify,
        ):
            await bots.traiter_bot_ajoute(None, member)

        self.assertTrue(notify.await_args.kwargs.get("alerte", True))

    def test_expulsion_setting_defaults_to_disabled(self):
        with patch.object(securite_stockage, "_config", {}):
            self.assertFalse(
                securite_stockage.config(123)["anti_raid"]["expulser_arrivants"]
            )


if __name__ == "__main__":
    unittest.main()
