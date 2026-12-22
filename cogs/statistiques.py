## By j6hf - statistiques.py
## Pas de betises avec mon bot

import datetime
import time
import traceback

import discord
from discord.ext import commands, tasks

from core import ui
from core.stockage import stats_config, sauvegarder_json, STATS_FILE
from core.erreurs import message_erreur


async def _check_acces_stats(interaction: discord.Interaction) -> bool:
    try:
        from cogs.permissions import acces_panneau
        ok, raison = acces_panneau(interaction, "config.stats")
        if not ok:
            await interaction.response.send_message(f"✕ {raison}", ephemeral=True)
            return False
        return True
    except Exception:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Cette action est réservée aux administrateurs du serveur.", ephemeral=True)
            return False
        return True


CATEGORIE_NOM = "📊・STATISTIQUES"
INTERVALLE_S = 5
DELAI_RENOMMER_S = 300

STATS = {
    "total_humains": ("membres", "Membres humains", "👥"),
    "en_ligne": ("membres", "En ligne", "🟢"),
    "inactifs": ("membres", "Inactifs", "🌙"),
    "dnd": ("membres", "Ne pas déranger", "⛔"),
    "hors_ligne": ("membres", "Hors ligne", "⚫"),
    "bots": ("membres", "Bots", "🤖"),
    "total_comptes": ("membres", "Total des comptes", "📊"),
    "par_role": ("membres", "Rôle suivi", "🎭"),
    "en_vocal": ("vocal", "En vocal", "🔊"),
    "humains_vocal": ("vocal", "Humains en vocal", "🎧"),
    "bots_vocal": ("vocal", "Bots en vocal", "🤖"),
    "vocaux_occupes": ("vocal", "Vocaux occupés", "🎙️"),
    "total_vocaux": ("vocal", "Salons vocaux", "🔉"),
    "nom_serveur": ("serveur", "Nom du serveur", "🏠"),
    "creation": ("serveur", "Création du serveur", "📅"),
    "nb_roles": ("serveur", "Rôles", "🧷"),
    "salons_texte": ("serveur", "Salons texte", "💬"),
    "categories": ("serveur", "Catégories", "📁"),
    "nouveaux": ("serveur", "Nouveaux (7 j)", "🆕"),
    "premium_actifs": ("activite", "Actifs (24 h)", "⚡"),
    "premium_arrivees": ("activite", "Arrivées (24 h)", "📥"),
    "premium_departs": ("activite", "Départs (24 h)", "📤"),
}

ACTIVITE_PREMIUM_KEYS = ("premium_actifs", "premium_arrivees", "premium_departs")

STATUTS = ("en_ligne", "inactifs", "dnd", "hors_ligne")

MODES = {
    "vocal": "Vocaux uniquement",
    "message": "Message uniquement",
    "les_deux": "Vocaux + message",
}

DEFAUT_VOCAL = ["total_humains", "bots", "en_vocal"]
DEFAUT_MESSAGE = ["total_humains", "bots", "total_comptes", "en_ligne",
                  "humains_vocal", "nb_roles", "salons_texte", "total_vocaux"]


def _defaut_conf() -> dict:
    return {
        "actif": False,
        "mode": "vocal",
        "stats_vocal": list(DEFAUT_VOCAL),
        "stats_message": list(DEFAUT_MESSAGE),
        "role_suivi_id": None,
        "categorie_id": None,
        "salons": {},
        "salon_msg_id": None,
        "message_id": None,
        "dernieres": {},
        "renommes": {},
        "dernier_texte": None,
    }


def get_conf(guild_id: int) -> dict:
    conf = stats_config.setdefault(str(guild_id), {})
    if not isinstance(conf, dict):
        conf = {}
        stats_config[str(guild_id)] = conf
    for k, v in _defaut_conf().items():
        conf.setdefault(k, v)
    conf["stats_vocal"] = [s for s in (conf.get("stats_vocal") or []) if s in STATS]
    conf["stats_message"] = [s for s in (conf.get("stats_message") or []) if s in STATS]
    if not isinstance(conf.get("salons"), dict):
        conf["salons"] = {}
    if not isinstance(conf.get("dernieres"), dict):
        conf["dernieres"] = {}
    if not isinstance(conf.get("renommes"), dict):
        conf["renommes"] = {}
    return conf


def sauvegarder():
    sauvegarder_json(STATS_FILE, stats_config)


def modes_actifs(conf: dict) -> set:
    mode = conf.get("mode", "vocal")
    if mode == "les_deux":
        return {"vocal", "message"}
    return {mode} if mode in ("vocal", "message") else {"vocal"}


def presences_ok(guild) -> bool:
    try:
        off = discord.Status.offline
        return any(getattr(m, "status", off) != off for m in getattr(guild, "members", []))
    except Exception:
        return False


def calculer(guild) -> dict:
    vals = {}
    try:
        membres = [m for m in getattr(guild, "members", [])]
    except Exception:
        membres = []
    humains = [m for m in membres if not getattr(m, "bot", False)]
    bots = [m for m in membres if getattr(m, "bot", False)]
    pok = presences_ok(guild)

    def statut(s):
        if not pok:
            return "n/a"
        try:
            return str(sum(1 for m in humains if getattr(m, "status", None) == s))
        except Exception:
            return "n/a"

    vals["total_humains"] = str(len(humains))
    vals["en_ligne"] = statut(discord.Status.online)
    vals["inactifs"] = statut(discord.Status.idle)
    vals["dnd"] = statut(discord.Status.dnd)
    if pok:
        try:
            off = discord.Status.offline
            vals["hors_ligne"] = str(sum(1 for m in humains if getattr(m, "status", off) == off))
        except Exception:
            vals["hors_ligne"] = "n/a"
    else:
        vals["hors_ligne"] = "n/a"
    vals["bots"] = str(len(bots))
    try:
        vals["total_comptes"] = str(guild.member_count or (len(humains) + len(bots)))
    except Exception:
        vals["total_comptes"] = str(len(humains) + len(bots))

    vals["par_role"] = "n/a"
    vals["_par_role_nom"] = "?"
    try:
        rid = get_conf(guild.id).get("role_suivi_id")
        role = guild.get_role(int(rid)) if rid else None
        if role is not None:
            vals["_par_role_nom"] = role.name
            vals["par_role"] = str(sum(1 for m in membres if role in (getattr(m, "roles", []) or [])))
    except Exception:
        pass

    try:
        salons_voc = list(getattr(guild, "voice_channels", []) or [])
        en_voc = [m for s in salons_voc for m in (getattr(s, "members", []) or [])]
        vals["en_vocal"] = str(len(en_voc))
        vals["humains_vocal"] = str(sum(1 for m in en_voc if not getattr(m, "bot", False)))
        vals["bots_vocal"] = str(sum(1 for m in en_voc if getattr(m, "bot", False)))
        vals["vocaux_occupes"] = str(sum(1 for s in salons_voc if getattr(s, "members", None)))
        vals["total_vocaux"] = str(len(salons_voc))
    except Exception:
        for k in ("en_vocal", "humains_vocal", "bots_vocal", "vocaux_occupes", "total_vocaux"):
            vals[k] = "n/a"

    try:
        vals["nom_serveur"] = str(guild.name)
    except Exception:
        vals["nom_serveur"] = "?"
    try:
        vals["creation"] = guild.created_at.strftime("%d/%m/%Y")
    except Exception:
        vals["creation"] = "n/a"
    try:
        vals["nb_roles"] = str(len(getattr(guild, "roles", []) or []))
        vals["salons_texte"] = str(len(getattr(guild, "text_channels", []) or []))
        vals["categories"] = str(len(getattr(guild, "categories", []) or []))
    except Exception:
        vals.setdefault("nb_roles", "n/a")
        vals.setdefault("salons_texte", "n/a")
        vals.setdefault("categories", "n/a")
    try:
        limite = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
        vals["nouveaux"] = str(sum(
            1 for m in humains
            if getattr(m, "joined_at", None) and m.joined_at.replace(tzinfo=datetime.timezone.utc)
            > limite))
    except Exception:
        vals["nouveaux"] = "n/a"

    for cle in ACTIVITE_PREMIUM_KEYS:
        vals[cle] = "n/a"
    try:
        from cogs.premium import stats_activite as _stats_act, premium_actif as _premium_ok
        if _premium_ok(guild.id):
            act = _stats_act(guild.id)
            vals["premium_actifs"] = str(act.get("actifs_24h", 0))
            vals["premium_arrivees"] = str(act.get("arrivees_24h", 0))
            vals["premium_departs"] = str(act.get("departs_24h", 0))
    except Exception:
        pass
    return vals


def nom_salon(cle: str, valeur: str, nom_role: str = "?") -> str:
    prefixe = STATS[cle][2]
    if cle == "par_role":
        return f"{prefixe}・{(nom_role or '?')[:20]} : {valeur}"[:100]
    if cle == "nom_serveur":
        return f"{prefixe}・{valeur}"[:100]
    return f"{prefixe}・{STATS[cle][1]} : {valeur}"[:100]


def texte_message(vals: dict, selection: list) -> str:
    blocs = {"membres": [], "vocal": [], "serveur": [], "activite": []}
    for cle in selection:
        info = STATS.get(cle)
        if not info:
            continue
        section, label, emoji = info
        valeur = vals.get(cle, "n/a")
        if valeur in (None, "", "n/a"):
            continue
        if cle == "par_role":
            nom_role = vals.get("_par_role_nom", "?")
            if not nom_role or nom_role == "?":
                continue
            blocs[section].append(f"{emoji} {label} ({nom_role}) : **{valeur}**")
        else:
            blocs[section].append(f"{emoji} {label} : **{valeur}**")
    titres = {"membres": "👥 **__MEMBRES__**", "vocal": "🔊 **__EN VOCAL__**",
              "serveur": "🏠 **__SERVEUR__**", "activite": "⚡ **__ACTIVITÉ (24 h)__**"}
    parties = []
    for section in ("membres", "vocal", "serveur", "activite"):
        if blocs[section]:
            parties.append(titres[section] + "\n" + "\n".join(f"▶️ {ligne}" for ligne in blocs[section]))
    corps = "\n\n".join(parties) or "*Aucune statistique disponible.*"
    return f"**📊 STATISTIQUES DU SERVEUR**\n-# Actualisation automatique\n\n{corps}"


def embed_stats(texte: str) -> discord.Embed:
    return ui.embed("Statistiques du serveur", texte,
                    sous_titre="Actualisation automatique", brut=True)


def _categorie(guild) -> object | None:
    conf = get_conf(guild.id)
    cat = guild.get_channel(conf["categorie_id"]) if conf.get("categorie_id") else None
    if isinstance(cat, discord.CategoryChannel):
        return cat
    for c in getattr(guild, "categories", []) or []:
        if c.name == CATEGORIE_NOM:
            conf["categorie_id"] = c.id
            sauvegarder()
            return c
    return None


async def _creer_categorie(guild):
    me = guild.me
    if me is None or not me.guild_permissions.manage_channels:
        raise PermissionError("Permission Gérer les salons requise.")
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=True, connect=False),
        me: discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True),
    }
    cat = await guild.create_category(CATEGORIE_NOM, overwrites=overwrites,
                                      reason="Statistiques MonBot : catégorie")
    get_conf(guild.id)["categorie_id"] = cat.id
    sauvegarder()
    return cat


def _trouver_salon_vocal(cat, cle: str):
    prefixe = STATS[cle][2] + "・"
    for s in getattr(cat, "voice_channels", []) or []:
        if s.name.startswith(prefixe):
            return s
    return None


async def assurer_vocal(guild) -> tuple[list, list]:
    conf = get_conf(guild.id)
    selection = [s for s in conf.get("stats_vocal", []) if s in STATS]
    if not selection:
        return [], []
    cat = _categorie(guild) or await _creer_categorie(guild)
    crees, reutilises = [], []
    for cle in selection:
        salon = guild.get_channel((conf.get("salons") or {}).get(cle)) if (conf.get("salons") or {}).get(cle) else None
        if not isinstance(salon, discord.VoiceChannel):
            salon = _trouver_salon_vocal(cat, cle)
            if salon is not None:
                reutilises.append(salon.name)
        if not isinstance(salon, discord.VoiceChannel):
            vals = calculer(guild)
            salon = await guild.create_voice_channel(
                nom_salon(cle, vals.get(cle, "?"), vals.get("_par_role_nom", "?")),
                category=cat, reason=f"Statistiques MonBot : {cle}")
            crees.append(salon.name)
        conf["salons"][cle] = salon.id
    sauvegarder()
    return crees, reutilises


async def nettoyer_inutiles(guild) -> list:
    conf = get_conf(guild.id)
    selection = set(conf.get("stats_vocal", []))
    supprimes = []
    for cle, sid in list((conf.get("salons") or {}).items()):
        if cle in selection:
            continue
        salon = guild.get_channel(sid)
        if isinstance(salon, discord.VoiceChannel):
            cat = _categorie(guild)
            if cat is not None and salon.category_id == cat.id:
                try:
                    await salon.delete(reason="Statistiques MonBot : statistique désactivée")
                    supprimes.append(cle)
                except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                    pass
        conf["salons"].pop(cle, None)
    sauvegarder()
    return supprimes


async def publier_message(guild, salon) -> object | None:
    conf = get_conf(guild.id)
    if conf.get("message_id"):
        try:
            existant = await salon.fetch_message(int(conf["message_id"]))
            return existant
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError):
            pass
    vals = calculer(guild)
    msg = await salon.send(embed=embed_stats(texte_message(vals, conf.get("stats_message", []))),
                           allowed_mentions=discord.AllowedMentions.none())
    conf["message_id"] = msg.id
    conf["salon_msg_id"] = salon.id
    conf["dernier_texte"] = texte_message(vals, conf.get("stats_message", []))
    for cle in conf.get("stats_message", []):
        if cle in vals:
            conf["dernieres"][cle] = vals[cle]
    sauvegarder()
    return msg


async def appliquer(guild, force: bool = False) -> dict:
    conf = get_conf(guild.id)
    if not conf.get("actif"):
        return {"renommes": 0, "message": False}
    modes = modes_actifs(conf)
    vals = calculer(guild)
    resultat = {"renommes": 0, "message": False}
    maintenant = time.time()
    modifie = False

    if "vocal" in modes:
        for cle in conf.get("stats_vocal", []):
            if cle not in STATS or cle not in vals:
                continue
            if vals[cle] == "n/a":
                continue
            if not force and conf["dernieres"].get(cle) == vals[cle]:
                continue
            dernier = float(conf["renommes"].get(cle, 0) or 0)
            if not force and maintenant - dernier < DELAI_RENOMMER_S:
                continue
            salon = guild.get_channel((conf.get("salons") or {}).get(cle)) if (conf.get("salons") or {}).get(cle) else None
            if not isinstance(salon, discord.VoiceChannel):
                continue
            try:
                await salon.edit(name=nom_salon(cle, vals[cle], vals.get("_par_role_nom", "?")),
                                 reason="Statistiques MonBot : actualisation")
                conf["dernieres"][cle] = vals[cle]
                conf["renommes"][cle] = maintenant
                resultat["renommes"] += 1
                modifie = True
            except discord.HTTPException as e:
                if getattr(e, "status", None) == 429:
                    print(f"[stats] 429 renommage sur {guild.name} : pause respectée.")
                    break
                print(f"[stats] renommage impossible {cle} : {e}")
            except (discord.Forbidden, discord.NotFound):
                pass

    if "message" in modes:
        selection = conf.get("stats_message", [])
        texte = texte_message(vals, selection)
        if force or texte != conf.get("dernier_texte"):
            salon = guild.get_channel(conf["salon_msg_id"]) if conf.get("salon_msg_id") else None
            if not isinstance(salon, discord.TextChannel):
                pass
            else:
                try:
                    msg = None
                    if conf.get("message_id"):
                        try:
                            msg = await salon.fetch_message(int(conf["message_id"]))
                        except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError):
                            msg = None
                    embed = embed_stats(texte)
                    if msg is None:
                        msg = await salon.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
                        conf["message_id"] = msg.id
                    else:
                        await msg.edit(embed=embed)
                    conf["dernier_texte"] = texte
                    for cle in selection:
                        if cle in vals:
                            conf["dernieres"][cle] = vals[cle]
                    resultat["message"] = True
                    modifie = True
                except discord.HTTPException as e:
                    if getattr(e, "status", None) == 429:
                        print(f"[stats] 429 message sur {guild.name} : pause respectée.")
                    else:
                        print(f"[stats] message impossible : {e}")
                except (discord.Forbidden, discord.NotFound):
                    pass

    if modifie:
        try:
            sauvegarder()
        except Exception as e:
            print(f"[stats] sauvegarde impossible : {e}")
    return resultat


def _options_stats(guild_id: int = None, user_id=None):
    if guild_id is None:
        return [discord.SelectOption(label=f"{STATS[k][2]} {STATS[k][1]}"[:100], value=k) for k in STATS]
    try:
        from cogs.premium import premium_editeur_autorise
        est_premium = premium_editeur_autorise(guild_id, user_id)
    except Exception:
        est_premium = False
    cles = [k for k in STATS if est_premium or k not in ACTIVITE_PREMIUM_KEYS]
    return [discord.SelectOption(label=f"{STATS[k][2]} {STATS[k][1]}"[:100], value=k) for k in cles]


class ModeSelect(discord.ui.Select):
    def __init__(self, guild_id: int):
        conf = get_conf(guild_id)
        super().__init__(
            placeholder="Mode : vocal / message / les deux",
            options=[discord.SelectOption(label=v, value=k, default=(k == conf.get("mode", "vocal")))
                     for k, v in MODES.items()],
            min_values=1, max_values=1, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_stats(interaction):
            return
        get_conf(interaction.guild.id)["mode"] = self.values[0]
        sauvegarder()
        nom_mode = MODES[self.values[0]]
        await interaction.response.send_message(
            f"Mode : **{nom_mode}**. Pense à **Déployer**.", ephemeral=True)


class StatsSelect(discord.ui.Select):
    def __init__(self, guild_id: int, cle_conf: str, titre: str, ligne: int, user_id=None):
        conf = get_conf(guild_id)
        actifs = set(conf.get(cle_conf, []))
        options = _options_stats(guild_id, user_id)
        super().__init__(placeholder=f"{titre} : cocher...", options=options,
                         min_values=0, max_values=len(options), row=ligne)
        self.guild_id = guild_id
        self.cle_conf = cle_conf
        self.user_id = user_id
        for opt in self.options:
            if opt.value in actifs:
                opt.default = True

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_stats(interaction):
            return
        try:
            from cogs.premium import premium_editeur_autorise
            autorise_premium = premium_editeur_autorise(self.guild_id, interaction.user.id)
        except Exception:
            autorise_premium = False
        gardees = [v for v in self.values if v in STATS
                   and (autorise_premium or v not in ACTIVITE_PREMIUM_KEYS)]
        if not autorise_premium:
            actuelles = get_conf(self.guild_id).get(self.cle_conf, [])
            gardees.extend(v for v in actuelles
                           if v in ACTIVITE_PREMIUM_KEYS and v not in gardees)
        get_conf(self.guild_id)[self.cle_conf] = gardees
        sauvegarder()
        await interaction.response.send_message(
            f"**{len(gardees)}** statistique(s) enregistrée(s). Pense à **Déployer**.",
            ephemeral=True)


class RoleSuiviSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(placeholder="Rôle suivi (optionnel, pour 'Rôle suivi')",
                         min_values=0, max_values=1, row=2)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_stats(interaction):
            return
        get_conf(interaction.guild.id)["role_suivi_id"] = self.values[0].id if self.values else None
        sauvegarder()
        await interaction.response.send_message(
            f"Rôle suivi : {self.values[0].mention}." if self.values else "Rôle suivi retiré.",
            ephemeral=True)


class SalonMsgSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(placeholder="Salon textuel du message statistique",
                         channel_types=[discord.ChannelType.text], min_values=1, max_values=1, row=1)

    async def callback(self, interaction: discord.Interaction):
        if not await _check_acces_stats(interaction):
            return
        get_conf(interaction.guild.id)["salon_msg_id"] = self.values[0].id
        sauvegarder()
        await interaction.response.send_message(
            f"Salon du message : {self.values[0].mention}. Pense à **Déployer**.", ephemeral=True)


class OptionsPage(discord.ui.View):
    def __init__(self, guild: discord.Guild, page: int, user_id=None):
        super().__init__(timeout=300)
        self.guild = guild
        self.page = page
        self.user_id = user_id
        if page == 1:
            self.add_item(ModeSelect(guild.id))
            self.add_item(StatsSelect(guild.id, "stats_vocal", "Stats vocales", 1, user_id))
            self.add_item(RoleSuiviSelect())
        else:
            self.add_item(StatsSelect(guild.id, "stats_message", "Stats message", 0, user_id))
            self.add_item(SalonMsgSelect())

    def _embed(self):
        conf = get_conf(self.guild.id)
        if self.page == 1:
            desc = (f"**Mode :** {MODES.get(conf.get('mode'), '?')}\n"
                    f"**Stats vocales :** {len(conf.get('stats_vocal', []))} sélectionnée(s)\n"
                    f"**Rôle suivi :** {'<@&' + str(conf['role_suivi_id']) + '>' if conf.get('role_suivi_id') else '*aucun*'}")
        else:
            salon = f"<#{conf['salon_msg_id']}>" if conf.get("salon_msg_id") else "*non défini*"
            desc = (f"**Stats message :** {len(conf.get('stats_message', []))} sélectionnée(s)\n"
                    f"**Salon :** {salon}")
        return ui.embed(f"Statistiques — Réglages (page {self.page}/2)", desc,
                        sous_titre="Panneau d'administration")

    @discord.ui.button(label="Autre page", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=4)
    async def autre(self, interaction, button):
        page = 2 if self.page == 1 else 1
        view = OptionsPage(self.guild, page, user_id=interaction.user.id)
        await interaction.response.edit_message(embed=view._embed(), view=view)

    @discord.ui.button(label="Retour", emoji=ui.icone("arrow_left"), style=discord.ButtonStyle.gray, row=4)
    async def retour(self, interaction, button):
        v = StatsMainView(self.guild)
        await interaction.response.edit_message(embed=v.build_embed(), view=v)


class DeployConfirmView(discord.ui.View):
    def __init__(self, guild: discord.Guild, resume: str):
        super().__init__(timeout=120)
        self.guild = guild
        self.resume = resume

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.green)
    async def confirmer(self, interaction, button):
        if not await _check_acces_stats(interaction):
            return
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        guild = self.guild
        conf = get_conf(guild.id)
        modes = modes_actifs(conf)
        try:
            if "vocal" in modes:
                await assurer_vocal(guild)
                await nettoyer_inutiles(guild)
            if "message" in modes:
                salon = guild.get_channel(conf["salon_msg_id"]) if conf.get("salon_msg_id") else None
                if not isinstance(salon, discord.TextChannel):
                    await interaction.followup.send(
                        "Choisis d'abord le **salon textuel** (page 2 des réglages).", ephemeral=True)
                    return
                await publier_message(guild, salon)
            await appliquer(guild, force=True)
        except PermissionError as e:
            await interaction.followup.send(f"Permissions insuffisantes : {message_erreur(e)}", ephemeral=True)
            return
        except Exception as e:
            traceback.print_exc()
            try:
                await interaction.followup.send(f"Erreur : `{message_erreur(e)}`", ephemeral=True)
            except Exception:
                pass
            return
        v = StatsMainView(guild)
        await interaction.followup.send(content="Déployé et actualisé.",
                                        embed=v.build_embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        await interaction.response.edit_message(content="Déploiement annulé.", view=None)


class ResetConfirmView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=60)
        self.guild = guild

    @discord.ui.button(label="Confirmer", emoji=ui.icone("check"), style=discord.ButtonStyle.red)
    async def confirmer(self, interaction, button):
        if not await _check_acces_stats(interaction):
            return
        stats_config[str(self.guild.id)] = _defaut_conf()
        sauvegarder()
        v = StatsMainView(self.guild)
        await interaction.response.edit_message(
            content="Configuration réinitialisée (salons et message conservés tels quels).",
            embed=v.build_embed(), view=v)

    @discord.ui.button(label="Annuler", emoji=ui.icone("cross"), style=discord.ButtonStyle.gray)
    async def annuler(self, interaction, button):
        v = StatsMainView(self.guild)
        await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)


class StatsMainView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild
        self._maj()

    def _maj(self):
        actif = get_conf(self.guild.id)["actif"]
        self.toggle.label = "Désactiver" if actif else "Activer"
        self.toggle.style = discord.ButtonStyle.red if actif else discord.ButtonStyle.green

    def build_embed(self):
        conf = get_conf(self.guild.id)
        modes = modes_actifs(conf)
        cat = f"<#{conf['categorie_id']}>" if conf.get("categorie_id") else "*non créée*"
        msg = f"<#{conf['salon_msg_id']}>" if conf.get("salon_msg_id") else "*non défini*"
        return ui.embed(
            "Configuration — Statistiques",
            f"**Statut :** {'Activé' if conf.get('actif') else 'Désactivé'}\n"
            f"**Mode :** {MODES.get(conf.get('mode'), '?')}\n"
            f"**Stats vocales :** {len(conf.get('stats_vocal', []))} "
            f"({' + '.join(sorted(modes))})\n"
            f"**Stats message :** {len(conf.get('stats_message', []))}\n"
            f"**Catégorie :** {cat}\n"
            f"**Salon du message :** {msg}\n\n"
            "1. Choisis le mode et les stats (bouton Réglages).\n"
            "2. Clique **Déployer** (avec confirmation).",
            sous_titre="Panneau d'administration")

    @discord.ui.button(label="Activer", emoji=ui.icone("check"), row=0)
    async def toggle(self, interaction, button):
        if not await _check_acces_stats(interaction):
            return
        conf = get_conf(self.guild.id)
        conf["actif"] = not conf.get("actif", False)
        sauvegarder()
        self._maj()
        etat = "activées (reprise auto)" if conf["actif"] else "désactivées (actualisations arrêtées)"
        await interaction.response.edit_message(content=f"Statistiques {etat}.",
                                                embed=self.build_embed(), view=self)

    @discord.ui.button(label="Réglages", emoji=ui.icone("check"), style=discord.ButtonStyle.blurple, row=0)
    async def reglages(self, interaction, button):
        v = OptionsPage(self.guild, 1, user_id=interaction.user.id)
        await interaction.response.edit_message(embed=v._embed(), view=v)

    @discord.ui.button(label="Déployer", emoji=ui.icone("check"), style=discord.ButtonStyle.green, row=1)
    async def deployer(self, interaction, button):
        guild = self.guild
        conf = get_conf(guild.id)
        modes = modes_actifs(conf)
        lignes = []
        if "vocal" in modes:
            lignes.append(f"+ catégorie {CATEGORIE_NOM} + {len(conf.get('stats_vocal', []))} salon(s) "
                          "(créés seulement si manquants, jamais de doublons)")
            orphelins = [k for k in (conf.get("salons") or {}) if k not in conf.get("stats_vocal", [])]
            if orphelins:
                lignes.append(f"− {len(orphelins)} salon(s) désélectionné(s) supprimé(s) "
                              "(uniquement ceux du système)")
        if "message" in modes:
            salon = guild.get_channel(conf["salon_msg_id"]) if conf.get("salon_msg_id") else None
            if isinstance(salon, discord.TextChannel):
                lignes.append(f"≈ message statistique dans {salon.mention} (édité, jamais dupliqué)")
            else:
                lignes.append("! aucun salon textuel choisi (page 2 des réglages)")
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed("Déployer les statistiques", "\n".join("• " + ligne for ligne in lignes) or "*Rien à déployer.*",
                           sous_titre="Confirmation"),
            view=DeployConfirmView(guild, ""))

    @discord.ui.button(label="Actualiser", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=1)
    async def actualiser(self, interaction, button):
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        try:
            res = await appliquer(interaction.guild, force=True)
            await interaction.followup.send(
                f"Actualisé : {res['renommes']} salon(s) renommé(s), "
                f"message {'modifié' if res['message'] else 'inchangé'} "
                "(renommages limités par Discord, ~2/10 min/salon).", ephemeral=True)
        except Exception as e:
            traceback.print_exc()
            try:
                await interaction.followup.send(f"Erreur : `{message_erreur(e)}`", ephemeral=True)
            except Exception:
                pass

    @discord.ui.button(label="Réparer", emoji=ui.icone("check"), style=discord.ButtonStyle.gray, row=1)
    async def reparer(self, interaction, button):
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return
        guild = self.guild
        conf = get_conf(guild.id)
        try:
            if "vocal" in modes_actifs(conf):
                crees, reut = await assurer_vocal(guild)
            else:
                crees, reut = [], []
            if "message" in modes_actifs(conf):
                salon = guild.get_channel(conf["salon_msg_id"]) if conf.get("salon_msg_id") else None
                if isinstance(salon, discord.TextChannel):
                    await publier_message(guild, salon)
            await interaction.followup.send(
                f"Réparé : {len(crees)} créé(s), {len(reut)} retrouvé(s).", ephemeral=True)
        except PermissionError as e:
            await interaction.followup.send(f"Permissions insuffisantes : {message_erreur(e)}", ephemeral=True)
        except Exception as e:
            traceback.print_exc()
            try:
                await interaction.followup.send(f"Erreur : `{message_erreur(e)}`", ephemeral=True)
            except Exception:
                pass

    @discord.ui.button(label="Réinitialiser", emoji=ui.icone("gear"), style=discord.ButtonStyle.red, row=2)
    async def reset(self, interaction, button):
        await interaction.response.edit_message(
            content=None,
            embed=ui.embed("Réinitialiser les statistiques",
                           "Efface **uniquement la configuration** (les salons et le message "
                           "existants sont conservés). Confirmer ?",
                           sous_titre="Confirmation"),
            view=ResetConfirmView(self.guild))


async def config_statistiques(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("Lance cette commande dans un serveur Discord, pas en message privé.", ephemeral=True)
        return
    if not await _check_acces_stats(interaction):
        return
    v = StatsMainView(interaction.guild)
    await interaction.response.send_message(embed=ui.vignette_bot(interaction, v.build_embed()), view=v, ephemeral=True)


class StatistiquesCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        try:
            if not self.actualiser.is_running():
                self.actualiser.start()
        except Exception:
            traceback.print_exc()

    def cog_unload(self):
        try:
            self.actualiser.cancel()
        except Exception:
            pass

    @tasks.loop(seconds=INTERVALLE_S)
    async def actualiser(self):
        for gid_str, conf in list(stats_config.items()):
            try:
                if not isinstance(conf, dict) or not conf.get("actif"):
                    continue
                guild = self.bot.get_guild(int(gid_str))
                if guild is None:
                    continue
                await appliquer(guild)
            except Exception:
                traceback.print_exc()

    @actualiser.before_loop
    async def avant_actualiser(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(StatistiquesCog(bot))
