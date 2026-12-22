## By j6hf - instantane_sauvegarde.py
## Pas de betises avec mon bot

import base64

import discord

SNAPSHOT_VERSION = 2
MAX_ICON_BYTES = 8 * 1024 * 1024
MAX_ASSET_BYTES = 8 * 1024 * 1024


def _snapshot_roles(guild: discord.Guild):

    roles = []
    permissions = {}

    for role in guild.roles:
        roles.append({
            "id": role.id,
            "name": role.name,
            "color": role.colour.value,
            "hoist": role.hoist,
            "mentionable": role.mentionable,
            "position": role.position,
            "managed": role.managed,
            "is_default": role.is_default(),
        })
        permissions[str(role.id)] = role.permissions.value

    return roles, permissions


def _snapshot_categories(guild: discord.Guild):

    return [
        {
            "id": cat.id,
            "name": cat.name,
            "position": cat.position,
            "nsfw": cat.nsfw,
        }
        for cat in guild.categories
    ]


def _snapshot_channels(guild: discord.Guild):

    salons = []

    for ch in guild.channels:

        base = {
            "id": ch.id,
            "name": ch.name,
            "category_id": ch.category_id,
            "position": ch.position,
        }

        if isinstance(ch, discord.TextChannel):
            base.update({
                "type": "news" if ch.is_news() else "text",
                "topic": ch.topic,
                "nsfw": ch.nsfw,
                "slowmode_delay": ch.slowmode_delay,
                "default_auto_archive_duration": ch.default_auto_archive_duration,
            })

        elif isinstance(ch, discord.VoiceChannel):
            base.update({
                "type": "voice",
                "bitrate": ch.bitrate,
                "user_limit": ch.user_limit,
                "rtc_region": ch.rtc_region,
            })

        elif isinstance(ch, discord.StageChannel):
            base.update({
                "type": "stage",
                "bitrate": ch.bitrate,
                "user_limit": ch.user_limit,
                "rtc_region": ch.rtc_region,
            })

        elif isinstance(ch, discord.ForumChannel):
            base.update({
                "type": "forum",
                "topic": ch.topic,
                "nsfw": ch.nsfw,
                "slowmode_delay": ch.slowmode_delay,
                "default_auto_archive_duration": ch.default_auto_archive_duration,
            })

        else:
            continue

        salons.append(base)

    return salons


def _snapshot_overwrites(guild: discord.Guild):
    resultat = {}

    for ch in guild.channels:

        if isinstance(ch, (discord.Thread,)):
            continue

        liste = []

        for cible, overwrite in ch.overwrites.items():

            allow, deny = overwrite.pair()

            liste.append({
                "target_type": "role" if isinstance(cible, discord.Role) else "member",
                "target_id": cible.id,
                "target_name": getattr(cible, "name", None),
                "allow": allow.value,
                "deny": deny.value,
            })

        if liste:
            resultat[str(ch.id)] = liste

    return resultat


async def _snapshot_emojis(guild: discord.Guild):
    resultat = []
    for emoji in guild.emojis:
        try:
            contenu = await emoji.read()
        except Exception:
            continue
        if not contenu or len(contenu) > MAX_ASSET_BYTES:
            continue
        roles = []
        for role in getattr(emoji, "roles", ()) or ():
            if role.id != guild.id:
                roles.append(role.id)
        resultat.append({
            "id": emoji.id,
            "name": emoji.name,
            "animated": bool(emoji.animated),
            "roles": roles,
            "data": base64.b64encode(contenu).decode("ascii"),
        })
    return resultat


async def _snapshot_stickers(guild: discord.Guild):
    resultat = []
    for sticker in guild.stickers:
        try:
            contenu = await sticker.read()
        except Exception:
            continue
        if not contenu or len(contenu) > MAX_ASSET_BYTES:
            continue
        emoji = getattr(sticker, "emoji", None)
        resultat.append({
            "id": sticker.id,
            "name": sticker.name,
            "description": getattr(sticker, "description", "") or "",
            "emoji": str(emoji) if emoji else "",
            "format": int(getattr(getattr(sticker, "format", None), "value", 1) or 1),
            "data": base64.b64encode(contenu).decode("ascii"),
        })
    return resultat


async def _snapshot_soundboard(guild: discord.Guild):
    resultat = []
    for sound in getattr(guild, "soundboard_sounds", ()) or ():
        try:
            contenu = await sound.read()
        except Exception:
            continue
        if not contenu or len(contenu) > MAX_ASSET_BYTES:
            continue
        emoji = getattr(sound, "emoji", None)
        resultat.append({
            "id": sound.id,
            "name": sound.name,
            "volume": float(getattr(sound, "volume", 1) or 1),
            "emoji": str(emoji) if emoji else "",
            "data": base64.b64encode(contenu).decode("ascii"),
        })
    return resultat


async def creer_snapshot(guild: discord.Guild, progression=None) -> tuple:
    total = 8

    async def signale(i, nom, traites, total_items):
        if progression is not None:
            try:
                await progression(i, total, nom, traites, total_items)
            except Exception:
                pass

    await signale(0, "Préparation de la sauvegarde…", 0, total)

    roles, role_permissions = _snapshot_roles(guild)
    await signale(1, "Sauvegarde des rôles et de leurs paramètres…",
                  len(roles), max(len(roles), 1))

    categories = _snapshot_categories(guild)
    await signale(2, "Sauvegarde des catégories…",
                  len(categories), max(len(categories), 1))

    channels = _snapshot_channels(guild)
    ignores = max(len(getattr(guild, "channels", []) or []) - len(channels), 0)
    await signale(3, "Sauvegarde des salons (textuels et vocaux)…",
                  len(channels), max(len(channels), 1))

    overwrites = _snapshot_overwrites(guild)
    total_over = sum(len(v) for v in overwrites.values())
    await signale(4, "Sauvegarde des permissions…",
                  total_over, max(total_over, 1))

    emojis = await _snapshot_emojis(guild)
    await signale(5, "Sauvegarde des émojis…",
                  len(emojis), max(len(emojis), 1))

    stickers = await _snapshot_stickers(guild)
    await signale(6, "Sauvegarde des stickers…",
                  len(stickers), max(len(stickers), 1))

    soundboard = await _snapshot_soundboard(guild)
    await signale(7, "Sauvegarde des effets sonores…",
                  len(soundboard), max(len(soundboard), 1))

    icone = None
    try:
        if guild.icon is not None:
            contenu_icone = await guild.icon.with_size(512).with_static_format("png").read()
            if 0 < len(contenu_icone) <= MAX_ICON_BYTES:
                icone = base64.b64encode(contenu_icone).decode("ascii")
    except Exception:
        icone = None

    retour = {
        "version": SNAPSHOT_VERSION,
        "guild_name": guild.name,
        "roles": roles,
        "role_permissions": role_permissions,
        "categories": categories,
        "channels": channels,
        "channel_permissions": overwrites,
    }
    await signale(8, "Sauvegarde de la photo de profil…", 1, 1)
    retour["emojis"] = emojis
    retour["stickers"] = stickers
    retour["soundboard"] = soundboard
    if icone is not None:
        retour["icon"] = icone

    return retour, ignores


def resume_snapshot(data: dict) -> dict:
    return {
        "roles": len([r for r in data.get("roles", []) if not r.get("is_default")]),
        "categories": len(data.get("categories", [])),
        "salons": len(data.get("channels", [])),
        "overwrites": sum(len(v) for v in data.get("channel_permissions", {}).values()),
        "emojis": len(data.get("emojis", []) or []),
        "stickers": len(data.get("stickers", []) or []),
        "soundboard": len(data.get("soundboard", []) or []),
    }
