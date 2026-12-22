## By j6hf - notifications.py
## Pas de betises avec mon bot

import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit

import aiohttp
import discord
from discord.ext import commands, tasks

from core.stockage import NOTIFICATIONS_FILE, notifications_data, sauvegarder_json

LOGGER = logging.getLogger("mybot.notifications")
POLL_INTERVAL = 120
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
YOUTUBE_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
TWITCH_LOGIN_RE = re.compile(r"^[a-z0-9_]{3,25}$")
DEFAULT_MESSAGES = {
    "youtube": "Nouvelle vidéo de {video.author} : {video.title}\n{video.url}",
    "twitch": "{stream.author} est en live : {stream.title}\n{stream.url}",
}


def normaliser_chaine_youtube(value):
    value = str(value or "").strip()
    if YOUTUBE_CHANNEL_ID_RE.fullmatch(value):
        return value
    try:
        parsed = urlsplit(value if "://" in value else f"https://{value}")
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.hostname not in {
        "youtube.com", "www.youtube.com", "m.youtube.com"
    } or parsed.username or parsed.password:
        return None
    path = [unquote(part) for part in parsed.path.split("/") if part]
    if len(path) >= 2 and path[0] == "channel" and YOUTUBE_CHANNEL_ID_RE.fullmatch(path[1]):
        return path[1]
    return None


def normaliser_login_twitch(value):
    value = str(value or "").strip()
    if "://" in value or "/" in value:
        try:
            parsed = urlsplit(value if "://" in value else f"https://{value}")
        except ValueError:
            return None
        if parsed.scheme != "https" or parsed.hostname not in {"twitch.tv", "www.twitch.tv"}:
            return None
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) != 1:
            return None
        value = parts[0]
    value = value.casefold()
    return value if TWITCH_LOGIN_RE.fullmatch(value) else None


def _remplacer_variables(template, values):
    result = template or ""
    for key, value in values.items():
        result = result.replace(f"{{{key}}}", str(value))
    return result[:2000]


def lire_entrees_youtube(body):
    root = ET.fromstring(body)
    entries = []
    for entry in root.findall("atom:entry", ATOM_NS)[:15]:
        video_id = entry.findtext("yt:videoId", default="", namespaces=ATOM_NS)
        if not video_id:
            continue
        link = entry.find("atom:link[@rel='alternate']", ATOM_NS)
        entries.append({
            "id": video_id,
            "title": entry.findtext("atom:title", default="Nouvelle vidéo", namespaces=ATOM_NS),
            "author": entry.findtext("atom:author/atom:name", default="YouTube", namespaces=ATOM_NS),
            "url": link.get("href") if link is not None else f"https://www.youtube.com/watch?v={video_id}",
            "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        })
    return entries


def videos_youtube_non_vues(entries, last_item_id):
    if not entries or not last_item_id:
        return []
    for index, entry in enumerate(entries):
        if entry["id"] == last_item_id:
            return list(reversed(entries[:index]))
    return entries[:1]


class NotificationsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._session = None
        self._twitch_token = None
        self._twitch_token_expiration = 0
        self._warned_twitch = False

    async def cog_load(self):
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15),
            headers={"User-Agent": "MonBot/1.0"},
        )
        self.surveillance.start()

    async def cog_unload(self):
        self.surveillance.cancel()
        if self._session is not None and not self._session.closed:
            await self._session.close()

    @tasks.loop(seconds=POLL_INTERVAL)
    async def surveillance(self):
        for guild in self.bot.guilds:
            root = notifications_data.get(str(guild.id), {})
            if not isinstance(root, dict) or not root.get("active"):
                continue
            sources = root.get("sources", [])
            if not isinstance(sources, list):
                continue
            modified = False
            for source in sources:
                if not isinstance(source, dict) or not source.get("active"):
                    continue
                try:
                    if source.get("platform") == "youtube":
                        if await self._poll_youtube_source(guild, source):
                            modified = True
                        continue
                    elif source.get("platform") == "twitch":
                        source_value = source.get("source")
                        if not isinstance(source_value, str):
                            continue
                        live = await self._live_twitch(source_value)
                        if live is None or not live["id"] or live["id"] == source.get("last_item_id"):
                            continue
                        if not source.get("last_item_id"):
                            source["last_item_id"] = live["id"]
                            modified = True
                            continue
                        sent = await self._send_notification(
                            guild,
                            source,
                            live["url"],
                            live["title"],
                            live["author"],
                            "stream",
                            live.get("thumbnail"),
                        )
                    else:
                        continue
                    if sent:
                        source["last_item_id"] = live["id"]
                        modified = True
                except (
                    aiohttp.ClientError,
                    ET.ParseError,
                    KeyError,
                    ValueError,
                    discord.HTTPException,
                ) as exc:
                    LOGGER.warning(
                        "Échec de vérification des notifications %s pour le serveur %s (%s): %s",
                        source.get("id", "inconnu"),
                        guild.id,
                        type(exc).__name__,
                        exc,
                    )
            if modified:
                try:
                    sauvegarder_json(NOTIFICATIONS_FILE, notifications_data)
                except (OSError, RuntimeError, ValueError):
                    LOGGER.exception(
                        "Impossible d’enregistrer l’état des notifications du serveur %s.",
                        guild.id,
                    )

    @surveillance.before_loop
    async def avant_surveillance(self):
        await self.bot.wait_until_ready()

    async def _youtube_entries(self, channel_id):
        if not isinstance(channel_id, str) or not YOUTUBE_CHANNEL_ID_RE.fullmatch(channel_id):
            return []
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        async with self._session.get(url) as response:
            response.raise_for_status()
            body = await response.text()
        return lire_entrees_youtube(body)

    async def _poll_youtube_source(self, guild, source):
        source_value = source.get("source")
        if not isinstance(source_value, str):
            return False
        entries = await self._youtube_entries(source_value)
        if not entries:
            return False
        previous_id = source.get("last_item_id")
        if not previous_id:
            source["last_item_id"] = entries[0]["id"]
            return True

        modified = False
        for video in videos_youtube_non_vues(entries, previous_id):
            sent = await self._send_notification(
                guild,
                source,
                video["url"],
                video["title"],
                video["author"],
                "video",
                video["thumbnail"],
            )
            if not sent:
                break
            source["last_item_id"] = video["id"]
            modified = True
        return modified

    async def _get_twitch_token(self):
        client_id = os.environ.get("TWITCH_CLIENT_ID", "").strip()
        client_secret = os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            if not self._warned_twitch:
                LOGGER.warning("Les notifications Twitch sont désactivées : identifiants Twitch manquants.")
                self._warned_twitch = True
            return None
        if self._twitch_token and self._twitch_token_expiration > time.time() + 30:
            return self._twitch_token
        async with self._session.post(
            "https://id.twitch.tv/oauth2/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "client_credentials",
            },
        ) as response:
            response.raise_for_status()
            result = await response.json()
        token = result.get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("Jeton Twitch indisponible.")
        self._twitch_token = token
        self._twitch_token_expiration = time.time() + int(result.get("expires_in", 3600))
        return token

    async def _live_twitch(self, login):
        if not isinstance(login, str) or not TWITCH_LOGIN_RE.fullmatch(login):
            return None
        token = await self._get_twitch_token()
        if token is None:
            return None
        client_id = os.environ["TWITCH_CLIENT_ID"].strip()
        async with self._session.get(
            "https://api.twitch.tv/helix/streams",
            params={"user_login": login},
            headers={"Client-ID": client_id, "Authorization": f"Bearer {token}"},
        ) as response:
            if response.status == 401:
                self._twitch_token = None
                self._twitch_token_expiration = 0
            response.raise_for_status()
            result = await response.json()
        stream = next(iter(result.get("data") or []), None)
        if not isinstance(stream, dict):
            return None
        return {
            "id": str(stream.get("id") or ""),
            "title": str(stream.get("title") or "En direct"),
            "author": str(stream.get("user_name") or login),
            "url": f"https://www.twitch.tv/{login}",
            "thumbnail": str(stream.get("thumbnail_url") or "").replace("{width}", "1280").replace("{height}", "720"),
        }

    async def _send_notification(self, guild, source, url, title, author, prefix, thumbnail=None):
        try:
            channel_id = int(source.get("channel_id") or 0)
        except (TypeError, ValueError):
            return False
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel) or guild.me is None:
            return False
        template = source.get("message") or DEFAULT_MESSAGES[source["platform"]]
        rendered = _remplacer_variables(
            template,
            {
                f"{prefix}.title": title,
                f"{prefix}.author": author,
                f"{prefix}.url": url,
            },
        )
        if not rendered.strip():
            rendered = url
        embed = None
        content = rendered
        if source.get("use_embed"):
            embed = discord.Embed(
                title=f"{author} — {title}"[:256],
                url=url,
                colour=discord.Colour.from_str("#6C5CE7"),
                description=rendered[:4096] or None,
            )
            if thumbnail:
                embed.set_image(url=thumbnail)
            content = None
        permissions = channel.permissions_for(guild.me)
        if not permissions.send_messages or (embed is not None and not permissions.embed_links):
            return False
        send_options = {"allowed_mentions": discord.AllowedMentions.none()}
        if content:
            send_options["content"] = content
        if embed is not None:
            send_options["embed"] = embed
        await channel.send(**send_options)
        return True


async def setup(bot):
    await bot.add_cog(NotificationsCog(bot))
