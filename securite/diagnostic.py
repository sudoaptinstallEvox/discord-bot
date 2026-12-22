## By j6hf - diagnostic.py
## Pas de betises avec mon bot

import discord

from securite import niveaux, stockage

_OK = "✅"
_MANQ = "❌"
_ATTN = "⚠️"

_PERMISSIONS_MESSAGE = {
    "supprimer": discord.Permissions(manage_messages=True),
    "mute": discord.Permissions(moderate_members=True),
}

_PERMISSIONS_NUKE = {
    "retirer_roles": discord.Permissions(manage_roles=True),
    "expulser": discord.Permissions(kick_members=True),
    "bannir": discord.Permissions(ban_members=True),
    "expulser_bot": discord.Permissions(kick_members=True),
    "retirer_roles_ajouteur": discord.Permissions(manage_roles=True),
    "expulser_ajouteur": discord.Permissions(kick_members=True),
    "bannir_ajouteur": discord.Permissions(ban_members=True),
    "aucun": None,
}


def _a_perm(guild: discord.Guild, perm: discord.Permissions) -> bool:
    moi = guild.me
    return moi is not None and bool(moi.guild_permissions & perm)


def etat_protection(guild: discord.Guild, chantier: str) -> tuple:
    conf = stockage.config(guild.id)
    protection = conf.get(chantier) or {}
    actif = bool(conf.get("actif") and protection.get("actif"))
    lignes = []

    if chantier == "anti_raid":
        lignes.append(f"{_OK} détection des arrivées — aucune permission requise")
        seuil_vague = max(3, round((protection.get("vague_membres") or 8)
                                   * niveaux.facteur_seuils(conf)))
        lignes.append(f"{_OK} seuils appliqués : {seuil_vague} membres en "
                      f"{protection.get('vague_fenetre') or 20} s")
        if _a_perm(guild, discord.Permissions(view_audit_log=True)):
            lignes.append(f"{_OK} lecture des logs — destruction "
                          "(ex-anti-nuke) identifiée avec fiabilité")
        else:
            lignes.append(f"{_MANQ} permission « Voir les logs » — "
                          "l'auteur d'une destruction restera inconnu")
        try:
            niv = int(conf.get("niveau", 2))
        except (TypeError, ValueError):
            niv = 2
        sanction_eff = (protection.get("sanction")
                        or ("expulser" if niv >= 3 else "retirer_roles"))
        lignes.append(f"{_OK} sanctions automatiques : {sanction_eff}"
                      f" (niveau {niv}); anti-spam inclus")
        if conf.get("_renfort"):
            lignes.append(f"{_ATTN} RENFORT actif : seuils÷2 (temporaire)")
        return actif, actif, lignes

    if chantier == "anti_nuke":
        if _a_perm(guild, discord.Permissions(view_audit_log=True)):
            lignes.append(f"{_OK} lecture des logs — attribution fiable de l'auteur")
        else:
            lignes.append(f"{_MANQ} permission « Voir les logs » — "
                          "l'auteur des actions ne sera pas identifiable")
            if actif:
                return actif, False, lignes

        sanction = protection.get("sanction") or "aucun"
        perm_nuke = _PERMISSIONS_NUKE.get(sanction)
        if sanction == "aucun":
            lignes.append(f"{_ATTN} sanction configurée : aucune (alerte seule)")
        elif perm_nuke is not None and _a_perm(guild, perm_nuke):
            lignes.append(f"{_OK} sanction « {sanction} » applicable")
        else:
            lignes.append(f"{_MANQ} sanction « {sanction} » : permission "
                          "manquante — l'action échouera")
            if actif:
                return actif, False, lignes
        if not protection.get("punir_admins"):
            lignes.append(f"{_ATTN} administrateurs épargnés (punir_admins)")
        return actif, actif, lignes

    if chantier == "anti_webhook":
        if _a_perm(guild, discord.Permissions(manage_webhooks=True)):
            lignes.append(f"{_OK} permission « Gérer les webhooks »")
            if protection.get("supprimer_suspects"):
                lignes.append(f"{_OK} webhooks suspects supprimés automatiquement")
            elif protection.get("surveillance"):
                lignes.append(f"{_OK} mode surveillance : alerte sans suppression")
        else:
            lignes.append(f"{_MANQ} permission « Gérer les webhooks » — "
                          "suppression automatique impossible")
            if actif:
                return actif, False, lignes
        return actif, actif, lignes

    if chantier == "anti_bot":
        actes = protection.get("actions") or []
        if not actes:
            lignes.append(f"{_ATTN} aucune action configurée : alerte seule")
            return actif, actif, lignes
        besoin = [(a, _PERMISSIONS_NUKE.get(a)) for a in actes]
        manques = [a for a, p in besoin if p is not None and not _a_perm(guild, p)]
        if manques:
            lignes.append(f"{_MANQ} permissions manquantes pour : "
                          + ", ".join(manques))
            if actif:
                return actif, False, lignes
        lignes.append(f"{_OK} actions configurées : " + ", ".join(actes))
        return actif, actif, lignes

    if chantier in ("anti_spam", "anti_lien", "anti_mention"):
        actes = protection.get("actions") or []
        if not actes:
            lignes.append(f"{_ATTN} aucune action configurée (alerte seule)")
            return actif, actif, lignes
        besoin = [p for a in actes
                  if (p := _PERMISSIONS_MESSAGE.get(a)) is not None]
        manques = [a for a in actes
                   if a in _PERMISSIONS_MESSAGE
                   and not _a_perm(guild, _PERMISSIONS_MESSAGE[a])]
        if manques:
            lignes.append(f"{_MANQ} permissions manquantes pour : "
                          + ", ".join(manques))
            if actif:
                return actif, False, lignes
        lignes.append(f"{_OK} actions : " + ", ".join(actes))
        return actif, actif, lignes

    lignes.append(f"{_ATTN} protection inconnue : dossier incomplet")
    return actif, False, lignes


def bilan(guild: discord.Guild) -> dict:
    res = {}
    for chantier in ("anti_raid", "anti_nuke", "anti_webhook", "anti_bot",
                     "anti_spam", "anti_lien", "anti_mention"):
        actif, op, lignes = etat_protection(guild, chantier)
        emoji = _OK if (actif and op) else _ATTN if actif else _MANQ
        res[chantier] = (emoji, lignes[0] if lignes else "")
    return res


