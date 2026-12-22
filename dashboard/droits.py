## By j6hf - droits.py
## Pas de betises avec mon bot

from aiohttp import web

from dashboard.constantes import LOGGER

ACTIONS_ROLE = {"add_role", "remove_role", "toggle_role"}


def acteur(request):
    getter = getattr(request, "get", None)
    return getter("monbot_member") if getter is not None else None


def est_administrateur(guild, member):
    return member.guild_permissions.administrator or member.id == getattr(guild, "owner_id", None)


def _dictionnaire(value):
    return value if isinstance(value, dict) else {}


def _liste(value):
    return value if isinstance(value, list) else []


def _roles_boutons(config):
    for item in _liste(config.get("items")):
        for bouton in _liste(_dictionnaire(item).get("buttons")):
            bouton = _dictionnaire(bouton)
            for action in [*_liste(bouton.get("actions")), bouton]:
                action = _dictionnaire(action)
                genre = action.get("type") or action.get("action")
                if isinstance(genre, str) and genre in ACTIONS_ROLE:
                    yield action.get("role_id")


def _roles_articles(config):
    for article in _liste(config.get("articles")):
        article = _dictionnaire(article)
        if article.get("recompense") == "role":
            yield article.get("role_id")


def _roles_commandes(config):
    for slot in _dictionnaire(config.get("slots")).values():
        slot = _dictionnaire(slot)
        if slot.get("type") in ("role_add", "role_remove"):
            yield _dictionnaire(slot.get("contenu")).get("role_id")


def _roles_automatiques(config):
    yield from _liste(config.get("role_ids"))
    yield _dictionnaire(config.get("voice")).get("role_id")


def _roles_tag(config):
    tagroles = _dictionnaire(config.get("tagroles"))
    yield from _liste(tagroles.get("roles_add"))
    yield from _liste(tagroles.get("roles_remove"))


EXTRACTEURS = {
    "autoroles": _roles_automatiques,
    "captcha": lambda config: [
        *_liste(config.get("role_ids")), *_liste(config.get("unverified_role_ids"))
    ],
    "custom_commands": _roles_commandes,
    "economy": _roles_articles,
    "embeds": _roles_boutons,
    "rules": lambda config: [
        *_liste(config.get("roles_ajout")), *_liste(config.get("roles_retrait"))
    ],
    "shop": _roles_articles,
    "systems": _roles_tag,
}


def roles_delegues(category, config):
    extraire = EXTRACTEURS.get(category)
    if extraire is None or not isinstance(config, dict):
        return set()
    return {
        str(value) for value in extraire(config)
        if isinstance(value, (str, int)) and not isinstance(value, bool)
        and str(value).isascii() and str(value).isdecimal()
    }


def verifier_roles_delegues(guild, member, category, ancien, nouveau):
    if member is None or est_administrateur(guild, member):
        return
    from cogs.commandes_personnalisees import PERMISSIONS_ROLE_SENSIBLES

    ajoutes = roles_delegues(category, nouveau) - roles_delegues(category, ancien)
    for role_id in ajoutes:
        role = guild.get_role(int(role_id))
        if role is None:
            continue
        if role >= member.top_role:
            raise web.HTTPForbidden(
                text="Tu ne peux pas faire attribuer par le bot un rôle égal ou supérieur au tien."
            )
        if any(getattr(role.permissions, nom, False) for nom in PERMISSIONS_ROLE_SENSIBLES):
            raise web.HTTPForbidden(
                text="Seul un administrateur peut faire attribuer un rôle doté de permissions de gestion."
            )


def verifier_salon_acteur(request, channel):
    member = acteur(request)
    if member is None or channel is None:
        return
    permissions = channel.permissions_for(member)
    if not permissions.view_channel or not permissions.send_messages:
        raise web.HTTPForbidden(text="Tu ne peux pas publier dans un salon où tu n’as pas le droit d’écrire.")


def journaliser(guild_id, user_id, categorie, action):
    try:
        from core import smartlog

        smartlog.noter(guild_id, categorie, user_id, action, "ok")
    except Exception:
        LOGGER.exception("Journalisation d’une action du dashboard impossible.")
