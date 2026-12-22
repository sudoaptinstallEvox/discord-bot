## By j6hf - validation.py
## Pas de betises avec mon bot

import re
import secrets

import discord
from aiohttp import web


class Validation:
    @staticmethod
    def _channel_id(guild, value, channel_type=discord.TextChannel):
        if value in (None, ""):
            return None
        if isinstance(value, bool):
            raise web.HTTPBadRequest(text="Identifiant de salon invalide.")
        try:
            channel_id = int(str(value))
        except (TypeError, ValueError):
            raise web.HTTPBadRequest(text="Identifiant de salon invalide.") from None
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, channel_type):
            raise web.HTTPBadRequest(text="Le salon choisi n’existe pas ou n’est pas du bon type.")
        return channel_id

    @staticmethod
    def _webhook_url(value):
        if not isinstance(value, str):
            raise web.HTTPBadRequest(text="URL de webhook Discord invalide.")
        value = value.strip()
        if not re.fullmatch(
            r"https://(?:(?:canary|ptb)\.)?(?:discord\.com|discordapp\.com)/api/webhooks/\d+/[\w.-]+/?",
            value,
            re.IGNORECASE,
        ):
            raise web.HTTPBadRequest(text="URL de webhook Discord invalide.")
        return value

    @staticmethod
    def _role_ids(guild, values, *, assignable=False):
        if not isinstance(values, list) or len(values) > 25:
            raise web.HTTPBadRequest(text="La liste de rôles est invalide.")
        role_ids = []
        for value in values:
            if isinstance(value, bool):
                raise web.HTTPBadRequest(text="Identifiant de rôle invalide.")
            try:
                role_id = int(str(value))
            except (TypeError, ValueError):
                raise web.HTTPBadRequest(text="Identifiant de rôle invalide.") from None
            role = guild.get_role(role_id)
            if role is None or role.is_default() or (assignable and not role.is_assignable()):
                raise web.HTTPBadRequest(text="Un rôle choisi est invalide ou non attribuable.")
            if role_id not in role_ids:
                role_ids.append(role_id)
        return role_ids

    @classmethod
    def _channel_ids(cls, guild, values):
        if not isinstance(values, list) or len(values) > 25:
            raise web.HTTPBadRequest(text="La liste de salons est invalide.")
        channel_ids = []
        for value in values:
            channel_id = cls._channel_id(guild, value)
            if channel_id is not None and channel_id not in channel_ids:
                channel_ids.append(channel_id)
        return channel_ids

    @staticmethod
    def _voice_channel_ids(guild, values):
        if not isinstance(values, list) or len(values) > 50:
            raise web.HTTPBadRequest(text="La liste de salons vocaux est invalide.")
        channel_ids = []
        for value in values:
            if isinstance(value, bool):
                raise web.HTTPBadRequest(text="Identifiant de salon vocal invalide.")
            try:
                channel_id = int(str(value))
            except (TypeError, ValueError):
                raise web.HTTPBadRequest(text="Identifiant de salon vocal invalide.") from None
            channel = guild.get_channel(channel_id)
            if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
                raise web.HTTPBadRequest(
                    text="Un salon vocal choisi est invalide ou n’appartient pas à ce serveur."
                )
            if channel_id not in channel_ids:
                channel_ids.append(channel_id)
        return channel_ids

    @staticmethod
    def _boolean(value, label):
        if not isinstance(value, bool):
            raise web.HTTPBadRequest(text=f"Le réglage « {label} » doit être activé ou désactivé.")
        return value

    @staticmethod
    def _integer(value, label, minimum, maximum):
        if isinstance(value, bool):
            raise web.HTTPBadRequest(text=f"Valeur invalide pour « {label} ».")
        try:
            parsed = int(value)
        except (TypeError, ValueError, OverflowError):
            raise web.HTTPBadRequest(text=f"Valeur invalide pour « {label} ».") from None
        if not minimum <= parsed <= maximum:
            raise web.HTTPBadRequest(
                text=f"« {label} » doit être compris entre {minimum} et {maximum}."
            )
        return parsed

    @staticmethod
    def _text(value, label, maximum):
        if not isinstance(value, str) or len(value) > maximum:
            raise web.HTTPBadRequest(text=f"Texte invalide pour « {label} ».")
        return value

    @staticmethod
    def _hex_color(value, message):
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise web.HTTPBadRequest(text=message)
        return value

    @staticmethod
    def _user_ids(values, maximum, label):
        if not isinstance(values, list) or len(values) > maximum:
            raise web.HTTPBadRequest(text=f"La liste « {label} » est invalide.")
        user_ids = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise web.HTTPBadRequest(text=f"Identifiant invalide dans « {label} ».")
            user_id = str(value).strip()
            if (
                not user_id.isascii()
                or not user_id.isdecimal()
                or not 0 < len(user_id) <= 20
                or int(user_id) == 0
            ):
                raise web.HTTPBadRequest(text=f"Identifiant invalide dans « {label} ».")
            if user_id not in user_ids:
                user_ids.append(user_id)
        return user_ids

    @staticmethod
    def _limite_messages_enregistres(guild_id):
        from cogs.premium import limite_messages_enregistres

        return limite_messages_enregistres(guild_id)

    @classmethod
    def _ticket_emoji(cls, guild, value):
        value = cls._text(value, "emoji", 80).strip()
        if not value:
            return None
        server_emojis = [
            item
            for item in getattr(guild, "emojis", ())
            if getattr(item, "available", True)
        ]
        short_name = re.fullmatch(r":([A-Za-z0-9_]{2,32}):", value)
        if short_name:
            matches = [
                item for item in server_emojis
                if item.name == short_name.group(1)
            ]
            if len(matches) != 1:
                raise web.HTTPBadRequest(
                    text="Choisis un emoji personnalisé disponible sur ce serveur."
                )
            server_emoji = matches[0]
            return str(discord.PartialEmoji(
                name=server_emoji.name,
                id=server_emoji.id,
                animated=bool(getattr(server_emoji, "animated", False)),
            ))
        emoji = discord.PartialEmoji.from_str(value)
        if emoji.id:
            available_emojis = {
                item.id: item
                for item in server_emojis
            }
            server_emoji = available_emojis.get(emoji.id)
            if server_emoji is None:
                raise web.HTTPBadRequest(
                    text="Choisis un emoji personnalisé disponible sur ce serveur."
                )
            return str(discord.PartialEmoji(
                name=server_emoji.name,
                id=server_emoji.id,
                animated=bool(getattr(server_emoji, "animated", False)),
            ))
        from cogs.tickets import _est_nom_emoji_unicode, _normaliser_unicode_nom

        if not _est_nom_emoji_unicode(emoji.name):
            raise web.HTTPBadRequest(text="Choisis un emoji valide.")
        normalized = _normaliser_unicode_nom(emoji.name)
        if not normalized or not _est_nom_emoji_unicode(normalized):
            raise web.HTTPBadRequest(text="Choisis un emoji valide.")
        return str(discord.PartialEmoji(name=normalized))

    @classmethod
    def _panel_emoji(cls, guild, value):
        value = (value or "").strip()
        if not value:
            return ""
        try:
            return cls._ticket_emoji(guild, value) or ""
        except web.HTTPBadRequest:
            pass
        from core import ui
        emoji = ui.emoji_composant(value)
        return str(emoji) if emoji is not None else ""

    @classmethod
    def _voice_channel_id(cls, guild, value):
        if value in (None, "", []):
            raise web.HTTPBadRequest(text="Choisis le salon vocal.")
        ids = cls._voice_channel_ids(guild, [value])
        if not ids:
            raise web.HTTPBadRequest(text="Choisis le salon vocal.")
        return ids[0]

    @classmethod
    def _url(cls, value, label):
        text = cls._text(value, label, 500).strip()
        if not text:
            return ""
        if not re.fullmatch(r"https?://[^\s<>@]+", text, re.IGNORECASE):
            raise web.HTTPBadRequest(text=f"Adresse invalide pour « {label} ».")
        return text

    def _optional_role(self, guild, value, *, assignable=False):
        if value in (None, "", []):
            return None
        roles = self._role_ids(guild, [value], assignable=assignable)
        return roles[0] if roles else None

    def _parse_articles_magasin(self, guild, raw_articles):
        if not isinstance(raw_articles, list) or len(raw_articles) > 25:
            raise web.HTTPBadRequest(text="Configure au maximum 25 articles.")
        normalized = []
        seen_ids = set()
        for article in raw_articles:
            if not isinstance(article, dict):
                raise web.HTTPBadRequest(text="Article de magasin invalide.")
            article_id = str(article.get("id") or "").strip()
            if not article_id:
                article_id = secrets.token_hex(4)
            if not re.fullmatch(r"[a-f0-9]{8,20}", article_id):
                raise web.HTTPBadRequest(text="Identifiant d’article invalide.")
            if article_id in seen_ids:
                raise web.HTTPBadRequest(text="Les identifiants d’articles doivent être uniques.")
            seen_ids.add(article_id)
            nom = self._text(article.get("nom"), "nom de l’article", 80).strip()
            if not nom:
                raise web.HTTPBadRequest(text="Chaque article doit avoir un nom.")
            description = self._text(
                article.get("description", ""), "description de l’article", 250
            ).strip()
            emoji = self._text(article.get("emoji", ""), "emoji de l’article", 40).strip()
            prix = self._integer(
                article.get("prix"), "prix de l’article", 1, 1_000_000_000
            )
            stock_infini = self._boolean(
                article.get("stock_infini", False), "stock infini"
            )
            stock = self._integer(
                article.get("stock"), "stock de l’article", 0, 99
            )
            recompense = article.get("recompense")
            if recompense not in ("xp", "pieces", "role"):
                raise web.HTTPBadRequest(text="Récompense d’article invalide.")
            valeur = 0
            role_id = ""
            if recompense in {"xp", "pieces"}:
                valeur = self._integer(
                    article.get("valeur"), "valeur de la récompense", 1, 1_000_000_000
                )
            else:
                raw_role = article.get("role_id")
                roles = self._role_ids(
                    guild,
                    [] if raw_role in (None, "") else [raw_role],
                    assignable=True,
                )
                if not roles:
                    raise web.HTTPBadRequest(
                        text="Choisis un rôle attribuable pour cet article."
                    )
                role_id = str(roles[0])
            normalized.append({
                "id": article_id,
                "nom": nom,
                "description": description,
                "emoji": emoji,
                "prix": prix,
                "stock": stock,
                "stock_infini": stock_infini,
                "recompense": recompense,
                "valeur": valeur,
                "role_id": role_id,
            })
        return normalized
