## By j6hf - restauration_sauvegardes.py
## Pas de betises avec mon bot

import base64
import io
import traceback

import asyncio
import discord

MAX_ICON_BYTES = 8 * 1024 * 1024
MAX_ASSET_BYTES = 8 * 1024 * 1024
MAX_EMOJI_BYTES = 256 * 1024
MAX_STICKER_BYTES = 512 * 1024
MAX_SOUNDBOARD_BYTES = 512 * 1024

OPTIONS = [
    ("roles", "Rôles", "👤"),
    ("role_permissions", "Permissions des rôles", "🔑"),
    ("categories", "Catégories", "🏠"),
    ("channel_permissions", "Permissions des catégories et salons", "🔐"),
    ("channels", "Salons", "💬"),
    ("emojis", "Émojis", "😀"),
    ("stickers", "Stickers", "🏷️"),
    ("soundboard", "Effets sonores", "🔊"),
    ("icon", "Photo de profil du serveur", "🖼️"),
    ("delete_channels", "Vider les salons et catégories existants", "🗑️"),
    ("delete_roles", "Vider les rôles existants", "🗑️"),
    ("delete_emojis", "Vider les émojis existants", "🗑️"),
    ("delete_stickers", "Vider les stickers existants", "🗑️"),
    ("delete_soundboard", "Vider les effets sonores existants", "🗑️"),
]

OPTIONS_DESTRUCTIVES = {
    "delete_channels", "delete_roles", "delete_emojis",
    "delete_stickers", "delete_soundboard",
}

OPTIONS_PAR_DEFAUT = {cle: cle not in OPTIONS_DESTRUCTIVES
                      for cle, _, _ in OPTIONS}

_IGNORER = object()
_en_cours = set()


def restauration_en_cours(guild_id: int) -> bool:
    return guild_id in _en_cours


class Rapport:

    def __init__(self):
        self.options_restaurees = []
        self.erreurs = []
        self.avertissements = []
        self.stats = {}

    def compter(self, nom: str, n: int = 1):
        self.stats[nom] = self.stats.get(nom, 0) + n

    def erreur(self, message: str):
        print(f"❌ Backup : {message}")
        self.erreurs.append(message)

    def avertir(self, message: str):
        self.avertissements.append(message)

    @property
    def ok(self) -> bool:
        return not self.erreurs


def permissions_manquantes(guild: discord.Guild, options: dict) -> list:

    perms = guild.me.guild_permissions
    if perms.administrator:
        return []

    manquantes = []

    besoin_salons = any(options.get(k) for k in (
        "categories", "channels", "channel_permissions", "delete_channels"))
    besoin_roles = any(options.get(k) for k in ("roles", "role_permissions", "delete_roles"))
    besoin_emojis = any(options.get(k) for k in (
        "emojis", "stickers", "delete_emojis", "delete_stickers"))
    besoin_son = any(options.get(k) for k in ("soundboard", "delete_soundboard"))

    if besoin_salons and not perms.manage_channels:
        manquantes.append("Gérer les salons")
    if besoin_roles and not perms.manage_roles:
        manquantes.append("Gérer les rôles")
    if besoin_emojis and not perms.manage_emojis_and_stickers:
        manquantes.append("Gérer les émojis et les stickers")
    if besoin_son and not perms.manage_guild:
        manquantes.append("Gérer le serveur")

    return manquantes


def _classe_salon(type_salon: str):
    return {
        "text": discord.TextChannel,
        "news": discord.TextChannel,
        "voice": discord.VoiceChannel,
        "stage": discord.StageChannel,
        "forum": discord.ForumChannel,
    }.get(type_salon)


def _mapper_roles(guild, data) -> dict:

    mapping = {}
    utilises = set()

    for r in data.get("roles", []):

        if r.get("is_default"):
            mapping[r["id"]] = guild.default_role
            continue

        role = guild.get_role(r["id"])

        if role is None:
            for candidat in guild.roles:
                if (candidat.id not in utilises and not candidat.is_default()
                        and not candidat.managed and candidat.name == r["name"]):
                    role = candidat
                    break

        if role is not None:
            utilises.add(role.id)
            mapping[r["id"]] = role

    return mapping


def _mapper_categories(guild, data) -> dict:

    mapping = {}
    utilises = set()

    for c in data.get("categories", []):

        cat = guild.get_channel(c["id"])
        if not isinstance(cat, discord.CategoryChannel):
            cat = None

        if cat is None:
            for candidat in guild.categories:
                if candidat.id not in utilises and candidat.name.casefold() == c["name"].casefold():
                    cat = candidat
                    break

        if cat is not None:
            utilises.add(cat.id)
            mapping[c["id"]] = cat

    return mapping


def _mapper_salons(guild, data) -> dict:

    mapping = {}
    utilises = set()

    for s in data.get("channels", []):

        classe = _classe_salon(s["type"])
        if classe is None:
            continue

        salon = guild.get_channel(s["id"])
        if not isinstance(salon, classe):
            salon = None

        if salon is None:
            for candidat in guild.channels:
                if (candidat.id not in utilises and isinstance(candidat, classe)
                        and candidat.name.casefold() == s["name"].casefold()):
                    salon = candidat
                    break

        if salon is not None:
            utilises.add(salon.id)
            mapping[s["id"]] = salon

    return mapping


async def _etape_categories(guild, data, cat_map, rapport):

    voulues = sorted(data.get("categories", []), key=lambda c: c["position"])

    for c in voulues:
        try:
            cat = cat_map.get(c["id"])

            if cat is None:
                cat = await guild.create_category(name=c["name"], reason="Restauration de sauvegarde")
                cat_map[c["id"]] = cat
                rapport.compter("catégories créées")
            elif cat.name != c["name"] or cat.nsfw != c.get("nsfw", False):
                await cat.edit(name=c["name"], nsfw=c.get("nsfw", False),
                               reason="Restauration de sauvegarde")
                rapport.compter("catégories modifiées")
        except Exception as e:
            rapport.erreur(f"Catégorie « {c['name']} » : {e}")
            traceback.print_exc()

    try:
        ordonnees = [cat_map[c["id"]] for c in voulues if c["id"] in cat_map]
        actuel = sorted(ordonnees, key=lambda x: x.position)
        if [x.id for x in actuel] != [x.id for x in ordonnees]:
            for i, cat in enumerate(ordonnees):
                if cat.position != i:
                    await cat.edit(position=i, reason="Restauration de sauvegarde")
    except Exception as e:
        rapport.erreur(f"Ordre des catégories : {e}")


def _voulu(guild, s, categorie) -> dict:

    voulu = {"name": s["name"]}

    if categorie is not _IGNORER:
        voulu["category"] = categorie

    if s["type"] in ("text", "news", "forum"):
        voulu["topic"] = s.get("topic")
        voulu["nsfw"] = s.get("nsfw", False)
        voulu["slowmode_delay"] = s.get("slowmode_delay", 0)
        if s.get("default_auto_archive_duration"):
            voulu["default_auto_archive_duration"] = s["default_auto_archive_duration"]

    if s["type"] in ("voice", "stage"):
        voulu["bitrate"] = min(s.get("bitrate", 64000), guild.bitrate_limit)
        voulu["user_limit"] = s.get("user_limit", 0)
        voulu["rtc_region"] = s.get("rtc_region")

    return voulu


async def _editer_salon(salon, voulu: dict) -> bool:
    diff = {}

    for cle, valeur in voulu.items():
        if cle == "category":
            nouvel_id = valeur.id if valeur else None
            if salon.category_id != nouvel_id:
                diff["category"] = valeur
        elif hasattr(salon, cle) and getattr(salon, cle) != valeur:
            diff[cle] = valeur

    if diff:
        await salon.edit(reason="Restauration de sauvegarde", **diff)
        return True
    return False


async def _creer_salon(guild, s, voulu):

    t = s["type"]
    raison = "Restauration de sauvegarde"
    cat = voulu.get("category")

    if t in ("text", "news"):
        extra = {k: voulu[k] for k in ("topic", "nsfw", "slowmode_delay",
                                       "default_auto_archive_duration") if k in voulu}
        if t == "news":
            try:
                return await guild.create_text_channel(
                    name=s["name"], category=cat, news=True, reason=raison, **extra)
            except Exception:
                pass
        return await guild.create_text_channel(name=s["name"], category=cat, reason=raison, **extra)

    if t == "voice":
        return await guild.create_voice_channel(
            name=s["name"], category=cat, bitrate=voulu["bitrate"],
            user_limit=voulu["user_limit"], rtc_region=voulu["rtc_region"], reason=raison)

    if t == "stage":
        if "COMMUNITY" in guild.features:
            try:
                try:
                    return await guild.create_stage_channel(
                        name=s["name"], category=cat, reason=raison)
                except TypeError:
                    return await guild.create_stage_channel(
                        name=s["name"], topic=s["name"], category=cat, reason=raison)
            except discord.HTTPException as e:
                if e.code != 50024:
                    raise
        return await guild.create_voice_channel(
            name=s["name"], category=cat, bitrate=voulu.get("bitrate", 64000),
            user_limit=voulu.get("user_limit", 0), reason=raison)

    if t == "forum":
        if "COMMUNITY" not in guild.features:
            return await guild.create_text_channel(name=s["name"], category=cat, reason=raison)
        extra = {k: voulu[k] for k in ("topic", "nsfw", "slowmode_delay",
                                       "default_auto_archive_duration") if k in voulu}
        return await guild.create_forum(name=s["name"], category=cat, reason=raison, **extra)

    raise ValueError(f"type de salon inconnu : {t}")


async def _etape_salons(guild, data, cat_map, salon_map, rapport):

    voulus = sorted(data.get("channels", []), key=lambda s: s["position"])

    for s in voulus:
        try:
            if s.get("category_id") is None:
                categorie = None
            else:
                categorie = cat_map.get(s["category_id"], _IGNORER)

            salon = salon_map.get(s["id"])

            if salon is None:
                cible = None if categorie is _IGNORER else categorie
                voulu = _voulu(guild, s, cible)
                salon = await _creer_salon(guild, s, voulu)
                salon_map[s["id"]] = salon
                rapport.compter("salons créés")
            else:
                if await _editer_salon(salon, _voulu(guild, s, categorie)):
                    rapport.compter("salons modifiés")

        except Exception as e:
            rapport.erreur(f"Salon « {s['name']} » : {e}")
            traceback.print_exc()

    try:
        groupes = {}
        for s in voulus:
            salon = salon_map.get(s["id"])
            if salon is not None:
                groupes.setdefault(salon.category_id, []).append(salon)

        for salons in groupes.values():
            if len(salons) < 2:
                continue
            actuel = sorted(salons, key=lambda x: x.position)
            if [x.id for x in actuel] == [x.id for x in salons]:
                continue
            for i, salon in enumerate(salons):
                if salon.position != i:
                    await salon.edit(position=i, reason="Restauration de sauvegarde")
    except Exception as e:
        rapport.erreur(f"Ordre des salons : {e}")


async def _vider_salons(guild, data, rapport):
    if not data.get("channels") and not data.get("categories"):
        rapport.avertir("Vidage des salons ignoré : la sauvegarde ne contient aucun salon.")
        return

    raison = "Restauration de sauvegarde"

    for cat in list(guild.categories):
        try:
            await cat.delete(reason=raison)
            rapport.compter("catégories supprimées")
        except Exception as e:
            rapport.erreur(f"Suppression de la catégorie « {cat.name} » : {e}")
            traceback.print_exc()

    gerees = (discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.ForumChannel)

    for ch in list(guild.channels):
        if isinstance(ch, discord.CategoryChannel):
            continue
        if ch.id in (getattr(guild, "rules_channel_id", None), getattr(guild, "public_updates_channel_id", None)):
            rapport.avertir(f"Salon communautaire « {ch.name} » conservé.")
            continue
        if not isinstance(ch, gerees):
            rapport.avertir(f"Salon « {ch.name} » (type non géré) conservé.")
            continue
        try:
            await ch.delete(reason=raison)
            rapport.compter("salons supprimés")
        except Exception as e:
            rapport.erreur(f"Suppression du salon « {ch.name} » : {e}")
            traceback.print_exc()


async def _vider_roles(guild, data, rapport):
    if not data.get("roles"):
        rapport.avertir("Vidage des rôles ignoré : la sauvegarde ne contient aucun rôle.")
        return

    bot_top = guild.me.top_role

    for role in list(guild.roles):
        if role.is_default() or role.managed:
            continue
        if role >= bot_top:
            rapport.avertir(f"Rôle « {role.name} » au-dessus de moi : conservé.")
            continue
        try:
            await role.delete(reason="Restauration de sauvegarde")
            rapport.compter("rôles supprimés")
        except Exception as e:
            rapport.erreur(f"Suppression du rôle « {role.name} » : {e}")
            traceback.print_exc()


async def _vider_emojis(guild, data, rapport):
    if "emojis" not in data:
        rapport.avertir("Vidage des émojis ignoré : la sauvegarde ne contient pas d'émojis.")
        return

    for emoji in list(guild.emojis):
        try:
            await emoji.delete(reason="Restauration de sauvegarde")
            rapport.compter("émojis supprimés")
        except Exception as e:
            rapport.erreur(f"Suppression de l'émoji « {emoji.name} » : {e}")
            traceback.print_exc()


async def _vider_stickers(guild, data, rapport):
    if "stickers" not in data:
        rapport.avertir("Vidage des stickers ignoré : la sauvegarde ne contient pas de stickers.")
        return

    for sticker in list(guild.stickers):
        try:
            await sticker.delete(reason="Restauration de sauvegarde")
            rapport.compter("stickers supprimés")
        except Exception as e:
            rapport.erreur(f"Suppression du sticker « {sticker.name} » : {e}")
            traceback.print_exc()


async def _vider_soundboard(guild, data, rapport):
    if "soundboard" not in data:
        rapport.avertir("Vidage des effets sonores ignoré : la sauvegarde ne contient pas d'effets sonores.")
        return

    for sound in list(getattr(guild, "soundboard_sounds", ()) or ()):
        try:
            await sound.delete(reason="Restauration de sauvegarde")
            rapport.compter("effets sonores supprimés")
        except Exception as e:
            rapport.erreur(f"Suppression de l'effet sonore « {sound.name} » : {e}")
            traceback.print_exc()


async def _etape_roles(guild, data, role_map, rapport):

    bot_top = guild.me.top_role
    voulus = sorted(
        [r for r in data.get("roles", []) if not r.get("is_default") and not r.get("managed")],
        key=lambda r: r["position"]
    )

    for r in reversed(voulus):
        try:
            role = role_map.get(r["id"])

            if role is None:
                role = await guild.create_role(
                    name=r["name"],
                    colour=discord.Colour(r["color"]),
                    hoist=r["hoist"],
                    mentionable=r["mentionable"],
                    permissions=discord.Permissions.none(),
                    reason="Restauration de sauvegarde"
                )
                role_map[r["id"]] = role
                rapport.compter("rôles créés")
                continue

            if role >= bot_top:
                rapport.avertir(f"Rôle « {role.name} » au-dessus de moi : ignoré.")
                continue

            if (role.name != r["name"] or role.colour.value != r["color"]
                    or role.hoist != r["hoist"] or role.mentionable != r["mentionable"]):
                await role.edit(
                    name=r["name"], colour=discord.Colour(r["color"]),
                    hoist=r["hoist"], mentionable=r["mentionable"],
                    reason="Restauration de sauvegarde"
                )
                rapport.compter("rôles modifiés")

        except Exception as e:
            rapport.erreur(f"Rôle « {r['name']} » : {e}")
            traceback.print_exc()

    try:
        fraiches = {r.id: r for r in await guild.fetch_roles()}
        bot_top = fraiches.get(guild.me.top_role.id, guild.me.top_role)

        modifiables = []
        for r in voulus:
            role = role_map.get(r["id"])
            frais = fraiches.get(role.id) if role is not None else None
            if frais is not None and frais.position < bot_top.position:
                modifiables.append(frais)

        places = sorted(role.position for role in modifiables)
        for i in range(1, len(places)):
            if places[i] <= places[i - 1]:
                places[i] = places[i - 1] + 1

        positions = {}
        for role, place in zip(modifiables, places):
            if place < bot_top.position and role.position != place:
                positions[role] = place

        if positions:
            try:
                await guild.edit_role_positions(positions=positions, reason="Restauration de sauvegarde")
            except Exception:
                for role, place in sorted(positions.items(), key=lambda kv: kv[1]):
                    await role.edit(position=place, reason="Restauration de sauvegarde")
                    await asyncio.sleep(0.5)
            rapport.compter("rôles réordonnés", len(positions))
    except Exception as e:
        rapport.erreur(f"Ordre des rôles : {e}")
        traceback.print_exc()


async def _etape_permissions_roles(guild, data, role_map, rapport):

    bot_top = guild.me.top_role

    for ancien_id, valeur in data.get("role_permissions", {}).items():
        role = role_map.get(int(ancien_id))

        if role is None:
            rapport.avertir("Permissions d'un rôle ignorées : ce rôle n'existe pas (active « Rôles »).")
            continue

        try:
            if not role.is_default() and role >= bot_top:
                rapport.avertir(f"Rôle « {role.name} » au-dessus de moi : permissions ignorées.")
                continue

            if role.permissions.value != valeur:
                await role.edit(permissions=discord.Permissions(valeur),
                                reason="Restauration de sauvegarde")
                rapport.compter("permissions de rôles modifiées")

        except Exception as e:
            rapport.erreur(f"Permissions du rôle « {role.name} » : {e}")
            traceback.print_exc()


async def _appliquer_permissions(guild, data, role_map, cibles, rapport):

    for ancien_id, liste in data.get("channel_permissions", {}).items():

        try:
            identifiant = int(ancien_id)
        except (TypeError, ValueError):
            continue

        salon = cibles.get(identifiant)
        if salon is None:
            continue

        try:
            overwrites = {}

            for o in liste:
                if o["target_type"] == "role":
                    cible = role_map.get(o["target_id"])
                else:
                    cible = guild.get_member(o["target_id"])
                    if cible is None:
                        try:
                            cible = await guild.fetch_member(o["target_id"])
                        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                            cible = None

                if cible is None:
                    rapport.compter("permissions ignorées (cible absente)")
                    continue

                overwrites[cible] = discord.PermissionOverwrite.from_pair(
                    discord.Permissions(o["allow"]), discord.Permissions(o["deny"])
                )

            if dict(salon.overwrites) != overwrites:
                await salon.edit(overwrites=overwrites, reason="Restauration de sauvegarde")
                rapport.compter("permissions de salons modifiées")

        except Exception as e:
            rapport.erreur(f"Permissions de « {salon.name} » : {e}")
            traceback.print_exc()


async def _etape_emojis(guild, data, rapport):
    if "emojis" not in data:
        return

    existants = {emoji.name: emoji for emoji in guild.emojis}

    for e in data.get("emojis", []) or []:
        nom = "?"
        try:
            nom = str(e.get("name") or "").strip() or "?"
            if nom == "?" or nom in existants:
                continue
            contenu = base64.b64decode(e.get("data") or "", validate=True)
            if not contenu or len(contenu) > MAX_EMOJI_BYTES:
                raise ValueError("image invalide ou trop volumineuse")
            roles = []
            for role_id in (e.get("roles") if isinstance(e, dict) else []) or []:
                role = guild.get_role(int(role_id))
                if role is not None and not role.is_default():
                    roles.append(role)
            emoji = await guild.create_custom_emoji(
                name=nom, image=contenu, roles=roles,
                reason="Restauration de sauvegarde")
            existants[nom] = emoji
            rapport.compter("émojis créés")
        except Exception as exc:
            rapport.erreur(f"Émoji « {nom} » : {exc}")
            traceback.print_exc()


async def _etape_stickers(guild, data, rapport):
    if "stickers" not in data:
        return

    existants = {sticker.name: sticker for sticker in guild.stickers}

    for s in data.get("stickers", []) or []:
        nom = "?"
        try:
            nom = str(s.get("name") or "").strip() or "?"
            if nom == "?" or nom in existants:
                continue
            contenu = base64.b64decode(s.get("data") or "", validate=True)
            if not contenu or len(contenu) > MAX_STICKER_BYTES:
                raise ValueError("fichier invalide ou trop volumineux")
            extension = "gif" if int(s.get("format") or 1) == 4 else "png"
            emoji = str(s.get("emoji") or "").strip()
            if not emoji or emoji.startswith("<"):
                emoji = "🙂"
            description = str(s.get("description") or "").strip() or (nom + " sticker")
            if len(description) < 2:
                description = (nom + " sticker")[:100]
            sticker = await guild.create_sticker(
                name=nom[:30], description=description[:100], emoji=emoji,
                file=discord.File(io.BytesIO(contenu), filename=f"{nom[:30]}.{extension}"),
                reason="Restauration de sauvegarde")
            existants[nom] = sticker
            rapport.compter("stickers créés")
        except Exception as exc:
            rapport.erreur(f"Sticker « {nom} » : {exc}")
            traceback.print_exc()


async def _etape_soundboard(guild, data, rapport):
    if "soundboard" not in data:
        return

    existants = {sound.name: sound for sound in (getattr(guild, "soundboard_sounds", ()) or ())}

    for s in data.get("soundboard", []) or []:
        nom = "?"
        try:
            nom = str(s.get("name") or "").strip()[:32] or "?"
            if nom == "?" or nom in existants:
                continue
            contenu = base64.b64decode(s.get("data") or "", validate=True)
            if not contenu or len(contenu) > MAX_SOUNDBOARD_BYTES:
                raise ValueError("son invalide ou trop volumineux")
            emoji = None
            brut = str(s.get("emoji") or "").strip()
            if brut:
                try:
                    candidat = discord.PartialEmoji.from_str(brut)
                except Exception:
                    candidat = None
                if candidat is not None and not candidat.id:
                    emoji = candidat
                elif candidat is not None:
                    emoji = next((item for item in guild.emojis if item.name == candidat.name), None)
            try:
                volume = max(0.0, min(1.0, float(s.get("volume", 1))))
            except (TypeError, ValueError):
                volume = 1.0
            son = await guild.create_soundboard_sound(
                name=nom, sound=contenu, volume=volume, emoji=emoji,
                reason="Restauration de sauvegarde")
            existants[nom] = son
            rapport.compter("effets sonores créés")
        except Exception as exc:
            rapport.erreur(f"Effet sonore « {nom} » : {exc}")
            traceback.print_exc()


async def _etape_icone(guild, data, rapport):
    icone = data.get("icon")
    if not isinstance(icone, str) or not icone:
        return
    try:
        contenu = base64.b64decode(icone, validate=True)
        if not contenu or len(contenu) > MAX_ICON_BYTES:
            raise ValueError("image invalide ou trop volumineuse")
        await guild.edit(icon=contenu, reason="Restauration de sauvegarde")
        rapport.compter("icône du serveur restaurée")
    except Exception as e:
        rapport.erreur(f"Icône du serveur : {e}")
        traceback.print_exc()


async def restaurer(guild: discord.Guild, data: dict, options: dict, progression=None) -> Rapport:
    rapport = Rapport()

    if guild.id in _en_cours:
        rapport.erreur("Une restauration est déjà en cours sur ce serveur.")
        return rapport

    _en_cours.add(guild.id)

    async def avancer(texte):
        if progression is not None:
            try:
                await progression(texte)
            except Exception:
                pass

    try:
        vidage = [
            ("delete_channels", "Vidage des catégories et des salons",
             lambda: _vider_salons(guild, data, rapport)),
            ("delete_roles", "Vidage des rôles",
             lambda: _vider_roles(guild, data, rapport)),
            ("delete_emojis", "Vidage des émojis",
             lambda: _vider_emojis(guild, data, rapport)),
            ("delete_stickers", "Vidage des stickers",
             lambda: _vider_stickers(guild, data, rapport)),
            ("delete_soundboard", "Vidage des effets sonores",
             lambda: _vider_soundboard(guild, data, rapport)),
        ]

        for cle, nom, etape in vidage:
            if not options.get(cle):
                continue
            await avancer(f"{nom}…")
            erreurs_avant = len(rapport.erreurs)
            try:
                await etape()
            except Exception as e:
                rapport.erreur(f"{nom} : {e}")
                traceback.print_exc()
            if len(rapport.erreurs) == erreurs_avant and cle not in rapport.options_restaurees:
                rapport.options_restaurees.append(cle)

        role_map = _mapper_roles(guild, data)
        cat_map = _mapper_categories(guild, data)
        salon_map = _mapper_salons(guild, data)

        etapes = [
            ("roles", "Rôles",
             lambda: _etape_roles(guild, data, role_map, rapport)),
            ("role_permissions", "Permissions des rôles",
             lambda: _etape_permissions_roles(guild, data, role_map, rapport)),
            ("categories", "Catégories",
             lambda: _etape_categories(guild, data, cat_map, rapport)),
            ("channel_permissions", "Permissions des catégories",
             lambda: _appliquer_permissions(guild, data, role_map, cat_map, rapport)),
            ("channels", "Salons",
             lambda: _etape_salons(guild, data, cat_map, salon_map, rapport)),
            ("channel_permissions", "Permissions des salons",
             lambda: _appliquer_permissions(guild, data, role_map, salon_map, rapport)),
            ("emojis", "Émojis",
             lambda: _etape_emojis(guild, data, rapport)),
            ("stickers", "Stickers",
             lambda: _etape_stickers(guild, data, rapport)),
            ("soundboard", "Effets sonores",
             lambda: _etape_soundboard(guild, data, rapport)),
            ("icon", "Photo de profil du serveur",
             lambda: _etape_icone(guild, data, rapport)),
        ]

        for cle, nom, etape in etapes:

            if not options.get(cle):
                continue

            await avancer(f"{nom}…")
            erreurs_avant = len(rapport.erreurs)

            try:
                await etape()
            except Exception as e:
                rapport.erreur(f"{nom} : {e}")
                traceback.print_exc()

            if len(rapport.erreurs) == erreurs_avant and cle not in rapport.options_restaurees:
                rapport.options_restaurees.append(cle)

    finally:
        _en_cours.discard(guild.id)

    return rapport
