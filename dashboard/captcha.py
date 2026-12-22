## By j6hf - captcha.py
## Pas de betises avec mon bot

import asyncio
import base64
import hashlib
import hmac
import json
import re
import time

import discord
from aiohttp import web

from core.chemins import GLOBAL_DATA_DIR
from dashboard.constantes import (
    CAPTCHA_CHALLENGE_TTL,
    CAPTCHA_FINGERPRINT_TTL,
    CAPTCHA_MAX_REFRESHES,
    CAPTCHA_REFRESH_COOLDOWN,
    LOGGER,
)
from dashboard.persistance import ecrire_json_prive
from dashboard.protection import secrets_identiques

JETON_CAPTCHA = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
)
ANTI_DOUBLE_INDISPONIBLE = "La vérification anti-double compte est temporairement indisponible."
ROLES_IMPOSSIBLES = (
    "Le bot n’a pas pu attribuer les rôles. Contacte l’administrateur du serveur."
)
CAPTCHA_MAX_TENTATIVES = 5
CAPTCHA_BLOCAGE = 15 * 60
MAX_CAPTCHAS_EN_MEMOIRE = 2000
MAX_EMPREINTES_PAR_SERVEUR = 10000
TAILLE_MAX_EMPREINTES = 16 * 1024 * 1024


def _identifiant(value):
    return isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 20


def _nombre(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _empreinte_valide(item):
    return (
        isinstance(item, dict)
        and _identifiant(item.get("user_id"))
        and isinstance(item.get("fingerprint"), str)
        and re.fullmatch(r"[0-9a-f]{64}", item["fingerprint"]) is not None
        and _nombre(item.get("expires_at"))
    )


def _limiter(entrees):
    while len(entrees) > MAX_CAPTCHAS_EN_MEMOIRE:
        entrees.pop(min(entrees, key=lambda cle: entrees[cle].get("expires_at", 0)), None)


class Captcha:
    @staticmethod
    def _captcha_ids(source):
        guild_id, user_id, token = source.get("t"), source.get("u"), source.get("k")
        if (
            not _identifiant(guild_id)
            or not _identifiant(user_id)
            or not isinstance(token, str)
            or not JETON_CAPTCHA.fullmatch(token)
        ):
            raise web.HTTPBadRequest(text="Lien de vérification invalide ou expiré.")
        return int(guild_id), int(user_id), token

    def _captcha_context(self, guild_id, user_id, token):
        from cogs.verification import get_verif_conf

        guild = self.bot.get_guild(guild_id)
        if guild is None:
            raise web.HTTPGone(text="Ce lien de vérification est invalide ou a expiré.")
        conf = get_verif_conf(guild_id)
        entry = conf.get("captcha_liens", {}).get(str(user_id))
        if (
            not conf.get("captcha_salon_actif")
            or not isinstance(entry, dict)
            or not _nombre(entry.get("expires_at"))
            or entry["expires_at"] <= time.time()
            or isinstance(entry.get("channel_id"), bool)
            or not isinstance(entry.get("channel_id"), int)
            or not secrets_identiques(token, entry.get("token"))
        ):
            raise web.HTTPGone(text="Ce lien de vérification est invalide ou a expiré.")
        member = guild.get_member(user_id)
        if member is None:
            raise web.HTTPGone(text="Ce membre n’est plus sur le serveur.")
        return guild, member, conf, entry

    async def _verify_page(self, request):
        language = self._language_from_path(request)
        self._captcha_ids(request.query)
        response = self._html_page(request, "verify.html", language)
        response.headers["Content-Language"] = language
        self._set_language_cookie(response, language)
        return response

    def _nettoyer_captchas(self, now):
        self.captcha_lockouts = {
            cle: fin for cle, fin in self.captcha_lockouts.items() if fin > now
        }
        self.captcha_challenges = {
            cle: valeur for cle, valeur in self.captcha_challenges.items()
            if valeur.get("expires_at", 0) > now
        }
        self.captcha_refreshes = {
            cle: valeur for cle, valeur in self.captcha_refreshes.items()
            if valeur.get("expires_at", 0) > now
        }

    @staticmethod
    async def _nouvelle_image_captcha(guild_id):
        from cogs.verification import generer_code, generer_image_captcha

        try:
            code = generer_code(6)
            image = await asyncio.to_thread(generer_image_captcha, code)
        except (RuntimeError, OSError) as exc:
            LOGGER.exception("Impossible de générer le captcha web pour le serveur %s", guild_id)
            raise web.HTTPServiceUnavailable(
                text="Le captcha est temporairement indisponible."
            ) from exc
        donnees = base64.b64encode(image.getvalue()).decode("ascii")
        return code, f"data:image/png;base64,{donnees}"

    async def _captcha_challenge(self, request):
        guild_id, user_id, token = self._captcha_ids(request.query)
        _, member, conf, _ = self._captcha_context(guild_id, user_id, token)
        from cogs.verification import est_verifie

        if est_verifie(member, conf):
            return web.json_response({"verified": True}, headers={"Cache-Control": "no-store"})
        now = time.time()
        cle = (guild_id, user_id)
        precedent = self.captcha_challenges.get(cle)
        if not isinstance(precedent, dict) or not secrets_identiques(token, precedent.get("token")):
            precedent = None
        tentatives = precedent.get("attempts", 0) if precedent else 0
        self._nettoyer_captchas(now)
        if cle in self.captcha_lockouts:
            raise web.HTTPTooManyRequests(
                text="Trop de tentatives. Recommence dans quelques minutes."
            )
        actif = precedent is not None and precedent.get("expires_at", 0) > now
        etat = self.captcha_refreshes.get(cle)
        renouveler = request.query.get("refresh") == "1"
        attente = etat.get("cooldown_until", 0) if etat else 0

        if actif and not renouveler:
            defi = precedent
            etat = etat or {"refreshes": 0, "cooldown_until": 0}
        elif attente > now:
            retry_after = max(1, int(attente - now + 0.999))
            return web.json_response(
                {
                    "error": "Tu as utilisé tes deux nouvelles images. Réessaie dans 30 minutes.",
                    "retry_after": retry_after,
                },
                status=429,
                headers={"Cache-Control": "no-store", "Retry-After": str(retry_after)},
            )
        else:
            etat = {
                "refreshes": etat["refreshes"] + 1 if etat else 0,
                "cooldown_until": 0,
            }
            if etat["refreshes"] >= CAPTCHA_MAX_REFRESHES:
                etat["cooldown_until"] = now + CAPTCHA_REFRESH_COOLDOWN
            etat["expires_at"] = etat["cooldown_until"] or now + CAPTCHA_REFRESH_COOLDOWN
            self.captcha_refreshes[cle] = etat
            code, image = await self._nouvelle_image_captcha(guild_id)
            defi = {
                "token": token,
                "code": code,
                "image": image,
                "expires_at": now + CAPTCHA_CHALLENGE_TTL,
                "attempts": tentatives,
            }
            self.captcha_challenges[cle] = defi
            _limiter(self.captcha_challenges)
            _limiter(self.captcha_refreshes)
        return web.json_response({
            "verified": False,
            "question": "Recopie les caractères de l’image.",
            "image": defi["image"],
            "anti_double": bool(conf.get("captcha_anti_double_compte")),
            "refreshes_remaining": max(0, CAPTCHA_MAX_REFRESHES - etat["refreshes"]),
            "retry_after": max(0, int(etat["cooldown_until"] - now + 0.999)),
        }, headers={"Cache-Control": "no-store"})

    def _captcha_ip_fingerprint(self, guild_id, client_ip):
        return hmac.new(
            self.client_secret.encode("utf-8"),
            f"{guild_id}:{client_ip}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _captcha_fingerprints_path(self):
        return getattr(
            self,
            "captcha_fingerprints_file",
            GLOBAL_DATA_DIR / "state" / "captcha_ip_fingerprints.json",
        )

    def _load_captcha_fingerprints(self):
        path = self._captcha_fingerprints_path()
        try:
            if path.stat().st_size > TAILLE_MAX_EMPREINTES:
                raise ValueError("fichier trop volumineux")
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("objet attendu")
            for guild_id, records in data.items():
                if (
                    not _identifiant(guild_id)
                    or not isinstance(records, list)
                    or len(records) > MAX_EMPREINTES_PAR_SERVEUR
                    or not all(_empreinte_valide(item) for item in records)
                ):
                    raise ValueError("entrée invalide")
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            LOGGER.exception("Impossible de lire les empreintes IP du captcha.")
            raise web.HTTPServiceUnavailable(text=ANTI_DOUBLE_INDISPONIBLE) from exc
        return data

    def _save_captcha_fingerprints(self, data):
        try:
            ecrire_json_prive(self._captcha_fingerprints_path(), data)
        except OSError as exc:
            LOGGER.exception("Impossible d’enregistrer les empreintes IP du captcha.")
            raise web.HTTPServiceUnavailable(
                text="Les données anti-double compte n’ont pas pu être enregistrées."
            ) from exc

    def _remove_captcha_fingerprints(self, guild_id):
        data = self._load_captcha_fingerprints()
        if data.pop(str(guild_id), None) is not None:
            self._save_captcha_fingerprints(data)

    def _purge_expired_captcha_fingerprints(self):
        data = self._load_captcha_fingerprints()
        now = time.time()
        conserves = {}
        for guild_id, records in data.items():
            valides = [item for item in records if item["expires_at"] > now]
            if valides:
                conserves[guild_id] = valides
        if conserves != data:
            self._save_captcha_fingerprints(conserves)

    async def _captcha_retention_loop(self):
        while True:
            await asyncio.sleep(60 * 60)
            try:
                self._purge_expired_captcha_fingerprints()
            except Exception:
                LOGGER.exception("La purge périodique des empreintes captcha a échoué.")

    def _verifier_reponse_captcha(self, cle, token, answer):
        defi = self.captcha_challenges.get(cle)
        if (
            not isinstance(defi, dict)
            or defi.get("expires_at", 0) <= time.time()
            or not secrets_identiques(token, defi.get("token"))
        ):
            raise web.HTTPGone(
                text="Le captcha a expiré. Recharge la page pour en obtenir un nouveau."
            )
        if (
            isinstance(answer, str)
            and len(answer) <= 8
            and secrets_identiques(answer.strip().upper(), defi["code"].upper())
        ):
            return
        defi["attempts"] += 1
        if defi["attempts"] >= CAPTCHA_MAX_TENTATIVES:
            self.captcha_challenges.pop(cle, None)
            self.captcha_lockouts[cle] = time.time() + CAPTCHA_BLOCAGE
            raise web.HTTPTooManyRequests(
                text="Trop de tentatives. Recommence dans 15 minutes."
            )
        raise web.HTTPBadRequest(text="Le code est incorrect. Réessaie.")

    async def _verifier_sans_double_compte(self, request, guild, member, conf):
        from cogs.verification import appliquer_roles_verifies

        empreinte = self._captcha_ip_fingerprint(guild.id, self._client_ip(request))
        verrou = self.captcha_locks.setdefault(guild.id, asyncio.Lock())
        cle, user_id = str(guild.id), str(member.id)
        async with verrou:
            now = time.time()
            donnees = self._load_captcha_fingerprints()
            valides = [item for item in donnees.get(cle, []) if item["expires_at"] > now]
            if any(
                item["user_id"] != user_id and secrets_identiques(item["fingerprint"], empreinte)
                for item in valides
            ):
                raise web.HTTPConflict(
                    text="Un autre compte a déjà été vérifié depuis cette adresse réseau. "
                    "Contacte l’équipe du serveur pour une vérification manuelle."
                )
            autres = [item for item in valides if item["user_id"] != user_id]
            if len(autres) >= MAX_EMPREINTES_PAR_SERVEUR:
                raise web.HTTPServiceUnavailable(text=ANTI_DOUBLE_INDISPONIBLE)
            donnees[cle] = [*autres, {
                "user_id": user_id,
                "fingerprint": empreinte,
                "expires_at": now + CAPTCHA_FINGERPRINT_TTL,
            }]
            self._save_captcha_fingerprints(donnees)
            attribue = False
            try:
                attribue = await appliquer_roles_verifies(guild, member, conf)
            finally:
                if not attribue:
                    donnees = self._load_captcha_fingerprints()
                    donnees[cle] = autres
                    self._save_captcha_fingerprints(donnees)
        return attribue

    async def _captcha_complete(self, request):
        try:
            payload = await request.json()
        except (ValueError, web.HTTPBadRequest) as exc:
            raise web.HTTPBadRequest(text="Réponse de vérification invalide.") from exc
        if not isinstance(payload, dict) or set(payload) != {"t", "u", "k", "answer", "consent"}:
            raise web.HTTPBadRequest(text="Réponse de vérification invalide.")
        guild_id, user_id, token = self._captcha_ids(payload)
        if payload["consent"] is not True:
            raise web.HTTPBadRequest(
                text="Confirme l’information relative aux données avant de continuer."
            )
        guild, member, conf, entry = self._captcha_context(guild_id, user_id, token)
        cle = (guild_id, user_id)
        if self.captcha_lockouts.get(cle, 0) > time.time():
            raise web.HTTPTooManyRequests(
                text="Trop de tentatives. Recommence dans quelques minutes."
            )
        self._verifier_reponse_captcha(cle, token, payload["answer"])
        if not conf.get("roles_ajout"):
            raise web.HTTPServiceUnavailable(
                text="Aucun rôle de vérification n’est configuré. Contacte l’administrateur du serveur."
            )
        from cogs.verification import appliquer_roles_verifies, sauvegarder_verif

        if conf.get("captcha_anti_double_compte"):
            attribue = await self._verifier_sans_double_compte(request, guild, member, conf)
        else:
            attribue = await appliquer_roles_verifies(guild, member, conf)
        if not attribue:
            raise web.HTTPServiceUnavailable(text=ROLES_IMPOSSIBLES)

        conf.get("captcha_liens", {}).pop(str(user_id), None)
        sauvegarder_verif()
        self.captcha_challenges.pop(cle, None)
        self.captcha_refreshes.pop(cle, None)
        await self._supprimer_salon_captcha(guild, entry, "Vérification captcha réussie")
        return web.json_response({"ok": True})

    @staticmethod
    async def _supprimer_salon_captcha(guild, entry, raison):
        channel = guild.get_channel(entry.get("channel_id"))
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            await channel.delete(reason=raison)
        except discord.HTTPException:
            LOGGER.warning("Impossible de supprimer le salon captcha %s", channel.id)

    async def _delete_captcha_channels(self, guild):
        from cogs.verification import get_verif_conf, sauvegarder_verif

        conf = get_verif_conf(guild.id)
        entries = conf.get("captcha_liens")
        if not isinstance(entries, dict) or not entries:
            return
        conf["captcha_liens"] = {}
        sauvegarder_verif()
        for entry in entries.values():
            if isinstance(entry, dict):
                await self._supprimer_salon_captcha(guild, entry, "Désactivation du captcha")
