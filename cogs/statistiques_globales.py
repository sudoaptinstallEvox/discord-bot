## By j6hf - statistiques_globales.py
## Pas de betises avec mon bot

import asyncio
import logging
import os
import time
import traceback

import discord
from discord.ext import commands, tasks

from core import ui
from core.stockage import stats_globales, sauvegarder_json, STATS_GLOBALES_FILE


def _env_int(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom, str(defaut)))
    except Exception:
        return defaut


SALON_ID = _env_int("STATS_GLOBALES_CHANNEL_ID", 0)
INTERVALLE_S = 5

DEMARRAGE_TS = None

log = logging.getLogger("mybot.stats_globales")


_DERNIER_LOG_API = {}
LOG_API_RELOGUE_S = 600


def journaliser_erreur_api(erreur, contexte: str) -> None:
    signature = (f"{contexte}|{type(erreur).__name__}|"
                 f"{getattr(erreur, 'status', '?')}")
    maintenant = time.time()
    dernier = _DERNIER_LOG_API.get(signature)
    if dernier is None or maintenant - dernier >= LOG_API_RELOGUE_S:
        _DERNIER_LOG_API[signature] = maintenant
        log.error("[%s] %s", contexte, erreur, exc_info=erreur)
    else:
        log.debug("[%s] erreur toujours en cours : %s", contexte, erreur)


def compter_commandes(bot) -> tuple:
    n_cmd = n_groupes = 0
    try:
        for c in bot.tree.walk_commands():
            if isinstance(c, discord.app_commands.Group):
                n_groupes += 1
            else:
                n_cmd += 1
    except Exception:
        pass
    return n_cmd, n_groupes


def formater_duree(secondes: float) -> str:
    total_minutes = max(0, int(secondes // 60))
    jours, reste = divmod(total_minutes, 1440)
    heures, minutes = divmod(reste, 60)
    if jours:
        return f"{jours} j {heures} h {minutes:02d} min"
    if heures:
        return f"{heures} h {minutes:02d} min"
    return f"{minutes} min"


def collecter(bot) -> dict:
    guilds = list(getattr(bot, "guilds", []) or [])
    try:
        membres = sum(g.member_count or 0 for g in guilds)
    except Exception:
        membres = 0
    try:
        bots = sum(1 for g in guilds for m in (getattr(g, "members", []) or [])
                   if getattr(m, "bot", False))
    except Exception:
        bots = 0
    n_cmd, n_groupes = compter_commandes(bot)
    try:
        latence = round(bot.latency * 1000)
    except Exception:
        latence = None
    maintenant = time.time()
    return {
        "serveurs": len(guilds),
        "membres": membres,
        "bots": bots,
        "commandes": n_cmd,
        "groupes": n_groupes,
        "latence_ms": latence,
        "uptime": formater_duree(maintenant - DEMARRAGE_TS) if DEMARRAGE_TS else "?",
        "demarrage_ts": int(DEMARRAGE_TS) if DEMARRAGE_TS else int(maintenant),
    }


def rendre_texte(d: dict) -> str:
    lat = f"{d['latence_ms']} ms" if d["latence_ms"] is not None else "?"
    cmd = f"{d['commandes']} (+{d['groupes']} groupes)" if d["groupes"] else str(d["commandes"])
    return "\n".join([
        f"serveurs={d['serveurs']}",
        f"membres={d['membres']}",
        f"bots={d['bots']}",
        f"commandes={cmd}",
        f"etat=Opérationnel ({lat})",
        f"uptime={d['uptime']}",
        f"demarrage={d['demarrage_ts']}",
    ])


def construire_embed(d: dict) -> discord.Embed:
    lat = f"{d['latence_ms']} ms" if d["latence_ms"] is not None else "?"
    cmd = f"{d['commandes']} (+{d['groupes']} groupes)" if d["groupes"] else str(d["commandes"])
    embed = ui.embed(
        title=":chart: Statistiques globales de MonBot",
        color=ui.VIOLET,
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name=ui.champ("Serveurs"), value=str(d["serveurs"]), inline=True)
    embed.add_field(name=ui.champ("Membres cumulés"), value=str(d["membres"]), inline=True)
    embed.add_field(name=ui.champ("Bots (≈)"), value=str(d["bots"]), inline=True)
    embed.add_field(name=ui.champ("Commandes"), value=cmd, inline=True)
    embed.add_field(name=ui.champ("État"), value=f"🟢 Opérationnel ({lat})", inline=True)
    embed.add_field(name=ui.champ("En ligne depuis"), value=d["uptime"], inline=True)
    embed.add_field(name=ui.champ("Dernier démarrage"), value=f"<t:{d['demarrage_ts']}:F>", inline=False)
    details = "Cumulés = non uniques · bots : estimation (cache)"
    footer = embed.footer.text
    embed.set_footer(text=f"{footer} · {details}" if footer else details)
    return embed


async def actualiser(bot, force: bool = False) -> str:
    try:
        donnees = collecter(bot)
        texte = rendre_texte(donnees)
        if not force and stats_globales.get("dernier_texte") == texte:
            existe = await _message_existe(bot)
            if existe is True:
                return "inchangé"
        salon = bot.get_channel(SALON_ID)
        if salon is None:
            try:
                salon = await bot.fetch_channel(SALON_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as e:
                journaliser_erreur_api(e, "salon des stats globales")
                return "salon_inaccessible"
        if not isinstance(salon, discord.TextChannel):
            log.warning("Le salon configuré n'est pas textuel.")
            return "salon_inaccessible"
        embed = construire_embed(donnees)
        msg = None
        if stats_globales.get("message_id"):
            try:
                msg = await salon.fetch_message(int(stats_globales["message_id"]))
            except (discord.NotFound, ValueError):
                msg = None
            except discord.HTTPException as e:
                journaliser_erreur_api(e, "lecture du message de stats")
                return "erreur"
        try:
            if msg is None:
                msg = await salon.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            elif not force and stats_globales.get("dernier_texte") == texte:
                stats_globales["derniere_verif"] = time.time()
                try:
                    sauvegarder_json(STATS_GLOBALES_FILE, stats_globales)
                except Exception:
                    pass
                return "inchangé"
            else:
                await msg.edit(embed=embed)
        except (discord.Forbidden, discord.HTTPException) as e:
            journaliser_erreur_api(e, "envoi/édition des stats globales")
            return "erreur"
        stats_globales["message_id"] = msg.id
        stats_globales["dernier_texte"] = texte
        stats_globales["derniere_verif"] = time.time()
        try:
            sauvegarder_json(STATS_GLOBALES_FILE, stats_globales)
        except Exception as e:
            log.error("Sauvegarde impossible", exc_info=e)
        return "ok"
    except Exception:
        traceback.print_exc()
        return "erreur"


async def _message_existe(bot) -> bool | None:
    try:
        if time.time() - float(stats_globales.get("derniere_verif", 0) or 0) < 60:
            return True
    except Exception:
        pass
    mid = stats_globales.get("message_id")
    if not mid:
        return False
    salon = bot.get_channel(SALON_ID)
    if salon is None:
        return None
    try:
        await salon.fetch_message(int(mid))
    except discord.NotFound:
        return False
    except (discord.Forbidden, discord.HTTPException, ValueError):
        return None
    except Exception:
        return None
    stats_globales["derniere_verif"] = time.time()
    try:
        sauvegarder_json(STATS_GLOBALES_FILE, stats_globales)
    except Exception:
        pass
    return True


class StatsGlobalesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._echecs_stats = 0
        self._pause_stats = 0

    async def cog_load(self):
        global DEMARRAGE_TS
        if DEMARRAGE_TS is None:
            DEMARRAGE_TS = time.time()
        try:
            if not self.boucle.is_running():
                self.boucle.start()
        except Exception:
            traceback.print_exc()

    def cog_unload(self):
        try:
            self.boucle.cancel()
        except Exception:
            pass

    @tasks.loop(seconds=INTERVALLE_S)
    async def boucle(self):
        etat = await actualiser(self.bot)

        if etat in ("ok", "inchangé"):
            if self._echecs_stats > 0:
                log.info("Statistiques globales : 🔁 rétabli "
                         "(après %s échec(s) de suite)", self._echecs_stats)
            self._echecs_stats = 0
            self._pause_stats = 0
            return

        self._echecs_stats += 1
        pause = min(600, 30 * 2 ** (self._echecs_stats - 1))
        self._pause_stats = pause
        log.warning("Statistiques globales : cycle en échec (%s) — "
                    "prochain essai dans %s s", etat, pause)
        try:
            await asyncio.sleep(pause)
        except asyncio.CancelledError:
            raise

    @boucle.before_loop
    async def avant_boucle(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(StatsGlobalesCog(bot))
