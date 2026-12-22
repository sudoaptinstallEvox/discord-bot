## By j6hf - alertes.py
## Pas de betises avec mon bot

from securite import evenements


async def notifier(bot, incident: dict, *, ouverture: bool,
                   escalation: bool = False, alerte: bool = True) -> None:
    if incident is None or not alerte:
        return
    if not ouverture and not escalation:
        return

    gid = incident.get("serveur")
    if not gid:
        return

    guild = bot.get_guild(int(gid))
    if guild is None:
        return

    try:
        from cogs.journaux import est_actif, log_mybot
    except Exception:
        return

    if not est_actif(guild.id, "mybot_protection"):
        return

    type_incident = incident.get("type", "")
    severite = incident.get("severite", evenements.SUSPECT)
    faits = len(incident.get("faits") or [])

    lignes = [
        f"Protection : **{evenements.libelle_type(type_incident)}**",
        f"Sévérité : **{severite}**",
        f"Faits observés : {faits}",
    ]
    if incident.get("ressource"):
        lignes.append(f"Ressource : {incident['ressource']}")
    if incident.get("auteur"):
        lignes.append(f"Auteur : <@{incident['auteur']}>")

    actions = [a.get("detail", "") for a in (incident.get("actions") or [])
               if isinstance(a, dict) and a.get("detail")]
    lignes.append("Actions appliquées : "
                  + ("; ".join(actions[:5]) if actions
                     else "aucune action automatique"))

    titre = ("Incident aggravé" if escalation and not ouverture
             else "Protection déclenchée")
    try:
        await log_mybot(
            guild, "mybot_protection", titre, "\n".join(lignes)[:1024],
            extra={"Incident": str(incident.get("id", ""))[:20],
                   "État": incident.get("etat", "ouvert")})
    except Exception:
        pass
