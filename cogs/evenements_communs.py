## By j6hf - evenements_communs.py
## Pas de betises avec mon bot

import importlib
from typing import Callable, List, Dict, Any

import discord
from core import ui


def get_xp_niveau(guild_id: int, user_id: int) -> tuple:
    try:
        mod = importlib.import_module("cogs.niveaux")
    except Exception:
        return 0, 0, False
    try:
        xp = mod.niveaux_xp.get(str(guild_id), {}).get(str(user_id), 0)
        conf = mod.get_conf(guild_id)
        paliers = sorted(
            (p.get("xp", 0) for p in conf.get("paliers", []) if isinstance(p, dict))
        )
        if not conf.get("actif") or not paliers:
            return xp, 0, False
        return xp, sum(1 for seuil in paliers if xp >= seuil), True
    except Exception:
        return 0, 0, False


def _construire_conditions_texte(
    data: Dict[str, Any],
    *,
    roles_mode_key: str = "roles_mode",
    roles_mode_any_label: str = "au moins un",
    roles_mode_all_label: str = "tous",
    include_roles: bool = True,
    include_palier: bool = True,
    include_xp: bool = True,
) -> str:
    lignes = []
    
    if include_roles:
        requis = [r for r in data.get("roles_requis", []) if isinstance(r, int)]
        if requis:
            mode = roles_mode_any_label if data.get(roles_mode_key, "any") == "any" else roles_mode_all_label
            lignes.append(
                f"Rôles ({mode}) : " + " ".join(f"<@&{r}>" for r in requis)
            )
    
    if include_palier and data.get("palier_min", 0) > 0:
        lignes.append(f"Palier minimum : **{data['palier_min']}** (système de niveaux)")
    
    if include_xp and data.get("xp_min", 0) > 0:
        lignes.append(f"XP minimum : **{data['xp_min']}**")
    
    return "\n".join(lignes) if lignes else "Aucune condition"


def conditions_texte_events(ev: Dict[str, Any]) -> str:
    return _construire_conditions_texte(ev)


def conditions_texte_giveaway(gw: Dict[str, Any]) -> str:
    return _construire_conditions_texte(gw)


def verifier_eligibilite(
    guild: discord.Guild,
    membre: discord.Member,
    data: Dict[str, Any],
    *,
    roles_mode_key: str = "roles_mode",
) -> tuple:
    raisons = []
    roles_membre = {r.id for r in getattr(membre, "roles", [])}
    requis = [r for r in data.get("roles_requis", []) if isinstance(r, int)]

    if requis:
        if data.get(roles_mode_key, "any") == "all":
            manquants = [r for r in requis if r not in roles_membre]
            if manquants:
                raisons.append(
                    "Rôles requis (tous) : " + " ".join(f"<@&{r}>" for r in manquants)
                )
        elif not any(r in roles_membre for r in requis):
            raisons.append(
                "Rôle requis (au moins un) : " + " ".join(f"<@&{r}>" for r in requis)
            )

    if data.get("palier_min", 0) > 0:
        _, palier, utilisable = get_xp_niveau(guild.id, membre.id)
        if not utilisable:
            raisons.append("Système de niveaux indisponible sur ce serveur")
        elif palier < data["palier_min"]:
            raisons.append(
                f"Palier minimum : **{data['palier_min']}** "
                f"(vous êtes au palier **{palier}**)"
            )

    if data.get("xp_min", 0) > 0:
        xp, _, _ = get_xp_niveau(guild.id, membre.id)
        if xp < data["xp_min"]:
            raisons.append(
                f"XP minimum : **{data['xp_min']}** (vous avez **{xp}** XP)"
            )

    return (len(raisons) == 0), raisons


def verifier_eligibilite_events(guild: discord.Guild, membre: discord.Member, ev: Dict[str, Any]) -> tuple:
    return verifier_eligibilite(guild, membre, ev, roles_mode_key="roles_mode")


def verifier_eligibilite_giveaway(guild: discord.Guild, membre: discord.Member, gw: Dict[str, Any]) -> tuple:
    return verifier_eligibilite(guild, membre, gw, roles_mode_key="roles_mode")


class ConfirmView(discord.ui.View):
    def __init__(
        self,
        on_confirm: Callable[[discord.Interaction], Any],
        on_cancel: Callable[[discord.Interaction], Any],
        timeout: float = 60
    ):
        super().__init__(timeout=timeout)
        self._confirm = on_confirm
        self._cancel = on_cancel

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction: discord.Interaction, button):
        await self._confirm(interaction)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction: discord.Interaction, button):
        await self._cancel(interaction)


class ParticipantsView(discord.ui.View):
    PAR_PAGE = 20

    def __init__(
        self,
        guild_id: int,
        source_id: str,
        get_participants_fn: Callable[[int, str], List[int]],
        titre: str = "Participants",
        page: int = 0,
        sous_titre_base: str = "participant(s)"
    ):
        super().__init__(timeout=180)
        self.guild_id = guild_id
        self.source_id = source_id
        self._get_participants = get_participants_fn
        self.titre = titre
        self.sous_titre_base = sous_titre_base
        self.page = page
        self.maj_boutons()

    def _participants(self) -> List[int]:
        return self._get_participants(self.guild_id, self.source_id)

    def pages(self) -> int:
        return max(1, -(-len(self._participants()) // self.PAR_PAGE))

    def maj_boutons(self):
        self.page = min(max(0, self.page), self.pages() - 1)
        self.precedent.disabled = self.page <= 0
        self.suivant.disabled = self.page >= self.pages() - 1

    def build_embed(self):
        parts = self._participants()
        self.page = min(max(0, self.page), self.pages() - 1)
        morceau = parts[self.page * self.PAR_PAGE:(self.page + 1) * self.PAR_PAGE]
        texte = "\n".join(f"<@{uid}>" for uid in morceau) if morceau else "*Aucun participant.*"
        return ui.embed(
            titre=self.titre,
            description=texte,
            sous_titre=f"Page {self.page + 1}/{self.pages()} · {len(parts)} {self.sous_titre_base}",
        )

    @discord.ui.button(label="Précédent", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray)
    async def precedent(self, interaction: discord.Interaction, button):
        self.page -= 1
        self.maj_boutons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Suivant", emoji=ui.icone("arrow_right"), style=discord.ButtonStyle.gray)
    async def suivant(self, interaction: discord.Interaction, button):
        self.page += 1
        self.maj_boutons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


def _get_event_participants(guild_id: int, event_id: str) -> List[int]:
    from cogs.evenements import get_guild_events
    ev = get_guild_events(guild_id).get(event_id, {})
    return list(ev.get("participants", []))


def _get_giveaway_participants(guild_id: int, gw_id: str) -> List[int]:
    from cogs.concours import get_guild_giveaways
    gw = get_guild_giveaways(guild_id).get(gw_id, {})
    return list(gw.get("participants", []))


def _get_poll_participants(guild_id: int, poll_id: str) -> List[int]:
    from cogs.sondages import get_guild_polls
    poll = get_guild_polls(guild_id).get(poll_id, {})
    votes = poll.get("votes", {})
    participants = set()
    for choix_votes in votes.values():
        participants.update(choix_votes.keys())
    return list(participants)


def make_participants_view_events(
    guild_id: int,
    event_id: str,
    page: int = 0
) -> "ParticipantsView":
    return ParticipantsView(
        guild_id=guild_id,
        source_id=event_id,
        get_participants_fn=_get_event_participants,
        titre="Participants — Événement",
        page=page,
        sous_titre_base="inscrit(s)"
    )


def make_participants_view_giveaway(
    guild_id: int,
    gw_id: str,
    page: int = 0
) -> "ParticipantsView":
    return ParticipantsView(
        guild_id=guild_id,
        source_id=gw_id,
        get_participants_fn=_get_giveaway_participants,
        titre="Participants du giveaway",
        page=page,
        sous_titre_base="participant(s)"
    )


def make_participants_view_poll(
    guild_id: int,
    poll_id: str,
    page: int = 0
) -> "ParticipantsView":
    return ParticipantsView(
        guild_id=guild_id,
        source_id=poll_id,
        get_participants_fn=_get_poll_participants,
        titre="Participants du sondage",
        page=page,
        sous_titre_base="votant(s)"
    )
