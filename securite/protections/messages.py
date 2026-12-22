## By j6hf - messages.py
## Pas de betises avec mon bot

import hashlib
import re
import time
from collections import deque
from urllib.parse import urlparse

import discord
from core import stockage as storage
from core import ui
from securite import actions, evenements, incidents, niveaux, stockage

from securite.protections.membres import alertes_flag


INVITE_RE = re.compile(
    r"(?:https?://)?(?:www\.)?"
    r"(?:discord(?:app)?\.com/invite|discord\.gg|discord\.me|discord\.io|"
    r"dsc\.gg|invite\.gg)"
    r"/+([A-Za-z0-9-]{2,32})",
    re.IGNORECASE,
)
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'`]+", re.IGNORECASE)
EVERYONE_RE = re.compile(r"(?<![\w])@(?:everyone|here)(?!\w)", re.IGNORECASE)

_INVITES_RESOLUES = {}
_TTL_INVITE = 600


def _norm_domaine(d: str) -> str:
    d = (d or "").strip().lower()
    if d.startswith("www."):
        d = d[4:]
    return d.rstrip(".")

_mem = {}
_SANCTIONS_SPAM = {}

_TTL_MEM = 600


def _bloc_membre(gid: int, uid: int) -> dict:
    compte = _mem.setdefault(gid, {})
    bloc = compte.setdefault(uid, {
        "msgs": deque(),
        "salons": deque(),
        "mentions": deque(),
    })
    return bloc


def _purger(bloc: dict, now: float) -> None:
    for cle in ("msgs", "salons", "mentions"):
        d = bloc.get(cle)
        while d and now - d[0][0] > _TTL_MEM:
            d.popleft()


def _purger_mem() -> None:
    now = time.time()
    for gid in list(_mem):
        for uid in list(_mem[gid]):
            _purger(_mem[gid][uid], now)
            if not (_mem[gid][uid]["msgs"] or _mem[gid][uid]["salons"]
                    or _mem[gid][uid]["mentions"]):
                del _mem[gid][uid]
        if not _mem[gid]:
            del _mem[gid]


def _est_exempt(conf: dict, guild: discord.Guild,
                member: discord.Member, salon_id: int, chantier: str) -> bool:
    if member is None:
        return False
    if actions.est_exempt(conf, member):
        return True
    try:
        if storage.est_whiteliste(guild.id, member.id):
            return True
    except Exception:
        pass

    protection = conf.get(chantier) or {}
    exemp = conf.get("exemptions") or {}
    if salon_id in (exemp.get("salons") or []) \
            or salon_id in (protection.get("exempt_salons") or []):
        return True
    roles_ids = {r.id for r in getattr(member, "roles", []) if r is not None}
    if (roles_ids & set(protection.get("exempt_roles") or [])
            or roles_ids & set(exemp.get("roles") or [])):
        return True
    return False


def _actions_permises(conf: dict, liste: list) -> list:
    return [a for a in (liste or []) if niveaux.action_auto_permise(conf, a)]


def _a_role_autorise(conf: dict, chantier: str,
                     member: discord.Member) -> bool:
    if member is None:
        return False
    ids = set()
    try:
        ids = {int(r) for r in
               (conf.get(chantier) or {}).get("roles_autorises") or []}
    except (TypeError, ValueError):
        return False
    if not ids:
        return False
    return bool(ids & {r.id for r in getattr(member, "roles", [])
                       if r is not None})


_ACTIONS_FIXES = {
    "anti_spam": ["supprimer", "mute"],
    "anti_mention": ["supprimer", "mute"],
}


async def _traiter_violation(bot, message: discord.Message, conf: dict,
                             type_incident: str, severite: str, detail: str,
                             chantier: str) -> None:
    gid = message.guild.id
    incident, ouverture = incidents.recenser(
        gid, type_incident, auteur_id=message.author.id,
        severite=severite, confiable=False, fait=detail,
        ressource=f"#{getattr(message.channel, 'name', message.channel.id)}")

    escalade = bool(incident.get("escalade_recente"))
    actions_appliques = incident.get("actions") or []

    cfg = conf.get(chantier) or {}
    if chantier in _ACTIONS_FIXES:
        demandees = _ACTIONS_FIXES[chantier]
        actes = [a for a in demandees
                 if niveaux.action_auto_permise(conf, a)]
        if chantier == "anti_spam" and "mute" not in actes:
            actes = list(demandees)
    else:
        actes = _actions_permises(conf, cfg.get("actions") or [])
    mute_minutes = int(cfg.get("mute_minutes") or 10)
    raison = cfg.get("raison_sanction") or (
        f"protection de sécurité du serveur ({evenements.libelle_type(type_incident)})")

    nom_supprime = False
    cascade = []
    spam_actif_jusqua = 0.0
    if chantier == "anti_spam":
        spam_actif_jusqua = _SANCTIONS_SPAM.get((gid, message.author.id), 0.0)
        if ouverture and spam_actif_jusqua <= time.time():
            _SANCTIONS_SPAM[(gid, message.author.id)] = (
                time.time() + max(60, min(mute_minutes, 40320) * 60))

    for acte in actes:
        if acte == "supprimer":
            res = await actions.supprimer_message(
                message, f"MonBot Sécurité : {raison}")
            nom_supprime = True
        elif acte in ("mute", "avertir") and (
                not ouverture or (chantier == "anti_spam"
                                  and spam_actif_jusqua > time.time())):
            continue
        elif acte == "mute":
            res = await actions.timeout_serv(
                message.guild, message.author, mute_minutes,
                f"MonBot Sécurité : {raison}", bot)
        elif acte == "avertir":
            res = {"fait": True, "ok": True, "detail": "auteur signalé"}
        else:
            continue
        cascade.append(res)

    if cascade:
        incident["actions"] = (actions_appliques + cascade)[-10:]
        stockage.mark_etat()

    if (chantier == "anti_spam" and ouverture
            and spam_actif_jusqua <= time.time() and cascade):
        try:
            mention = message.author.mention
            e_interdit = str(ui.icone("cross") or "")
            mute_ok = any(r.get("ok") and "mute" in r.get("detail", "")
                          for r in cascade)
            suppression_ok = any(r.get("ok") and "message supprimé" in
                                 r.get("detail", "") for r in cascade)
            if mute_ok and suppression_ok:
                statut = (f"tes messages ont été supprimés et tu es rendu "
                          f"muet **{mute_minutes} minutes**")
            elif suppression_ok:
                statut = "le message spam a été supprimé"
            elif mute_ok:
                statut = f"tu es rendu muet **{mute_minutes} minutes**"
            else:
                statut = "le spam a été détecté, mais la sanction a échoué"
            await message.channel.send(
                f"{e_interdit}{' ' if e_interdit else ''}{mention}, "
                f"{statut}. Merci de ralentir.",
                allowed_mentions=discord.AllowedMentions(
                    users=[message.author], roles=False, everyone=False))
        except Exception:
            pass

    await alertes_flag(bot, incident, ouverture,
                       escalade=escalade or nom_supprime,
                       alerte=(chantier != "anti_spam"))


async def _antispam(bot, message: discord.Message, conf: dict) -> bool:
    ar = conf.get("anti_raid") or {}
    sp = conf.get("anti_spam") or {}
    if not ar.get("actif", True) or not sp.get("actif", True):
        return False
    if _est_exempt(conf, message.guild, message.author,
                   message.channel.id, "anti_spam"):
        return False
    if _a_role_autorise(conf, "anti_spam", message.author) \
            or _a_role_autorise(conf, "anti_raid", message.author):
        return False

    gid, uid = message.guild.id, message.author.id
    now = time.time()
    facteur = niveaux.facteur_seuils(conf)

    empreinte = (message.content or "").strip().lower()
    if message.attachments:
        empreinte += "|" + "|".join(
            f"{piece.filename.casefold()}:{piece.size}"
            for piece in message.attachments)
    if message.embeds:
        empreinte += "|" + "|".join(
            str(embed.url or embed.title or "")[:200].casefold()
            for embed in message.embeds)
    marqueur = hashlib.sha256(empreinte.encode("utf-8", "ignore")).hexdigest()

    bloc = _bloc_membre(gid, uid)
    _purger(bloc, now)
    bloc["msgs"].append((now, marqueur, message.channel.id))
    bloc["salons"].append((now, message.channel.id))

    fen_flood = max(2, int(sp.get("flood_fenetres") or 5))
    flood_n = max(3, round((sp.get("flood_messages") or 6) * facteur))
    n_flood = sum(1 for t, _h, _c in bloc["msgs"] if now - t <= fen_flood)
    if n_flood >= flood_n:
        crit = n_flood >= flood_n * 2
        await _traiter_violation(
            bot, message, conf, "spam_flood",
            evenements.CRITIQUE if crit else evenements.SUSPECT,
            f"{n_flood} messages du même membre en {fen_flood} s "
            f"(seuil : {flood_n})", "anti_spam")
        return True

    fen_dup = max(10, int(sp.get("dup_fenetres") or 30))
    dup_n = max(2, round((sp.get("dup_messages") or 3) * facteur))
    n_dup = sum(1 for t, h2, _c in bloc["msgs"]
                if h2 == marqueur and now - t <= fen_dup)
    if n_dup >= dup_n:
        crit = n_dup >= dup_n * 2
        await _traiter_violation(
            bot, message, conf, "spam_dupliques",
            evenements.CRITIQUE if crit else evenements.SUSPECT,
            f"{n_dup} messages identiques en {fen_dup} s "
            f"(seuil : {dup_n})", "anti_spam")
        return True

    fen_sal = max(10, int(sp.get("multi_salon_fenetres") or 20))
    sal_n = max(3, round((sp.get("multi_salon_messages") or 4) * facteur))
    salons = {c for t, c in bloc["salons"] if now - t <= fen_sal}
    if len(salons) >= sal_n:
        await _traiter_violation(
            bot, message, conf, "spam_salons", evenements.SUSPECT,
            f"spam diffusé dans {len(salons)} salons en {fen_sal} s "
            f"(seuil : {sal_n})", "anti_spam")
        return True
    return False


async def _resoudre_invitation(bot, guild: discord.Guild, code: str) -> int:
    entry = _INVITES_RESOLUES.get(code)
    if entry and time.time() - entry[1] < _TTL_INVITE:
        return entry[0]
    try:
        invite = await bot.fetch_invite(code, with_counts=False)
        gid = invite.guild.id if invite.guild else None
    except Exception:
        gid = None
    _INVITES_RESOLUES[code] = (gid, time.time())
    return gid


COMPAT_MODES_LIEN = {
    "bloquer_tous": "aucun",
    "liste_blanche": "tous_sauf_discord",
    "autoriser": "tous",
}


async def _antilien(bot, message: discord.Message, conf: dict) -> None:
    lk = conf.get("anti_lien") or {}
    if not lk.get("actif"):
        return
    if _est_exempt(conf, message.guild, message.author,
                   message.channel.id, "anti_lien"):
        return
    if _a_role_autorise(conf, "anti_lien", message.author):
        return

    contenu = message.content or ""
    codes = [c for c in INVITE_RE.findall(contenu)]
    urls = URL_RE.findall(contenu)
    if not codes and not urls:
        return

    autorisees = {str(c).strip().lower().lstrip("/")
                  for c in (lk.get("invitations_autorisees") or [])
                  if str(c).strip()}
    if autorisees:
        def _code_du(morceau: str) -> str:
            m = INVITE_RE.search(morceau or "")
            return m.group(1).lower() if m else ""
        codes = [c for c in codes if c.lower() not in autorisees]
        urls = [u for u in urls if _code_du(u) not in autorisees]
        if not codes and not urls:
            return

    mode = (lk.get("mode_lien") or "tous")
    mode = COMPAT_MODES_LIEN.get(mode, mode)
    if mode == "tous":
        return

    violation = None
    if codes and mode in ("aucun", "tous_sauf_discord"):
        violation = f"invitation interdite ({codes[0]})"
    elif mode == "aucun":
        for u in urls:
            try:
                host = (urlparse(
                    u if u.lower().startswith(("http://", "https://"))
                    else "http://" + u).hostname or "").lower()
            except Exception:
                continue
            host = _norm_domaine(host)
            if host:
                violation = f"lien interdit ({host})"
                break
        if violation is None:
            violation = f"lien interdit ({urls[0][:40]})"

    if violation is None:
        return

    await _traiter_violation(
        bot, message, conf, "invitation" if "invitation" in violation
        else "lien_interdit", evenements.SUSPECT,
        f"{violation} — dans « #{getattr(message.channel, 'name', '?')} »",
        "anti_lien")


async def _antimention(bot, message: discord.Message, conf: dict) -> None:
    mn = conf.get("anti_mention") or {}
    if not mn.get("actif"):
        return
    if _est_exempt(conf, message.guild, message.author,
                   message.channel.id, "anti_mention"):
        return
    if _a_role_autorise(conf, "anti_mention", message.author):
        return

    perms = getattr(message.author, "guild_permissions", None)
    if perms is not None and perms.mention_everyone:
        return

    if mn.get("everyone") and getattr(message, "mention_everyone", False):
        await _traiter_violation(
            bot, message, conf, "mention_massive", evenements.SUSPECT,
            "mention @everyone / @here interdite par la configuration",
            "anti_mention")
        return

    n_users = len(message.mentions)
    n_roles = len(message.role_mentions)
    if not n_users and not n_roles:
        return
    seuil_users = _seuil_mention(conf, mn, "max_utilisateurs", 5)
    seuil_roles = _seuil_mention(conf, mn, "max_roles", 3)
    details = []
    grave = False
    if n_users >= seuil_users:
        details.append(f"{n_users} membres mentionnés (seuil {seuil_users})")
        grave = grave or n_users >= seuil_users * 2
    if n_roles >= seuil_roles:
        details.append(f"{n_roles} rôles mentionnés (seuil {seuil_roles})")
        grave = grave or n_roles >= seuil_roles * 2
    if details:
        await _traiter_violation(
            bot, message, conf, "mention_massive",
            evenements.CRITIQUE if grave else evenements.SUSPECT,
            "mention massive — " + " et ".join(details), "anti_mention")


def _seuil_mention(conf: dict, mn: dict, cle: str, defaut: int) -> int:
    brut = mn.get(cle, defaut)
    if isinstance(brut, bool):
        brut = defaut
    elif not isinstance(brut, int):
        try:
            brut = int(brut)
        except Exception:
            brut = defaut
    try:
        facteur = niveaux.facteur_seuils(conf)
    except Exception:
        facteur = 1.0
    return max(2, int(max(1, brut) * facteur))


async def traiter_message(bot, message: discord.Message) -> None:
    if message.guild is None or message.author.bot:
        return
    if not isinstance(message.author, discord.Member):
        return
    conf = stockage.config(message.guild.id)
    if not conf.get("actif"):
        return

    _purger_mem()
    if await _antispam(bot, message, conf):
        return
    await _antilien(bot, message, conf)
    await _antimention(bot, message, conf)


async def traiter_edition(bot, before: discord.Message,
                          after: discord.Message) -> None:
    if after.guild is None or after.author.bot:
        return
    if (before.content or "") == (after.content or ""):
        return
    await traiter_message(bot, after)


def purger_memoire() -> None:
    _purger_mem()
    now = time.time()
    for code in list(_INVITES_RESOLUES):
        _code, t = _INVITES_RESOLUES[code]
        if now - t > _TTL_INVITE:
            del _INVITES_RESOLUES[code]
    for cle, expiration in list(_SANCTIONS_SPAM.items()):
        if now >= expiration:
            del _SANCTIONS_SPAM[cle]


def purger_serveur(gid: int) -> None:
    _mem.pop(gid, None)
    for cle in list(_SANCTIONS_SPAM):
        if cle[0] == gid:
            del _SANCTIONS_SPAM[cle]

