## By j6hf - images.py
## Pas de betises avec mon bot

import asyncio
import io
import os
import secrets

import discord
from aiohttp import web
from PIL import Image, ImageOps

from core.chemins import ROOT
from dashboard.constantes import LOGGER
from dashboard.persistance import ecrire_image

MAX_PIXELS_BOT = 40_000_000
MARGE_FORMULAIRE = 64 * 1024
MORCEAU = 64 * 1024
FORMATS_IMAGE = ("PNG", "JPEG", "WEBP", "GIF")


def _dossier_images(guild_id, nom):
    return ROOT / "temp_v2" / str(int(guild_id)) / nom


def _arrival_image_path(guild_id, filename):
    if (
        not isinstance(filename, str)
        or filename in ("", ".", "..")
        or os.path.basename(filename) != filename
    ):
        return None
    path = _dossier_images(guild_id, "arrivee_depart") / filename
    return path if path.is_file() else None


def _image_ticket_locale(guild_id, chemin):
    from cogs.tickets import _ticket_image_path

    path = _ticket_image_path(chemin)
    if not path or not path.is_file():
        return None
    racine = _dossier_images(guild_id, "tickets").resolve()
    return path if racine in path.resolve().parents else None


def _supprimer_fichier(path, guild_id):
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        LOGGER.exception("Suppression d’une ancienne image impossible pour le serveur %s.", guild_id)


def _reponse_image(image, message):
    if image is None:
        raise web.HTTPServiceUnavailable(text=message)
    return web.Response(
        body=image.getvalue(), content_type="image/png", headers={"Cache-Control": "no-store"}
    )


class Images:
    MAX_ARRIVAL_IMAGE_UPLOAD = 10 * 1024 * 1024
    MAX_ARRIVAL_IMAGE_STORAGE = 1024 * 1024

    def _verifier_taille_formulaire(self, request):
        maximum = self.MAX_ARRIVAL_IMAGE_UPLOAD + MARGE_FORMULAIRE
        if request.content_length is not None and request.content_length > maximum:
            raise web.HTTPRequestEntityTooLarge(
                max_size=maximum, actual_size=request.content_length
            )

    @staticmethod
    async def _lire_partie(part, maximum):
        contenu = bytearray()
        while chunk := await part.read_chunk(size=MORCEAU):
            contenu.extend(chunk)
            if len(contenu) > maximum:
                raise web.HTTPRequestEntityTooLarge(max_size=maximum, actual_size=len(contenu))
        return bytes(contenu)

    async def _image_envoyee(self, request):
        self._verifier_taille_formulaire(request)
        try:
            reader = await request.multipart()
            part = await reader.next()
            if part is None or part.name != "image" or not getattr(part, "filename", None):
                raise web.HTTPBadRequest(text="Le formulaire doit contenir un fichier image.")
            contenu = await self._lire_partie(part, self.MAX_ARRIVAL_IMAGE_UPLOAD)
            if await reader.next() is not None:
                raise web.HTTPBadRequest(text="Un seul fichier image peut être envoyé.")
        except (AssertionError, ValueError) as exc:
            raise web.HTTPBadRequest(text="Envoie une image dans le formulaire.") from exc
        if not contenu:
            raise web.HTTPBadRequest(text="Le fichier image est vide.")
        return contenu

    @classmethod
    def _optimiser_image_arrivee(cls, contenu):
        try:
            from core.image_bienvenue import optimiser_image_personnalisee

            return optimiser_image_personnalisee(contenu, limite=cls.MAX_ARRIVAL_IMAGE_STORAGE)
        except (ImportError, RuntimeError) as exc:
            raise web.HTTPServiceUnavailable(text="Le traitement d’images est indisponible.") from exc
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc

    @staticmethod
    def _optimiser_image_bot(contenu, kind):
        size = (1024, 1024) if kind == "avatar" else (960, 540)
        try:
            with Image.open(io.BytesIO(contenu), formats=FORMATS_IMAGE) as source:
                if source.width * source.height > MAX_PIXELS_BOT:
                    raise web.HTTPBadRequest(
                        text="Cette image est trop grande. Utilise une image de moins de 40 mégapixels."
                    )
                source.seek(0)
                image = ImageOps.exif_transpose(source).convert("RGBA")
            image = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            raise web.HTTPBadRequest(text="Le fichier envoyé n’est pas une image valide.") from exc
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()

    @staticmethod
    def _exiger_editeur_premium(guild, session):
        from cogs.premium import premium_editeur_autorise

        if not premium_editeur_autorise(guild.id, session["user"]["id"]):
            raise web.HTTPForbidden(
                text="Seul le compte Premium lié à ce serveur peut modifier l’image."
            )

    @staticmethod
    def _arrival_event(request):
        event = request.match_info["event"]
        if event not in {"arrivee", "depart"}:
            raise web.HTTPNotFound(text="Événement d’arrivée/départ inconnu.")
        return event

    async def _arrival_image(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        event = self._arrival_event(request)
        from cogs.bienvenue_depart import get_ad_conf

        path = _arrival_image_path(guild.id, get_ad_conf(guild.id)[event].get("image_file"))
        if path is None:
            raise web.HTTPNotFound(text="Aucune image personnalisée n’est définie.")
        return web.FileResponse(path)

    async def _arrival_preview_image(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        event = self._arrival_event(request)
        color = request.query.get("color", "gris")
        from cogs.bienvenue_depart import COULEURS_AD
        from core.image_bienvenue import disponible, rendu_banniere

        if color not in COULEURS_AD:
            raise web.HTTPBadRequest(text="Couleur d’arrivée/départ invalide.")
        if not disponible():
            raise web.HTTPServiceUnavailable(text="Le générateur d’images n’est pas disponible.")
        image = await asyncio.to_thread(
            rendu_banniere,
            None,
            "Nouveau membre",
            guild.name,
            guild.member_count or 0,
            moment=event,
            couleur=COULEURS_AD[color][3],
            guild_id=guild.id,
        )
        return _reponse_image(image, "L’image d’aperçu n’a pas pu être générée.")

    def _reponse_image_arrivee(self, guild, event, conf, session):
        return web.json_response({
            "image": {
                "custom": _arrival_image_path(guild.id, conf.get("image_file")) is not None,
                "url": f"/api/guilds/{guild.id}/arrival-image/{event}",
            },
            "csrf": session["csrf"],
        })

    async def _upload_arrival_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        event = self._arrival_event(request)
        self._exiger_editeur_premium(guild, session)
        contenu = await self._image_envoyee(request)
        image = await asyncio.to_thread(self._optimiser_image_arrivee, contenu)
        from cogs.bienvenue_depart import get_ad_conf, sauvegarder_ad_config

        conf = get_ad_conf(guild.id)[event]
        ancien = {cle: conf.get(cle) for cle in ("image_file", "image")}
        nom = f"{guild.id}_{event}_{secrets.token_hex(4)}.webp"
        path = _dossier_images(guild.id, "arrivee_depart") / nom
        try:
            ecrire_image(path, image)
            conf.update({"image_file": nom, "image": True})
            sauvegarder_ad_config()
        except (OSError, ValueError, RuntimeError) as exc:
            conf.update(ancien)
            _supprimer_fichier(path, guild.id)
            LOGGER.exception("Impossible de sauvegarder l’image d’arrivée du serveur %s.", guild.id)
            raise web.HTTPInternalServerError(text="L’image n’a pas pu être sauvegardée.") from exc
        _supprimer_fichier(_arrival_image_path(guild.id, ancien["image_file"]), guild.id)
        return self._reponse_image_arrivee(guild, event, conf, session)

    async def _delete_arrival_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        event = self._arrival_event(request)
        self._exiger_editeur_premium(guild, session)
        from cogs.bienvenue_depart import get_ad_conf, sauvegarder_ad_config

        conf = get_ad_conf(guild.id)[event]
        ancien = conf.get("image_file")
        conf["image_file"] = None
        try:
            sauvegarder_ad_config()
        except (OSError, ValueError, RuntimeError) as exc:
            conf["image_file"] = ancien
            LOGGER.exception("Impossible de supprimer l’image d’arrivée du serveur %s.", guild.id)
            raise web.HTTPInternalServerError(text="L’image n’a pas pu être retirée.") from exc
        _supprimer_fichier(_arrival_image_path(guild.id, ancien), guild.id)
        return self._reponse_image_arrivee(guild, event, conf, session)

    @staticmethod
    def _ticket_system_number(request):
        if request.match_info.get("system", "") != "1":
            raise web.HTTPNotFound(text="Système de tickets inconnu.")
        return 1

    async def _ticket_image(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        number = self._ticket_system_number(request)
        from cogs.tickets import get_ticket_conf

        path = _image_ticket_locale(guild.id, get_ticket_conf(guild.id, number).get("image_path"))
        if path is None:
            raise web.HTTPNotFound(text="Aucune image personnalisée n’est définie.")
        return web.FileResponse(path)

    async def _ticket_preview_image(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        title = self._text(request.query.get("title", ""), "titre", 256).strip()
        from core.image_bienvenue import rendu_banniere_ticket

        image = await asyncio.to_thread(
            rendu_banniere_ticket,
            titre=title or f"Support de {guild.name}",
            sous_titre="Ouvre un ticket pour être aidé",
            couleur="gris",
        )
        return _reponse_image(image, "Le générateur d’images n’est pas disponible.")

    async def _upload_ticket_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        number = self._ticket_system_number(request)
        self._exiger_editeur_premium(guild, session)
        contenu = await self._image_envoyee(request)
        image = await asyncio.to_thread(self._optimiser_image_arrivee, contenu)
        from cogs.tickets import get_ticket_conf, sauvegarder_ticket_config

        conf = get_ticket_conf(guild.id, number)
        ancien = {cle: conf.get(cle) for cle in ("image_path", "image_url")}
        path = _dossier_images(guild.id, "tickets") / f"ticket-{number}-{secrets.token_hex(6)}.webp"
        try:
            ecrire_image(path, image)
            conf.update({"image_path": path.relative_to(ROOT).as_posix(), "image_url": None})
            sauvegarder_ticket_config()
        except (OSError, ValueError, RuntimeError) as exc:
            conf.update(ancien)
            _supprimer_fichier(path, guild.id)
            LOGGER.exception("Impossible de sauvegarder l’image ticket du serveur %s.", guild.id)
            raise web.HTTPInternalServerError(text="L’image n’a pas pu être sauvegardée.") from exc
        _supprimer_fichier(_image_ticket_locale(guild.id, ancien["image_path"]), guild.id)
        return web.json_response({
            "image_url": f"/api/guilds/{guild.id}/ticket-image/{number}",
            "csrf": session["csrf"],
        })

    async def _delete_ticket_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        number = self._ticket_system_number(request)
        self._exiger_editeur_premium(guild, session)
        from cogs.tickets import get_ticket_conf, sauvegarder_ticket_config

        conf = get_ticket_conf(guild.id, number)
        ancien = {cle: conf.get(cle) for cle in ("image_path", "image_url")}
        conf.update({"image_path": None, "image_url": None})
        try:
            sauvegarder_ticket_config()
        except (OSError, ValueError, RuntimeError) as exc:
            conf.update(ancien)
            LOGGER.exception("Impossible de retirer l’image ticket du serveur %s.", guild.id)
            raise web.HTTPInternalServerError(text="L’image n’a pas pu être retirée.") from exc
        _supprimer_fichier(_image_ticket_locale(guild.id, ancien["image_path"]), guild.id)
        return web.json_response({"csrf": session["csrf"]})

    @staticmethod
    def _bot_identity_payload(guild):
        member = guild.me
        if member is None:
            return {
                "name": guild.name,
                "avatar_url": "",
                "banner_url": "",
                "has_guild_avatar": False,
                "has_guild_banner": False,
            }
        banner = getattr(member, "display_banner", None)
        return {
            "name": member.display_name,
            "avatar_url": member.display_avatar.url,
            "banner_url": banner.url if banner else "",
            "has_guild_avatar": member.guild_avatar is not None,
            "has_guild_banner": getattr(member, "guild_banner", None) is not None,
        }

    @staticmethod
    def _bot_image_kind(request):
        kind = request.match_info.get("kind", "")
        if kind not in {"avatar", "banner"}:
            raise web.HTTPNotFound(text="Image du bot inconnue.")
        return kind

    async def _bot_member(self, guild):
        member = guild.me
        if member is None and self.bot.user is not None:
            try:
                member = await guild.fetch_member(self.bot.user.id)
            except discord.HTTPException:
                member = None
        if member is None:
            raise web.HTTPNotFound(text="MonBot n’est pas présent sur ce serveur.")
        return member

    async def _bot_identity(self, request):
        session = self._session(request)
        guild = await self._authorized_guild(request, session)
        return web.json_response({**self._bot_identity_payload(guild), "csrf": session["csrf"]})

    async def _modifier_image_bot(self, guild, kind, image, session):
        member = await self._bot_member(guild)
        try:
            await member.edit(**{kind: image})
        except discord.Forbidden as exc:
            raise web.HTTPForbidden(
                text="MonBot n’a pas la permission de changer son image sur ce serveur."
            ) from exc
        except (discord.HTTPException, ValueError) as exc:
            LOGGER.exception("Discord a refusé l’image du bot sur le serveur %s", guild.id)
            raise web.HTTPBadGateway(
                text="Discord a refusé l’image. Réessaie avec un autre fichier."
            ) from exc
        return web.json_response({**self._bot_identity_payload(guild), "csrf": session["csrf"]})

    async def _upload_bot_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        kind = self._bot_image_kind(request)
        contenu = await self._image_envoyee(request)
        image = await asyncio.to_thread(self._optimiser_image_bot, contenu, kind)
        return await self._modifier_image_bot(guild, kind, image, session)

    async def _delete_bot_image(self, request):
        session = self._session(request)
        self._check_csrf(request, session, self.public_url)
        guild = await self._authorized_guild(request, session)
        return await self._modifier_image_bot(guild, self._bot_image_kind(request), None, session)
