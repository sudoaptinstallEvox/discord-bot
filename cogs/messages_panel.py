## By j6hf - messages_panel.py
## Pas de betises avec mon bot

import re

import discord
from discord.ext import commands

from core import ui
from core.stockage import messages_panel_data

ACTION_TYPES = {"add_role", "remove_role", "toggle_role", "reply", "link"}
BUTTON_STYLES = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


def _item_config(guild_id, item_id):
    root = messages_panel_data.get(str(guild_id), {})
    items = root.get("items", []) if isinstance(root, dict) else []
    return next((item for item in items if isinstance(item, dict) and item.get("id") == item_id), None)


def button_actions(config):
    if not isinstance(config, dict):
        return []
    raw = config.get("actions")
    if not isinstance(raw, list):
        action = config.get("action")
        if action in {"add_role", "remove_role", "toggle_role"}:
            raw = [{"type": action, "role_id": config.get("role_id") or ""}]
        elif action == "link":
            raw = [{"type": "link", "url": config.get("url") or ""}]
        elif action == "reply":
            raw = [{"type": "reply", "text": config.get("text") or ""}]
        else:
            raw = []
    actions = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        typ = entry.get("type") or entry.get("action")
        if typ in {"add_role", "remove_role", "toggle_role"}:
            try:
                role_id = int(entry.get("role_id") or 0)
            except (TypeError, ValueError):
                role_id = 0
            if role_id > 0:
                actions.append({"type": typ, "role_id": str(role_id)})
        elif typ == "reply":
            text = str(entry.get("text") or "").strip()
            if text:
                actions.append({"type": "reply", "text": text[:2000]})
        elif typ == "link":
            url = str(entry.get("url") or "").strip()
            if url:
                actions.append({"type": "link", "url": url})
    return actions[:10]


def button_is_link(config):
    actions = button_actions(config)
    return len(actions) == 1 and actions[0].get("type") == "link"


def panel_has_interactive_buttons(item):
    if not isinstance(item, dict):
        return False
    for button in item.get("buttons", []) or []:
        if not isinstance(button, dict):
            continue
        if any(action.get("type") != "link" for action in button_actions(button)):
            return True
    return False


class MessagePanelButton(discord.ui.Button):
    def __init__(self, guild_id, item, index, config, guild=None):
        self.guild_id = int(guild_id)
        self.item_id = item["id"]
        self.config = config
        self.actions = button_actions(config)
        link = len(self.actions) == 1 and self.actions[0].get("type") == "link"
        style = (
            discord.ButtonStyle.link
            if link
            else BUTTON_STYLES.get(config.get("style"), discord.ButtonStyle.primary)
        )
        super().__init__(
            label=str(config.get("label") or "Action")[:80],
            emoji=ui.emoji_composant(config.get("emoji"), guild),
            style=style,
            url=self.actions[0]["url"] if link else None,
            custom_id=None if link else f"pm:{self.guild_id}:{self.item_id}:{index}",
        )

    async def callback(self, interaction):
        if interaction.guild_id != self.guild_id:
            await interaction.response.send_message(
                "Ce bouton ne correspond pas à ce serveur.", ephemeral=True
            )
            return
        item = _item_config(self.guild_id, self.item_id)
        if item is None or interaction.message.id not in item.get("published_message_ids", []):
            await interaction.response.send_message(
                "Ce panneau n’est plus disponible.", ephemeral=True
            )
            return
        actions = button_actions(self.config)
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        member = interaction.user
        bot_member = guild.me
        resultats = []
        messages_prives = []
        for action in actions:
            typ = action.get("type")
            if typ == "reply":
                text = str(action.get("text") or "").strip()
                if text:
                    messages_prives.append(text)
                continue
            if typ not in {"add_role", "remove_role", "toggle_role"}:
                continue
            try:
                role = guild.get_role(int(action.get("role_id") or 0))
            except (TypeError, ValueError):
                role = None
            if role is None or bot_member is None or not role.is_assignable():
                resultats.append("Un rôle configuré n’est plus attribuable.")
                continue
            try:
                possede = role in member.roles
                if typ == "add_role":
                    if possede:
                        resultats.append(f"Tu as déjà le rôle {role.mention}.")
                        continue
                    await member.add_roles(role, reason="Bouton de rôle MonBot")
                    resultats.append(f"Le rôle {role.mention} t’a été ajouté.")
                elif typ == "remove_role":
                    if not possede:
                        resultats.append(f"Tu n’as pas le rôle {role.mention}.")
                        continue
                    await member.remove_roles(role, reason="Bouton de rôle MonBot")
                    resultats.append(f"Le rôle {role.mention} t’a été retiré.")
                elif possede:
                    await member.remove_roles(role, reason="Bouton de rôle MonBot")
                    resultats.append(f"Le rôle {role.mention} t’a été retiré.")
                else:
                    await member.add_roles(role, reason="Bouton de rôle MonBot")
                    resultats.append(f"Le rôle {role.mention} t’a été ajouté.")
            except discord.Forbidden:
                resultats.append(f"Je ne peux pas modifier le rôle {role.mention}.")
            except discord.HTTPException:
                resultats.append(f"Discord n’a pas pu modifier le rôle {role.mention}.")
        lignes = [texte for texte in messages_prives if texte] + resultats
        contenu = "\n".join(lignes).strip() or "Action effectuée."
        if len(contenu) > 2000:
            contenu = contenu[:1990] + "…"
        try:
            await interaction.followup.send(
                contenu,
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            pass


class MessagePanelView(discord.ui.View):
    def __init__(self, guild_id, item, include_links=True, guild=None):
        super().__init__(timeout=None)
        for index, config in enumerate(item.get("buttons", [])[:5]):
            if not isinstance(config, dict):
                continue
            actions = button_actions(config)
            if not actions:
                continue
            if len(actions) == 1 and actions[0].get("type") == "link" and not include_links:
                continue
            self.add_item(MessagePanelButton(guild_id, item, index, config, guild))


def appliquer_placeholders(texte, guild=None, member=None, bot=None):
    if not isinstance(texte, str) or not texte:
        return texte
    nom = getattr(member, "display_name", "") or getattr(member, "name", "") or ""
    pseudo = getattr(member, "name", "") or nom
    mention = getattr(member, "mention", "") or nom
    serveur = getattr(guild, "name", "") or ""
    membres = getattr(guild, "member_count", None)
    membres = str(membres) if membres is not None else ""
    nom_bot = (
        getattr(bot, "display_name", "")
        or getattr(bot, "name", "")
        or "MonBot"
    )
    valeurs = {
        "{user}": mention,
        "{user.mention}": mention,
        "{membre}": mention,
        "{mention}": mention,
        "{user.name}": nom,
        "{member}": nom,
        "{pseudo}": nom,
        "{user.username}": pseudo,
        "{utilisateur}": pseudo,
        "{server}": serveur,
        "{server.name}": serveur,
        "{serveur}": serveur,
        "{member_count}": membres,
        "{member.count}": membres,
        "{members}": membres,
        "{nombre_membres}": membres,
        "{bot}": nom_bot,
    }
    resultat = texte
    for cle, valeur in valeurs.items():
        resultat = resultat.replace(cle, str(valeur))
    return resultat


def build_payload(guild_id, item, guild=None, member=None, bot=None):
    content = appliquer_placeholders(
        str(item.get("content") or ""), guild=guild, member=member, bot=bot
    )[:2000]
    view = MessagePanelView(guild_id, item, guild=guild) if item.get("buttons") else None
    if view is not None and not view.children:
        view = None
    embed = None
    if item.get("mode") == "embed":
        data = item.get("embed") or {}
        title = appliquer_placeholders(
            str(data.get("title") or ""), guild=guild, member=member, bot=bot
        )[:256]
        description = appliquer_placeholders(
            str(data.get("description") or ""), guild=guild, member=member, bot=bot
        )[:4000]
        footer = appliquer_placeholders(
            str(data.get("footer") or ""), guild=guild, member=member, bot=bot
        )[:2048]
        image = str(data.get("image") or "").strip()[:2048]
        thumbnail = str(data.get("thumbnail") or "").strip()[:2048]
        if title or description or footer or image or thumbnail:
            color_text = data.get("color", "#54BFAE")
            color = (
                int(color_text.removeprefix("#"), 16)
                if re.fullmatch(r"#[0-9a-fA-F]{6}", str(color_text))
                else 0x54BFAE
            )
            embed = discord.Embed(title=title or None, description=description or None, colour=color)
            if footer:
                embed.set_footer(text=footer)
            if image.startswith(("https://", "http://")):
                embed.set_image(url=image)
            if thumbnail.startswith(("https://", "http://")):
                embed.set_thumbnail(url=thumbnail)
    return {
        "content": content or None,
        "embed": embed,
        "view": view,
        "allowed_mentions": discord.AllowedMentions.none(),
    }


class MessagesPanel(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        for guild_id, root in messages_panel_data.items():
            for item in (root.get("items", []) if isinstance(root, dict) else []):
                if not isinstance(item, dict) or not panel_has_interactive_buttons(item):
                    continue
                guild = None
                try:
                    guild = self.bot.get_guild(int(guild_id))
                except (TypeError, ValueError):
                    guild = None
                view = MessagePanelView(guild_id, item, include_links=False, guild=guild)
                if not view.children:
                    continue
                for message_id in item.get("published_message_ids", [])[-30:]:
                    try:
                        self.bot.add_view(view, message_id=int(message_id))
                    except (TypeError, ValueError, discord.ClientException):
                        continue


async def setup(bot):
    await bot.add_cog(MessagesPanel(bot))
