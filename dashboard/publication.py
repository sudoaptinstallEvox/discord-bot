## By j6hf - publication.py
## Pas de betises avec mon bot

import asyncio
import io
import json

import discord
from aiohttp import web

from dashboard import persistance
from dashboard.constantes import LOGGER
from dashboard.droits import journaliser, verifier_salon_acteur

NOM_WEBHOOK = "MonBot · Panel"
TAILLE_MAX_MESSAGE = 64 * 1024


def _refuser(message):
    raise web.HTTPBadRequest(text=message)


class Publication:
    async def _lire_formulaire_webhook(self, request):
        self._verifier_taille_formulaire(request)
        payload, image = None, None
        try:
            async for part in await request.multipart():
                filename = getattr(part, "filename", None)
                if part.name == "payload" and payload is None and not filename:
                    payload = await self._lire_partie(part, TAILLE_MAX_MESSAGE)
                elif part.name == "image" and image is None and filename:
                    image = await self._lire_partie(part, self.MAX_ARRIVAL_IMAGE_UPLOAD)
                else:
                    _refuser("Le formulaire contient des champs inattendus.")
        except (AssertionError, ValueError) as exc:
            raise web.HTTPBadRequest(text="Formulaire de webhook invalide.") from exc
        if payload is None:
            _refuser("Configuration du message manquante.")
        if image == b"":
            _refuser("Le fichier image est vide.")
        try:
            payload = json.loads(payload)
        except ValueError as exc:
            raise web.HTTPBadRequest(text="Configuration du message invalide.") from exc
        if not isinstance(payload, dict) or set(payload) != {
            "destination", "channel_id", "webhook_url", "content", "embed"
        }:
            _refuser("Configuration du message invalide.")
        return payload, image

    def _parse_embed_webhook(self, value):
        if not isinstance(value, dict) or set(value) != {"title", "description", "color", "footer"}:
            _refuser("Réglages d’embed invalides.")
        return {
            "title": self._text(value["title"], "titre", 256).strip(),
            "description": self._text(value["description"], "description", 4000).strip(),
            "footer": self._text(value["footer"], "pied de page", 2048).strip(),
            "color": int(self._hex_color(value["color"], "Couleur d’embed invalide.")[1:], 16),
        }

    async def _webhook_du_salon(self, request, guild, value):
        channel_id = self._channel_id(guild, value, discord.TextChannel)
        if channel_id is None:
            _refuser("Choisis un salon textuel de destination.")
        channel = guild.get_channel(channel_id)
        verifier_salon_acteur(request, channel)
        if guild.me is None:
            raise web.HTTPServiceUnavailable(text="L’état du bot sur ce serveur est indisponible.")
        if not channel.permissions_for(guild.me).manage_webhooks:
            raise web.HTTPForbidden(
                text="Le bot doit pouvoir gérer les webhooks dans le salon choisi."
            )
        bot_id = getattr(self.bot.user, "id", None)
        try:
            for webhook in await channel.webhooks():
                if webhook.name == NOM_WEBHOOK and webhook.token and webhook.user_id == bot_id:
                    return webhook
            return await channel.create_webhook(
                name=NOM_WEBHOOK, reason="Envoi depuis le panel MonBot"
            )
        except discord.HTTPException:
            raise web.HTTPBadGateway(
                text="Impossible de préparer le webhook dans ce salon."
            ) from None

    async def _webhook_par_url(self, request, guild, value):
        webhook = discord.Webhook.from_url(self._webhook_url(value), client=self.bot)
        try:
            informations = await webhook.fetch()
        except (discord.HTTPException, ValueError):
            raise web.HTTPBadRequest(
                text="Le webhook Discord est invalide ou inaccessible."
            ) from None
        if informations.guild_id != guild.id:
            raise web.HTTPForbidden(text="Le webhook doit appartenir au serveur sélectionné.")
        channel_id = getattr(informations, "channel_id", None)
        if channel_id is not None:
            verifier_salon_acteur(request, guild.get_channel(channel_id))
        return webhook

    async def _send_webhook_message(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        payload, image = await self._lire_formulaire_webhook(request)
        content = self._text(payload["content"], "message", 2000).strip()
        reglages = self._parse_embed_webhook(payload["embed"])
        avec_texte = any(reglages[cle] for cle in ("title", "description", "footer"))
        if not content and not avec_texte and not image:
            _refuser("Ajoute du texte, un embed ou une image.")

        if payload["destination"] == "channel":
            webhook = await self._webhook_du_salon(request, guild, payload["channel_id"])
        elif payload["destination"] == "url":
            webhook = await self._webhook_par_url(request, guild, payload["webhook_url"])
        else:
            _refuser("Destination de webhook invalide.")

        options = {
            "content": content or None,
            "allowed_mentions": discord.AllowedMentions.none(),
            "wait": True,
        }
        if avec_texte or image:
            embed = discord.Embed(
                title=reglages["title"] or None,
                description=reglages["description"] or None,
                colour=reglages["color"],
            )
            if reglages["footer"]:
                embed.set_footer(text=reglages["footer"])
            if image:
                optimisee = await asyncio.to_thread(self._optimiser_image_arrivee, image)
                options["file"] = discord.File(io.BytesIO(optimisee), filename="webhook-image.webp")
                embed.set_image(url="attachment://webhook-image.webp")
            options["embed"] = embed
        try:
            await webhook.send(**options)
        except discord.HTTPException:
            raise web.HTTPBadGateway(text="Discord n’a pas pu envoyer ce message.") from None
        journaliser(guild.id, session["user"]["id"], "dashboard", "message envoyé par webhook")
        return web.json_response({"ok": True, "csrf": session["csrf"]})

    async def _publish_message(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        from cogs.messages_panel import (
            MessagePanelView,
            build_payload,
            panel_has_interactive_buttons,
        )
        from core.stockage import MESSAGES_PANEL_FILE, messages_panel_data

        panel_id = request.match_info.get("panel_id", "")
        racine = messages_panel_data.get(str(guild.id))
        items = racine.get("items") if isinstance(racine, dict) else None
        item = next(
            (
                entry for entry in (items if isinstance(items, list) else [])
                if isinstance(entry, dict) and entry.get("id") == panel_id
            ),
            None,
        )
        if item is None:
            raise web.HTTPNotFound(text="Panneau de message introuvable.")
        channel = self._salon_de_publication(
            request, guild, item.get("channel_id"), "Le salon de destination n’existe plus."
        )
        permissions = channel.permissions_for(guild.me)
        if item.get("mode") == "embed" and not permissions.embed_links:
            raise web.HTTPForbidden(text="Le bot doit pouvoir intégrer des liens dans ce salon.")
        try:
            message = await channel.send(
                **build_payload(guild.id, item, guild=guild, bot=self.bot)
            )
        except discord.HTTPException as exc:
            raise web.HTTPBadRequest(text="Discord n’a pas pu publier ce message.") from exc
        publies = item.get("published_message_ids")
        item["published_message_ids"] = [
            *(publies if isinstance(publies, list) else []), message.id
        ][-30:]
        persistance.sauvegarder_json(MESSAGES_PANEL_FILE, messages_panel_data)
        if panel_has_interactive_buttons(item):
            view = MessagePanelView(guild.id, item, include_links=False)
            if view.children:
                self.bot.add_view(view, message_id=message.id)
        journaliser(guild.id, session["user"]["id"], "dashboard", f"message publié {panel_id}")
        return web.json_response({"message_id": str(message.id), "csrf": session["csrf"]})

    @staticmethod
    def _salon_de_publication(request, guild, value, message):
        try:
            channel = guild.get_channel(int(value or 0))
        except (TypeError, ValueError):
            channel = None
        if not isinstance(channel, discord.TextChannel):
            _refuser(message)
        verifier_salon_acteur(request, channel)
        if guild.me is None:
            raise web.HTTPServiceUnavailable(text="L’état du bot sur ce serveur est indisponible.")
        permissions = channel.permissions_for(guild.me)
        if not permissions.view_channel or not permissions.send_messages:
            raise web.HTTPForbidden(text="Le bot ne peut pas écrire dans le salon choisi.")
        return channel

    async def _publish_ticket_panel(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        from cogs.tickets import (
            build_ticket_panel_view,
            build_ticket_public_image_file,
            emoji_pour_raison,
            envoyer_panel_ticket,
            get_ticket_conf,
            raisons_normalisees,
        )
        from core.stockage import ticket_config

        root = ticket_config.get(str(guild.id))
        root = root if isinstance(root, dict) else {}
        channel = self._salon_de_publication(
            request,
            guild,
            root.get("panel_salon_id"),
            "Choisis un salon pour publier le panneau de tickets.",
        )
        config = get_ticket_conf(guild.id, 1)
        raisons_normalisees(config)
        raisons = [raison for raison in config["raisons"] if raison.get("actif", True)]
        if not root.get("actif", True) or not config.get("actif", True):
            _refuser("Active le système et le panneau de tickets avant de le publier.")
        if not raisons:
            _refuser("Ajoute au moins un motif actif avant de publier le panneau.")
        permissions = channel.permissions_for(guild.me)
        if config.get("mode_affichage", "embed") != "contenu" and not permissions.embed_links:
            raise web.HTTPForbidden(text="Le bot doit pouvoir intégrer des liens dans ce salon.")

        async def envoyer(sans_emojis):
            fichier = build_ticket_public_image_file(guild.id, 1)
            if fichier is not None and not permissions.attach_files:
                raise web.HTTPForbidden(
                    text="Le bot doit pouvoir joindre des fichiers dans ce salon."
                )
            options = [
                discord.SelectOption(
                    label=raison["nom"][:100],
                    value=raison["id"],
                    description=(raison.get("description") or "")[:100] or None,
                    emoji=emoji_pour_raison(None if sans_emojis else raison.get("emoji")),
                )
                for raison in raisons
            ]
            arguments = {"options": options, "num": 1, "guild_id": guild.id}
            if sans_emojis:
                arguments["sans_emojis"] = True
            view = build_ticket_panel_view(**arguments)
            await envoyer_panel_ticket(channel, guild.id, 1, view, fichier)

        try:
            try:
                await envoyer(False)
            except discord.HTTPException as exc:
                if "emoji" not in str(exc).lower():
                    raise
                await envoyer(True)
        except discord.HTTPException as exc:
            raise web.HTTPBadRequest(
                text="Discord n’a pas pu publier le panneau de tickets."
            ) from exc
        journaliser(guild.id, session["user"]["id"], "dashboard", "panneau de tickets publié")
        return web.json_response({"csrf": session["csrf"]})

    async def _publish_rules(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        from cogs.reglement import COULEUR_MAP, build_accept_view
        from core import ui
        from core.stockage import reglement_config

        conf = reglement_config.get(str(guild.id))
        if not isinstance(conf, dict):
            _refuser("Configure le règlement avant de le publier.")
        titre = str(conf.get("titre") or "").strip()
        description = str(conf.get("description") or "").strip()
        incomplet = "Configure le titre, la description et le salon du règlement."
        if not titre or not description:
            _refuser(incomplet)
        channel = self._salon_de_publication(request, guild, conf.get("salon"), incomplet)
        embed = ui.embed(
            description=f"# {ui.habiller(titre)}\n\n{ui.habiller(description)}",
            color=ui.VIOLET,
            brut=True,
        )
        try:
            await channel.send(
                embed=embed,
                view=build_accept_view(
                    COULEUR_MAP.get(str(conf.get("couleur") or ""), discord.ButtonStyle.success),
                    len(conf.get("acceptations") or []),
                    1,
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden as exc:
            raise web.HTTPForbidden(text="Le bot ne peut pas publier dans ce salon.") from exc
        except discord.HTTPException as exc:
            LOGGER.exception("Publication du règlement impossible pour le serveur %s", guild.id)
            raise web.HTTPBadGateway(text="Discord n’a pas accepté la publication.") from exc
        journaliser(guild.id, session["user"]["id"], "dashboard", "règlement publié")
        return web.json_response({"ok": True, "csrf": session["csrf"]})

    async def _voice_preview(self, request):
        session = self._session(request)
        await self._authorized_guild(request, session)
        from cogs.vocal_support import VOIX_DISPONIBLES, apercu_audio

        voice = request.query.get("voice", "")
        if voice not in VOIX_DISPONIBLES:
            _refuser("Voix sélectionnée invalide.")
        phrase = request.query.get("phrase", "").strip()[:240]
        try:
            audio = await asyncio.wait_for(apercu_audio(voice, phrase or None), 30)
        except Exception as exc:
            LOGGER.exception("Aperçu audio impossible pour la voix %s", voice)
            raise web.HTTPServiceUnavailable(
                text="L’aperçu audio n’a pas pu être généré."
            ) from exc
        return web.Response(
            body=audio, content_type="audio/mpeg", headers={"Cache-Control": "no-store"}
        )
