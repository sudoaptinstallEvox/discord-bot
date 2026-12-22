## By j6hf - ping.py
## Pas de betises avec mon bot

import time

import discord

from core import ui
from core.groupes_slash import ping_group


def _etat(ms: int) -> str:
    if ms < 150:
        return "Rapide"
    if ms < 350:
        return "Correcte"
    return "Lente"


@ping_group.command(
    name="latence",
    description="Affiche la latence du bot"
)
async def ping(interaction: discord.Interaction):

    gateway = round(interaction.client.latency * 1000)

    debut = time.perf_counter()
    await interaction.response.send_message("Mesure en cours...")
    api = round((time.perf_counter() - debut) * 1000)

    embed = ui.embed(
        "Latence",
        "Voici la vitesse de réponse de MonBot.",
        sous_titre="Diagnostic réseau",
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(
        name=ui.champ("API"),
        value=f"{api} ms · {_etat(api)}",
        inline=True,
    )
    embed.add_field(
        name=ui.champ("Gateway"),
        value=f"{gateway} ms · {_etat(gateway)}",
        inline=True,
    )
    shards = getattr(interaction.client, "shards", None)
    if shards:
        embed.add_field(name=ui.champ("Shard"), value=str(len(shards)), inline=True)

    await interaction.edit_original_response(content=None, embed=embed)


async def setup(bot):
    pass
